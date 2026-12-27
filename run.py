"""One command: raw folder in, private dataset, cleaning report and answer out."""
import argparse
from pathlib import Path

import pandas as pd

from pipeline.auditor import Auditor, answer
from pipeline.ingest import load_all
from pipeline.normalize import normalize
from pipeline.privacy import deidentify, load_key
from pipeline.query import Query, load_dataset

OUTPUT = Path("output")
RESEARCH_QUESTION = Query(diagnosis="44054006", drug="metformin", min_age=18,
                          lab="4548-4", op=">", value=5.7, after_drug=True)
RULES = [
    "duplicate_row", "blank_patient_id", "repeated_patient_id", "invalid_birthdate",
    "unknown_patient", "blank_code", "invalid_date", "date_before_birth",
    "invalid_stop_date", "blank_value", "hba1c_mmol_mol_to_percent",
    "unit_label_fixed", "unexpected_unit", "implausible_hba1c",
]


def cleaning_report(clean, log):
    """Count the rows each rule affected, including rules that found nothing."""
    report = log.groupby(["reason", "file", "action"]).size().reset_index(name="rows")
    unused = [(rule, "all", "none found", 0) for rule in RULES
              if rule not in set(log["reason"])]
    kept = [("blank_stop_means_ongoing", name, "kept", int(table["STOP"].isna().sum()))
            for name, table in clean.items() if "STOP" in table.columns]
    named = [("generic_drug_name", "medications", "added", len(clean["medications"]))]
    extra = pd.DataFrame(unused + kept + named, columns=report.columns)
    return pd.concat([report, extra], ignore_index=True)


def save_dataset(private):
    folder = OUTPUT / "dataset"
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in private.items():
        table.to_csv(folder / f"{name}.csv", index=False)


def main():
    parser = argparse.ArgumentParser(description="Run the CipherSight pipeline.")
    parser.add_argument("--data", required=True, help="folder with the four CSVs")
    args = parser.parse_args()

    print("1/4 Loading")
    raw = load_all(args.data)

    print("2/4 Cleaning")
    clean, log = normalize(raw)
    OUTPUT.mkdir(exist_ok=True)
    log.to_csv(OUTPUT / "rejections.csv", index=False)
    report = cleaning_report(clean, log)
    report.to_csv(OUTPUT / "cleaning_report.csv", index=False)
    print(report.to_string(index=False))

    print("3/4 Removing identities and shifting dates")
    save_dataset(deidentify(clean, raw["patients"], load_key()))

    print("4/4 Answering the research question from the private dataset")
    data = load_dataset(OUTPUT / "dataset")
    auditor = Auditor(data["patients"]["PID"])
    print(answer(data, RESEARCH_QUESTION, auditor))


if __name__ == "__main__":
    main()