"""Clean the raw tables and record every row removed or changed."""
import argparse
import re
from pathlib import Path

import pandas as pd

from pipeline.ingest import load_all

HBA1C = "4548-4"
DATE_COLUMN = {"conditions": "START", "medications": "START", "observations": "DATE"}
CODE_COLUMN = {"conditions": "CODE", "medications": "DESCRIPTION", "observations": "CODE"}

# (test code, wrong label): (correct label, only if value is below this)
RELABEL = {
    ("1742-6", "[iU]/L"): ("U/L", float("inf")),
    ("1920-8", "[iU]/L"): ("U/L", float("inf")),
    ("6768-6", "[iU]/L"): ("U/L", float("inf")),
    ("10834-0", "g/L"): ("g/dL", 10),
    ("33914-3", "mL/min"): ("mL/min/{1.73_m2}", float("inf")),
}
def note(log, file, index, reason, action):
    """Log CSV line numbers only, so the log holds no patient details."""
    log.extend((file, i + 2, reason, action) for i in index)


def drop(table, bad, file, reason, log):
    note(log, file, table.index[bad], reason, "removed")
    return table[~bad].copy()


def parse_dates(column):
    """Keep the calendar date as written; impossible dates become blank."""
    return pd.to_datetime(column.str[:10], format="%Y-%m-%d", errors="coerce")


def generic_name(description):
    """Strip brand, dose and form from a drug description."""
    text = re.sub(r"\[.*?\]", "", description.lower())
    text = re.sub(r"[{}()]", " ", text)
    names = []
    for part in text.split(" / "):
        part = re.sub(r"^(\d+(\.\d+)?\s*(hr|ml|mg|actuat)\s+|nda\d+\s+)+", "", part.strip())
        name = re.split(r"\s+\d", part)[0].strip()
        if name:
            names.append(name)
    return " / ".join(dict.fromkeys(names)) or description.lower()


def clean_patients(table, log, today):
    table = drop(table, table.duplicated(), "patients", "duplicate_row", log)
    table = drop(table, table["Id"].isna(), "patients", "blank_patient_id", log)
    table = drop(table, table["Id"].duplicated(), "patients", "repeated_patient_id", log)
    table["BIRTHDATE"] = parse_dates(table["BIRTHDATE"])
    bad = table["BIRTHDATE"].isna() | (table["BIRTHDATE"] > today)
    return drop(table, bad, "patients", "invalid_birthdate", log)


def clean_events(table, name, births, log, today):
    """Rules shared by conditions, medications and observations."""
    date, code = DATE_COLUMN[name], CODE_COLUMN[name]
    table = drop(table, table.duplicated(), name, "duplicate_row", log)
    table = drop(table, ~table["PATIENT"].isin(births.index), name, "unknown_patient", log)
    table = drop(table, table[code].isna(), name, "blank_code", log)
    table[date] = parse_dates(table[date])
    bad = table[date].isna() | (table[date] > today)
    table = drop(table, bad, name, "invalid_date", log)
    early = table[date] < table["PATIENT"].map(births)
    table = drop(table, early, name, "date_before_birth", log)

    if "STOP" in table.columns:  # a blank STOP means "ongoing", so it stays
        stop = parse_dates(table["STOP"])
        bad = table["STOP"].notna() & (stop.isna() | (stop < table[date]))
        note(log, name, table.index[bad], "invalid_stop_date", "stop_blanked")
        table["STOP"] = stop.mask(bad)
    return table


def clean_labs(table, log):
    """One unit per lab test, and no impossible HbA1c values."""
    table = drop(table, table["VALUE"].isna(), "observations", "blank_value", log)
    number = pd.to_numeric(table["VALUE"], errors="coerce")

    si = (table["CODE"] == HBA1C) & (table["UNITS"] == "mmol/mol") & number.notna()
    number.loc[si] = (number.loc[si] / 10.929 + 2.15).round(2)
    table.loc[si, "UNITS"] = "%"
    note(log, "observations", table.index[si], "hba1c_mmol_mol_to_percent", "converted")
    for (code, old), (new, limit) in RELABEL.items():
        match = (table["CODE"] == code) & (table["UNITS"] == old) & (number < limit)
        table.loc[match, "UNITS"] = new
        note(log, "observations", table.index[match], "unit_label_fixed", "relabelled")
    # The standard unit is the most common one for each test; HbA1c is fixed
    units = table["UNITS"].fillna("")
    numeric = number.notna()
    usual = units[numeric].groupby(table.loc[numeric, "CODE"]).agg(lambda s: s.mode().iat[0])
    usual[HBA1C] = "%"
    wrong = numeric & (units != table["CODE"].map(usual))
    table = drop(table, wrong, "observations", "unexpected_unit", log)

    number = number.loc[table.index]
    bad = (table["CODE"] == HBA1C) & ~number.between(2, 25)
    table = drop(table, bad, "observations", "implausible_hba1c", log)
    table["VALUE_NUM"] = number.loc[table.index]
    return table


def normalize(raw):
    """Return the cleaned tables and a log of every removal or change."""
    log, today = [], pd.Timestamp.today().normalize()
    clean = {"patients": clean_patients(raw["patients"], log, today)}
    births = clean["patients"].set_index("Id")["BIRTHDATE"]

    for name in DATE_COLUMN:
        clean[name] = clean_events(raw[name], name, births, log, today)

    clean["observations"] = clean_labs(clean["observations"], log)
    meds = clean["medications"]
    names = {d: generic_name(d) for d in meds["DESCRIPTION"].unique()}
    meds["GENERIC"] = meds["DESCRIPTION"].map(names)

    return clean, pd.DataFrame(log, columns=["file", "line", "reason", "action"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean the raw data.")
    parser.add_argument("--data", required=True, help="folder with the CSVs")
    args = parser.parse_args()

    clean, log = normalize(load_all(args.data))
    Path("output").mkdir(exist_ok=True)
    log.to_csv("output/rejections.csv", index=False)

    for name, table in clean.items():
        print(f"{name}: {len(table)} rows kept")
    print(log.groupby(["file", "reason", "action"]).size() if len(log) else "Nothing rejected")