"""Load the four raw CSV files from any data folder."""
import argparse
from pathlib import Path

import pandas as pd

# The columns our pipeline depends on, per file
REQUIRED_COLUMNS = {
    "patients": ["Id", "BIRTHDATE"],
    "conditions": ["PATIENT", "CODE", "START"],
    "medications": ["PATIENT", "START", "DESCRIPTION"],
    "observations": ["PATIENT", "DATE", "CODE", "VALUE", "UNITS"],
}


def load_table(folder, name):
    """Read one CSV as text and check that it has the columns we need."""
    path = Path(folder) / f"{name}.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    table = pd.read_csv(path, dtype=str)

    missing = [c for c in REQUIRED_COLUMNS[name] if c not in table.columns]
    if missing:
        raise ValueError(f"{name}.csv is missing columns: {missing}")
    return table


def load_all(folder):
    """Return a dictionary of table name to DataFrame."""
    return {name: load_table(folder, name) for name in REQUIRED_COLUMNS}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the raw data.")
    parser.add_argument("--data", required=True, help="folder with the CSVs")
    args = parser.parse_args()

    for name, table in load_all(args.data).items():
        print(f"{name}: {len(table)} rows")