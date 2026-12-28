"""Turn an English question into query filters. The model never sees patient rows."""
import argparse
import time
from pathlib import Path

import pandas as pd
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from pydantic import BaseModel

from pipeline.query import MINIMUM_COUNT, Query

CHAT_MODEL = "gemini-3.1-flash-lite"
EMBEDDING_MODEL = "gemini-embedding-001"

PROMPT = """Convert a researcher's question into cohort filters.
Use only codes and drug names from this list:
{concepts}

Rules:
- In this data, type 2 diabetes is listed as "Diabetes".
- "Adults" means min_age 18. min_age needs a drug.
- For a drug, give only the ingredient name, for example "metformin".
- after_drug is true when the lab must come after the drug was started.
- Set supported to false if the question asks about individual people, or
  needs anything these filters cannot express. Never guess.
- If the question compares a measurement with a number, use the lab, op and
  value filters, not a diagnosis that describes the same thing.
- Set supported to false if the question asks to list, show or name anything.
- "How many patients" with a single diagnosis, drug or lab is always supported,
  if that item is in the list above.
Question: {question}"""


class Interpretation(BaseModel):
    supported: bool
    diagnosis: str | None = None
    drug: str | None = None
    min_age: int | None = None
    lab: str | None = None
    op: str | None = None
    value: float | None = None
    after_drug: bool = False


def concept_list(folder="output/dataset"):
    """Describe each diagnosis, drug and lab shared by at least 10 patients."""
    sources = [("diagnosis", "conditions", "CODE", "DESCRIPTION"),
               ("drug", "medications", "GENERIC", "GENERIC"),
               ("lab", "observations", "CODE", "DESCRIPTION")]
    documents = []
    for kind, file, key, label in sources:
        columns = list(dict.fromkeys(["PID", key, label]))
        table = pd.read_csv(Path(folder) / f"{file}.csv", usecols=columns, dtype=str)
        people = table.groupby(key)["PID"].nunique()
        labels = table.drop_duplicates(key).set_index(key, drop=False)[label]
        for code in people[people >= MINIMUM_COUNT].index:  # rare ones stay private
            documents.append(Document(
                page_content=f"{kind}: {labels[code]}",
                metadata={"kind": kind, "code": code},
            ))
    return documents

def build_store(documents, embeddings, cache=None, batch=90, pause=61):
    """Embed in small batches to respect free limits, saving after each one."""
    if cache and Path(cache).exists():
        store = InMemoryVectorStore.load(cache, embeddings)
    else:
        store = InMemoryVectorStore(embeddings)

    wanted = {f"{d.metadata['kind']}:{d.metadata['code']}": d for d in documents}
    store.delete([key for key in store.store if key not in wanted])  # old data
    missing = [key for key in wanted if key not in store.store]

    for start in range(0, len(missing), batch):
        if start:
            print(f"Waiting for the free limit, {len(missing) - start} left...")
            time.sleep(pause)
        keys = missing[start:start + batch]
        store.add_documents([wanted[key] for key in keys], ids=keys)
        if cache:
            store.dump(cache)
    return store


def interpret(question, store, model):
    """Retrieve likely concepts, ask the model, then check what it returned."""
    found = store.similarity_search(question, k=25)
    concepts = "\n".join(
        f"{d.page_content} (code: {d.metadata['code']})" for d in found
    )
    result = model.invoke(PROMPT.format(concepts=concepts, question=question))
    if not result.supported:
        raise ValueError("This question cannot be answered with the available filters")

    allowed = {(d.metadata["kind"], d.metadata["code"]) for d in found}
    for kind, code in [("diagnosis", result.diagnosis), ("lab", result.lab)]:
        if code and (kind, code) not in allowed:
            raise ValueError(f"The interpreter returned an unknown {kind} code")
    if result.drug:
        drug = result.drug.lower().removesuffix(" hydrochloride")
        if not any(kind == "drug" and drug in code for kind, code in allowed):
            raise ValueError("The interpreter returned an unknown drug")
        result.drug = drug

    return Query(**result.model_dump(exclude={"supported"}))


def load_interpreter():
    """Needs GEMINI_API_KEY. Everything else in the project works without it."""
    from langchain_google_genai import (ChatGoogleGenerativeAI,
                                        GoogleGenerativeAIEmbeddings)

    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)
    store = build_store(concept_list(), embeddings, cache="output/concepts.json")
    model = ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0)
    return store, model.with_structured_output(Interpretation)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Interpret a question.")
    parser.add_argument("question")
    args = parser.parse_args()

    store, model = load_interpreter()
    print(interpret(args.question, store, model))