"""Count patients in the private dataset. Never returns individual records."""
import argparse
import operator
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

MINIMUM_COUNT = 10
OPERATORS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}


@dataclass
class Query:
    diagnosis: str | None = None   # SNOMED code
    drug: str | None = None        # text in the drug description
    min_age: int | None = None     # age at first start of that drug
    lab: str | None = None         # LOINC code
    op: str | None = None
    value: float | None = None
    after_drug: bool = False       # lab must be on a later day than first drug

    def __post_init__(self):
        if self.min_age is not None and not self.drug:
            raise ValueError("min_age needs a drug")
        if self.after_drug and not (self.drug and self.lab):
            raise ValueError("after_drug needs a drug and a lab")
        if (self.op is None) != (self.value is None):
            raise ValueError("op and value go together")
        if self.op is not None and (self.op not in OPERATORS or not self.lab):
            raise ValueError("a comparison needs a lab and a valid operator")


def load_dataset(folder="output/dataset"):
    def read(name, columns, dates=()):
        return pd.read_csv(Path(folder) / f"{name}.csv", usecols=columns,
                           dtype={"PID": str, "CODE": str}, parse_dates=list(dates))

    return {
        "patients": read("patients", ["PID", "BIRTHDATE", "AGE_AT_METFORMIN"], ["BIRTHDATE"]),
        "conditions": read("conditions", ["PID", "CODE"]),
        "medications": read("medications", ["PID", "START", "DESCRIPTION"], ["START"]),
        "observations": read("observations", ["PID", "DATE", "CODE", "VALUE_NUM"], ["DATE"]),
    }


def ages_at_start(patients, first, drug):
    """Metformin ages were stored before date shifting; others are derived."""
    patients = patients.set_index("PID")
    if drug.lower() == "metformin":
        return patients["AGE_AT_METFORMIN"]
    born = patients["BIRTHDATE"]
    start = pd.to_datetime(born.index.to_series().map(first))
    early = (start.dt.month * 100 + start.dt.day) < (born.dt.month * 100 + born.dt.day)
    return start.dt.year - born.dt.year - early.astype(int)


def cohort(data, query):
    """Return the set of made-up IDs that match every filter."""
    ids = set(data["patients"]["PID"])
    first = None

    if query.diagnosis:
        conditions = data["conditions"]
        ids &= set(conditions.loc[conditions["CODE"] == query.diagnosis, "PID"])

    if query.drug:
        meds = data["medications"]
        match = meds["DESCRIPTION"].str.contains(query.drug, case=False, regex=False)
        first = meds[match].groupby("PID")["START"].min()
        ids &= set(first.index)

    if query.min_age is not None:
        ages = ages_at_start(data["patients"], first, query.drug)
        ids &= set(ages[(ages >= query.min_age).fillna(False)].index)

    if query.lab:
        labs = data["observations"]
        labs = labs[labs["CODE"] == query.lab]
        if query.op:
            labs = labs[OPERATORS[query.op](labs["VALUE_NUM"], query.value)]
        if query.after_drug:
            labs = labs[labs["DATE"] > pd.to_datetime(labs["PID"].map(first))]
        ids &= set(labs["PID"])

    return ids


def count(data, query):
    total = len(cohort(data, query))
    if total < MINIMUM_COUNT:
        return {"refused": True, "reason": f"Fewer than {MINIMUM_COUNT} patients"}
    return {"refused": False, "count": total}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Count patients.")
    parser.add_argument("--diagnosis")
    parser.add_argument("--drug")
    parser.add_argument("--min-age", type=int)
    parser.add_argument("--lab")
    parser.add_argument("--op", choices=list(OPERATORS))
    parser.add_argument("--value", type=float)
    parser.add_argument("--after-drug", action="store_true")
    args = parser.parse_args()

    print(count(load_dataset(), Query(**vars(args))))