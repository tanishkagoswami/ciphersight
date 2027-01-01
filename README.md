# CipherSight

### Patient counts without patient identities.

Dumroo.ai Hackathon 2026 · Problem 3: Mini Clinical Data Platform

CipherSight turns four raw clinical CSV files into a de-identified dataset that researchers can query. It returns group counts only, never records.
try here:https://ciphersight-deploy.onrender.com/

**Research question:** how many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?

**Answer on the given data: 66.** A separate plain-Python calculation on the raw files gives the same number.

![Front page](docs/screenshots/01_front_page.png)

## The problem

Researchers need to know how many patients fit a description. Raw records cannot be handed over: they hold names, addresses and ID numbers, contain repeated and mislabelled rows, and even "counts only" answers can expose one person.

## How it works

```mermaid
flowchart LR
  A[4 raw CSVs] --> B[Ingest] --> C[Clean and log] --> D[De-identify] --> E[(Private dataset)]
  E --> F[Query engine] --> G[Query auditor] --> H[API] --> I[React screen]
  I -. English question .-> J[Retrieve code names] -.-> K[Gemini suggests filters] -.-> L[Validate] -.-> I
```

The AI only suggests filters. Code validates them, the researcher confirms them, and the auditor decides whether the count is released. No patient rows are sent to Gemini.

## Run it

Needs Python 3.12 (commands are for Windows PowerShell). Node.js is needed only for the screen.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**One command runs the whole pipeline on any folder with the same layout:**

```powershell
python run.py --data PATH_TO_CSV_FOLDER
```

It writes to `output/`: the private dataset, `rejections.csv` (every row removed or changed, with the reason) and `cleaning_report.csv` (rows per rule), then prints the research answer.

**API and screen** (run the pipeline first):

```powershell
uvicorn backend.api:app --reload          # terminal 1
cd frontend; npm install; npm run dev     # terminal 2, then open http://localhost:5173
```

**Demo sign-in.** The front page sign-in is a demo. There is no authentication; click **Enter workspace**.

**English questions (optional).** Set a key in the backend terminal before starting it: `$env:GEMINI_API_KEY = "your-key"`. The first question can take several minutes because of the free-tier embedding limit. Everything else works without a key.

**Secret key.** The first run creates `secret.key`, which makes the made-up IDs stable. It is not committed. You can instead set `CIPHERSIGHT_KEY`.

## Data handling

| File | Rows in | Used for |
|---|---|---|
| `patients.csv` | 3,539 | Birth date (age) and gender; identity columns never leave the pipeline |
| `conditions.csv` | 35,874 | Diagnosis filters (SNOMED) |
| `medications.csv` | 371,210 | Drug filters, generic names, first metformin date |
| `observations.csv` | 1,480,409 | Lab filters (LOINC); 1,479,160 after cleaning |

| Issue found | Rows | Rule and reason |
|---|---|---|
| Repeated lab rows | 1,249 | Removed and logged |
| Stop date before start, or unreadable | 70 | Stop date blanked; the rest of the row is still useful |
| Inconsistent unit labels | 27,443 | Relabelled (see below) |
| Blank stop dates | 22,007 conditions, 11,889 medications | Kept: they mean "ongoing" |
| Unknown patients, impossible dates, blank values | 0 | Checked; shown working in the bad input tests |

- **Dates** are read as written (`YYYY-MM-DD`), with no timezone conversion.
- **Drug names** are reduced to ingredient names by removing brand, dose and form.
- **Units:** our first rule removed 14,680 lab rows as "unexpected". Checking the values showed that globulin rows labelled `g/L` held g/dL-sized numbers, so only the label changed. eGFR `mL/min` is assumed to mean per 1.73 m². Three liver enzyme tests used `[iU]/L` for `U/L`. HbA1c in mmol/mol is converted to %.

## Privacy

- Patient IDs become keyed hashes (HMAC-SHA256).
- Only an allowlist of columns is written; an exact-match check stops the run if an identity value appears.
- Each patient's dates shift by one fixed amount (1–365 days into the past). Age at first metformin is calculated before shifting, so the answer does not change.
- The query API refuses counts under 10.
- Obvious record requests ("show", "list", "records") are stopped before reaching the model.

## Our own feature: the query auditor

**Where the idea came from:** the brief asks how several queries together could reveal one person. Instead of only writing about it, we built a first defence.

