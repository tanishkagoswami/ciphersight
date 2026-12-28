"""HTTP API for researchers. It only returns counts."""
from copy import error
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Literal
from pathlib import Path
import re
import pandas as pd

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from pipeline.ai import interpret, load_interpreter
from pipeline.auditor import Auditor, REFUSAL, answer
from pipeline.query import Query, load_dataset
from pipeline.query import cohort
state = {}
interpreter_lock = threading.Lock()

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
class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=5, max_length=300)


@app.post("/interpret")
def interpret_question(body: QuestionRequest):
    """Suggest filters for the researcher to confirm. Nothing is counted here."""
    if re.search(r"\b(records?|names?|address|list|show)\b", body.question, re.I):
        raise HTTPException(422, "Only group counts are available. Ask 'How many patients...'")
    try:
        with interpreter_lock:  # set up once, on first use
            if "interpreter" not in state:
                state["interpreter"] = load_interpreter()
    except Exception as error:
            print("Interpreter setup failed:", type(error).__name__)
            raise HTTPException(503, "The interpreter is unavailable. Use the filters instead")

    try:
        query = interpret(body.question, *state["interpreter"])
    except ValueError:
        # Model errors can repeat the question, so keep the message general
        raise HTTPException(422, "Could not turn this into a safe cohort query")
    except Exception as error:
        print("Interpreter call failed:", type(error).__name__)
        raise HTTPException(503, "The interpreter is unavailable. Use the filters instead")
    found = state["interpreter"][0].similarity_search(body.question, k=6)
    matches = [{**d.metadata, "name": d.page_content} for d in found]
    return {**asdict(query), "matches": matches}
class AttackRequest(BaseModel):
    removed: int = Field(1, ge=1, le=20)


@app.post("/privacy-test")
def privacy_test(body: AttackRequest):
    """Simulated attack with its own auditor, so real history is untouched."""
    data = state["data"]
    group = cohort(data, Query(diagnosis="44054006"))
    hidden = set(sorted(group)[:body.removed])
    auditor = Auditor(data["patients"]["PID"], path=None)
    steps = []
    for label, ids in [("Everyone with diabetes", group),
                       (f"The same group minus {body.removed}", group - hidden)]:
        allowed = auditor.release(ids)
        steps.append({"query": label, "blocked": not allowed,
                      "count": len(ids) if allowed else None})
    return steps
@app.get("/report")
def report():
    """Row counts per cleaning rule. Contains no patient data."""
    path = Path("output/cleaning_report.csv")
    return pd.read_csv(path).to_dict("records") if path.exists() else []