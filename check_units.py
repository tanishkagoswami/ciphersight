import pandas as pd

raw = pd.read_csv("data/coherent-clinical-data-csv/observations.csv", dtype=str)
raw["number"] = pd.to_numeric(raw["VALUE"], errors="coerce")

check = raw[raw["CODE"].isin(["10834-0", "33914-3"])]
print(check.groupby(["CODE", "UNITS"])["number"].describe().round(1))