A count of 50 and a narrower count of 49 both pass the "under 10" rule, but subtracting them exposes one person. The auditor remembers released groups and refuses any new group that differs from one of them by 1 to 9 people. The **Privacy test** page lets you try this attack.

It compares two groups at a time, so it does not stop every combination of three or more queries. A fuller design would add per-researcher query budgets, rounding or noise (differential privacy), and review of unusual query sequences.

## Bad inputs

| Input | Response |
|---|---|
| Lab result in the wrong unit | Removed, logged `unexpected_unit` |
| Impossible date (30 February) | Removed, logged `invalid_date` |
| Record for an unknown patient | Removed, logged `unknown_patient` |
| HbA1c of 99% | Removed, logged `implausible_hba1c` |
| Query built to single out one person | Withheld by the auditor |
| Request for a named person's records | Refused |

## Testing

```powershell
python -m pytest tests -v -s       # set CIPHERSIGHT_DATA if the CSVs are elsewhere
python -m evaluation.evaluate      # needs a Gemini key
```

Tests expect the CSVs in `data/coherent-clinical-data-csv` by default.

**Interpreter:** 18 hand-written questions, 7 of which should be refused. It scored 16/18, then 17/18 after prompt changes. The last run failed one: "body mass index over 30" became an obesity diagnosis instead of a measurement filter. The prompt was tuned on these questions, so the score is likely optimistic. Results are in [`docs/evaluation_results.csv`](docs/evaluation_results.csv).

## API

| Endpoint | Returns |
|---|---|
| `POST /count` | A count, or a refusal |
| `POST /interpret` | Suggested filters and the retrieved code names |
| `POST /privacy-test` | The simulated attack |
| `GET /report` | Rows affected per cleaning rule |
| `GET /health` | Server status |

## Tech stack, and why

| Choice | Reason |
|---|---|
| Python, pandas | Handles this data size in memory with readable rules; no database server |
| FastAPI | Typed request validation with little code |
| LangChain, Gemini | Retrieval over code names and structured output; free tier |
| React (Vite) | A screen kept separate from the logic |

No model was trained or fine-tuned: we had no labelled questions, and counting must be exact code.

## Walkthrough

**1. Front page:** the problem, the solution and a demo sign-in.
![Front page](docs/screenshots/01_front_page.png)

**2. Ask in English, confirm the filters, get the count.** The answer is 66.
![Question to answer](docs/screenshots/02_question_to_answer.png)

**3. A request for one person’s records is stopped on the server,** before anything reaches the model.
![Refusal](docs/screenshots/03_request_refused.png)

**4. Differencing attack with 1 person removed:** the auditor blocks the second query.
![Blocked](docs/screenshots/04_privacy_blocked.png)

**5. With 12 people removed,** the difference is large enough, so both counts are released.
![Released](docs/screenshots/05_privacy_released.png)

**6. Data quality:** rows affected by each cleaning rule.
![Data quality](docs/screenshots/06_data_quality.png)

**7. All 8 tests pass** on the given data.
![Tests](docs/screenshots/07_tests_passing.png)

## Project structure

```
pipeline/    ingest, normalize, privacy, query, auditor, ai
backend/     FastAPI service
frontend/    React screen
tests/       independent cross-check and bad inputs
evaluation/  interpreter questions
docs/        one-page summary, AI log, results, screenshots
run.py       one-command pipeline
```

## Rubric map

| Criterion | Points | Where to look |
|---|---|---|
| Data correctness | 25 | `pipeline/normalize.py`, `tests/test_pipeline.py`, Data handling |
| Privacy and safety | 25 | `pipeline/privacy.py`, `pipeline/auditor.py`, `tests/test_bad_inputs.py` |
| Code quality | 20 | One module per stage, tests |
| Original thinking | 15 | Query auditor; confirm-before-count interpreter |
| Demo, explanation, AI log | 15 | [`docs/one_pager.md`](docs/one_pager.md), [`docs/ai_log.md`](docs/ai_log.md) |

## Limits

Pseudonymised data is not fully anonymous, and shifted birth dates remain in the private dataset. The identity check and keyword block are not exhaustive. There is no authentication: the sign-in page is a demo only, and a real deployment needs accounts and access control. Drug-name cleaning is pattern-based. The AI can misread or wrongly refuse a question.

## Data source

Coherent Data Set, MITRE, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). All patients are synthetic. The data is not included in this repository.
