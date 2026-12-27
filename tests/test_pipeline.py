"""Check the pipeline's answer against a separate calculation on the raw files."""
import csv
import os
from datetime import date
from pathlib import Path

from pipeline.ingest import load_all
from pipeline.normalize import normalize
from pipeline.privacy import deidentify
from pipeline.query import Query, cohort

DATA = Path(os.environ.get("CIPHERSIGHT_DATA", "data/coherent-clinical-data-csv"))
RESEARCH_QUESTION = Query(diagnosis="44054006", drug="metformin", min_age=18,
                          lab="4548-4", op=">", value=5.7, after_drug=True)


def rows(name):
    with open(DATA / f"{name}.csv", newline="", encoding="utf-8") as file:
        yield from csv.DictReader(file)


def day(text):
    """Return the calendar date as written, or None if it is impossible."""
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def independent_answer():
    """Plain Python, sharing no code with the pipeline."""
    born = {r["Id"]: day(r["BIRTHDATE"]) for r in rows("patients")}
    diabetic = {r["PATIENT"] for r in rows("conditions") if r["CODE"] == "44054006"}

    first = {}
    for r in rows("medications"):
        if "metformin" in r["DESCRIPTION"].lower():
            start, person = day(r["START"]), r["PATIENT"]
            if start is None:
                continue
            first[person] = min(start, first.get(person, start))

    adults = set()
    for person, start in first.items():
        birth = born.get(person)
        if birth is None:  # unknown patient or impossible birth date
            continue
        age = start.year - birth.year - ((start.month, start.day) < (birth.month, birth.day))
        if age >= 18:
            adults.add(person)

    eligible = adults & diabetic
    found = set()
    for r in rows("observations"):
        person = r["PATIENT"]
        if person in eligible and r["CODE"] == "4548-4" and r["VALUE"]:
            taken = day(r["DATE"])
            if taken and taken > first[person] and float(r["VALUE"]) > 5.7:
                found.add(person)
    return len(found)


def test_pipeline_matches_independent_calculation():
    raw = load_all(DATA)
    clean, _ = normalize(raw)
    private = deidentify(clean, raw["patients"], b"test-key")  # includes date shifting

    expected = independent_answer()
    actual = len(cohort(private, RESEARCH_QUESTION))
    print(f"\nindependent={expected} pipeline={actual}")
    assert actual == expected