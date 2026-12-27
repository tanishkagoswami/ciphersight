"""HTTP API for researchers. It only returns counts."""
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from pipeline.auditor import Auditor, answer
from pipeline.query import Query, load_dataset

state = {}


@asynccontextmanager
async def lifespan(app):
    """Load the private dataset once, when the server starts."""
    state["data"] = load_dataset()
    state["auditor"] = Auditor(state["data"]["patients"]["PID"])
    yield


app = FastAPI(title="CipherSight", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # the React app, later
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class CountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # reject unknown fields

    diagnosis: str | None = Field(None, max_length=20)
    drug: str | None = Field(None, max_length=60)
    min_age: int | None = Field(None, ge=0, le=90)
    lab: str | None = Field(None, max_length=20)
    op: Literal[">", ">=", "<", "<="] | None = None
    value: float | None = None
    after_drug: bool = False


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    # The default message repeats the input, which could contain a name
    return JSONResponse(status_code=422, content={"detail": "Invalid query"})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/count")
def count_patients(body: CountRequest):
    try:
        query = Query(**body.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return answer(state["data"], query, state["auditor"])