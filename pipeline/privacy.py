"""Turn the clean tables into a private dataset for researchers."""
import argparse
import hashlib
import hmac
import os
import secrets
from pathlib import Path

import pandas as pd

from pipeline.ingest import load_all
from pipeline.normalize import normalize

# Allowlist: only these columns leave the pipeline
KEEP = {
    "patients": ["PID", "BIRTHDATE", "GENDER", "AGE_AT_METFORMIN"],
    "conditions": ["PID", "START", "STOP", "CODE", "DESCRIPTION"],
    "medications": ["PID", "START", "STOP", "CODE", "DESCRIPTION", "GENERIC"],
    "observations": ["PID", "DATE", "CODE", "DESCRIPTION", "VALUE", "VALUE_NUM", "UNITS"],
}
DATE_COLUMNS = ["BIRTHDATE", "DATE", "START", "STOP"]
IDENTITY_COLUMNS = ["Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "ADDRESS"]


def load_key(path="secret.key"):
    """Use the key from the environment or a local file; create it once."""
    if os.environ.get("CIPHERSIGHT_KEY"):
        return os.environ["CIPHERSIGHT_KEY"].encode()
    file = Path(path)
    if not file.exists():
        file.write_text(secrets.token_hex(32))
    return file.read_text().strip().encode()


def digest(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def age_at_first_metformin(patients, medications):
    """Calculated from real dates, before any shifting."""
    is_met = medications["DESCRIPTION"].str.contains("metformin", case=False)
    first = medications[is_met].groupby("PATIENT")["START"].min()
    met = pd.to_datetime(patients["Id"].map(first))
    born = patients["BIRTHDATE"]
    before_birthday = (met.dt.month * 100 + met.dt.day) < (born.dt.month * 100 + born.dt.day)
    age = met.dt.year - born.dt.year - before_birthday.astype(int)
    return age.clip(upper=90).astype("Int64")  # very old ages can identify people


def check_no_leaks(private, raw_patients):
    """Stop if any original identity value appears in an output cell."""
    columns = [c for c in IDENTITY_COLUMNS if c in raw_patients.columns]
    secret_values = set(raw_patients[columns].stack().dropna())
    for name, table in private.items():
        for column in table.select_dtypes(exclude=["number", "datetime"]).columns:
            if table[column].isin(secret_values).any():
                raise RuntimeError(f"Identity value found in {name}.{column}")


def deidentify(clean, raw_patients, key):
    patients = clean["patients"].copy()
    patients["AGE_AT_METFORMIN"] = age_at_first_metformin(patients, clean["medications"])

    pids = {i: "P-" + digest(key, i)[:16] for i in patients["Id"]}
    # Each patient gets one shift of 1 to 365 days into the past
    shifts = {i: -(int(digest(key, "shift:" + i)[:8], 16) % 365 + 1) for i in patients["Id"]}

    private = {}
    for name, table in clean.items():
        table = patients if name == "patients" else table.copy()
        original = table["Id" if name == "patients" else "PATIENT"]
        table["PID"] = original.map(pids)
        offset = pd.to_timedelta(original.map(shifts), unit="D")
        for column in DATE_COLUMNS:
            if column in table.columns:
                table[column] = table[column] + offset
        if "VALUE_NUM" in table.columns:  # VALUE keeps only text answers
            table["VALUE"] = table["VALUE"].mask(table["VALUE_NUM"].notna())
        private[name] = table[[c for c in KEEP[name] if c in table.columns]]

    check_no_leaks(private, raw_patients)
    return private


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the private dataset.")
    parser.add_argument("--data", required=True, help="folder with the CSVs")
    args = parser.parse_args()

    raw = load_all(args.data)
    clean, _ = normalize(raw)
    private = deidentify(clean, raw["patients"], load_key())

    folder = Path("output/dataset")
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in private.items():
        table.to_csv(folder / f"{name}.csv", index=False)
        print(f"{name}: {len(table)} rows, columns: {', '.join(table.columns)}")