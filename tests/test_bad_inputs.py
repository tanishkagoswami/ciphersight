"""Deliberately bad inputs, built from one row of each file."""
import os
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

from backend.api import CountRequest
from pipeline.auditor import Auditor
from pipeline.normalize import normalize

DATA = Path(os.environ.get("CIPHERSIGHT_DATA", "data/coherent-clinical-data-csv"))


def run_with_bad_lab(**changes):
    """Clean one good lab result plus one altered copy of it."""
    raw = {name: pd.read_csv(DATA / f"{name}.csv", dtype=str, nrows=1)
           for name in ["patients", "conditions", "medications", "observations"]}
    raw["patients"]["BIRTHDATE"] = "1970-01-01"
    person = raw["patients"]["Id"].iat[0]

    for name, column in [("conditions", "START"), ("medications", "START"),
                         ("observations", "DATE")]:
        raw[name]["PATIENT"] = person
        raw[name][column] = "2015-01-01"
        if "STOP" in raw[name].columns:
            raw[name]["STOP"] = None

    good = raw["observations"].assign(CODE="4548-4", VALUE="6.5", UNITS="%")
    bad = good.assign(**changes)
    raw["observations"] = pd.concat([good, bad], ignore_index=True)

    clean, log = normalize(raw)
    reasons = list(log.loc[log["file"] == "observations", "reason"])
    print(f"\n{changes} -> {reasons}")
    return len(clean["observations"]), reasons


@pytest.mark.parametrize("changes, reason", [
    ({"UNITS": "mg/dL"}, "unexpected_unit"),
    ({"DATE": "2015-02-30"}, "invalid_date"),
    ({"PATIENT": "no-such-patient"}, "unknown_patient"),
    ({"VALUE": "99"}, "implausible_hba1c"),
])
def test_bad_lab_result_is_removed_and_logged(changes, reason):
    kept, reasons = run_with_bad_lab(**changes)
    assert kept == 1  # only the good row survives
    assert reasons == [reason]


def test_query_built_to_single_out_one_person():
    everyone = {f"P{i}" for i in range(100)}
    group = {f"P{i}" for i in range(50)}
    auditor = Auditor(everyone, path=None)

    assert auditor.release(group)
    assert not auditor.release(group - {"P0"})  # would reveal P0
    assert not auditor.release({"P1"})


def test_asking_for_a_named_person_is_rejected():
    with pytest.raises(ValidationError):
        CountRequest(name="John")