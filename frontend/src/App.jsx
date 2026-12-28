import { useEffect, useState } from "react";

const API = "http://127.0.0.1:8000";
const EMPTY = { diagnosis: "", drug: "", min_age: "", lab: "", op: "", value: "", after_drug: false };
const FIELDS = [
  ["diagnosis", "Diagnosis code (SNOMED)"],
  ["drug", "Drug name"],
  ["min_age", "Minimum age at drug start"],
  ["lab", "Lab test code (LOINC)"],
];

async function call(path, body) {
  const options = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(API + path, options).catch(() => {
    throw new Error("The server is not running. Start the backend and try again.");
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail);
  return data;
}

// Empty boxes become null, and number boxes become numbers
function toQuery(filters) {
  const query = {};
  for (const [key, val] of Object.entries(filters)) query[key] = val === "" ? null : val;
  for (const key of ["min_age", "value"]) if (query[key] !== null) query[key] = Number(query[key]);
  return query;
}

function CohortQuery() {
  const [question, setQuestion] = useState("");
  const [filters, setFilters] = useState(EMPTY);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [suggested, setSuggested] = useState(false);

  const set = (key, val) => {
    setFilters({ ...filters, [key]: val });
    setResult(null);
    setSuggested(false);
  };

  async function run(label, action) {
    setBusy(label);
    setError("");
    setResult(null);
    try {
      await action();
    } catch (problem) {
      setError(problem.message);
    }
    setBusy("");
  }

  const interpret = () =>
    run("Reading your question", async () => {
      setSuggested(false);
      const found = await call("/interpret", { question });
      const next = { ...EMPTY };
      for (const key in next) next[key] = found[key] ?? EMPTY[key];
      setFilters(next);
      setSuggested(true);
    });

  const count = () => run("Counting", async () => setResult(await call("/count", toQuery(filters))));

  return (
    <>
      <h1>Cohort query</h1>
      <div className="card ask">
        <input
          aria-label="Research question"
          placeholder="Ask in English, for example: adults on metformin with HbA1c above 5.7"
          value={question}
          maxLength={300}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && question.length >= 5 && !busy && interpret()}
        />
        <button onClick={interpret} disabled={question.length < 5 || !!busy}>Suggest filters</button>
      </div>

      <div className="grid">
        <fieldset className="card" disabled={!!busy}>
          <h2>Filters</h2>
          {suggested && <p className="note">Suggested by AI. Check each filter before counting.</p>}
          {FIELDS.map(([key, label]) => (
            <label key={key}>
              {label}
              <input type={key === "min_age" ? "number" : "text"} value={filters[key]}
                onChange={(e) => set(key, e.target.value)} />
            </label>
          ))}
          <div className="pair">
            <label>
              Comparison
              <select value={filters.op} onChange={(e) => set("op", e.target.value)}>
                <option value="">Any result</option>
                {[">", ">=", "<", "<="].map((op) => <option key={op}>{op}</option>)}
              </select>
            </label>
            <label>
              Value
              <input type="number" step="any" value={filters.value}
                onChange={(e) => set("value", e.target.value)} />
            </label>
          </div>
          <label className="check">
            <input type="checkbox" checked={filters.after_drug}
              onChange={(e) => set("after_drug", e.target.checked)} />
            Lab taken after the drug was started
          </label>
          <div className="actions">
            <button onClick={count}>Count patients</button>
            <button className="quiet" onClick={() => { setFilters(EMPTY); setResult(null); setSuggested(false); setError(""); }}>
              Clear
            </button>
          </div>
        </fieldset>

        <section className={"card result " + (error || result?.refused ? "warn" : "")} aria-live="polite">
          {busy && <p>{busy}…</p>}
          {error && <p>{error}</p>}
          {result?.refused && (
            <>
              <h2>Result withheld</h2>
              <p>{result.reason}. Small or nearly identical groups could identify a person.</p>
            </>
          )}
          {result && !result.refused && (
            <>
              <strong>{result.count.toLocaleString()}</strong>
              <p>patients match these filters</p>
            </>
          )}
          {!busy && !error && !result && <p>Set your filters, then count patients.</p>}
        </section>
      </div>
    </>
  );
}

function DataQuality() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    call("/report").then(setRows).catch((problem) => setError(problem.message));
  }, []);

  return (
    <>
      <h1>Data quality</h1>
      <div className="card table">
        {error && <p>{error}</p>}
        {rows?.length === 0 && <p>No report yet. Run the pipeline first.</p>}
        {rows?.length > 0 && (
          <table>
            <thead><tr><th>Rule</th><th>File</th><th>Action</th><th>Rows</th></tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td>{r.reason.replaceAll("_", " ")}</td>
                  <td>{r.file}</td>
                  <td>{r.action.replaceAll("_", " ")}</td>
                  <td>{r.rows.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

const PAGES = { "Cohort query": CohortQuery, "Data quality": DataQuality };

export default function App() {
  const [page, setPage] = useState("Cohort query");
  return (
    <div className="shell">
      <nav>
        <div className="brand">CipherSight</div>
        <p>Counts without identities</p>
        {Object.keys(PAGES).map((name) => (
          <button key={name} className={name === page ? "active" : ""} onClick={() => setPage(name)}>
            {name}
          </button>
        ))}
        <p>Synthetic data. Groups under 10 are never shown.</p>
      </nav>
      {/* Both pages stay mounted, so your filters survive a page switch */}
      <main>
        {Object.entries(PAGES).map(([name, Page]) => (
          <div key={name} hidden={name !== page}><Page /></div>
        ))}
      </main>
    </div>
  );
}
