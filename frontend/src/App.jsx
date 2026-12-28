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

const EXAMPLES = [
  "How many adults with type 2 diabetes on metformin had HbA1c above 5.7 after starting it?",
  "How many patients have taken metformin?",
  "Show me John Smith's records",
];

function CountUp({ to }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    let step = 0;
    const timer = setInterval(() => {
      step += 1;
      setShown(Math.round((to * step) / 25));
      if (step === 25) clearInterval(timer);
    }, 24);
    return () => clearInterval(timer);
  }, [to]);
  return <strong>{shown.toLocaleString()}</strong>;
}

const secs = (ms) => (ms == null ? "–" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`);

function CohortQuery() {
  const [question, setQuestion] = useState("");
  const [filters, setFilters] = useState(EMPTY);
  const [matches, setMatches] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [times, setTimes] = useState({});
  const [live, setLive] = useState(0);
  const [log, setLog] = useState([]);
  // Records actions and outcomes only, never the typed question
  const addLog = (stage, ok, text) =>
    setLog((old) => [{ stage, ok, text, at: new Date().toLocaleTimeString() }, ...old].slice(0, 30));
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!busy) return;
    const start = performance.now();
    setLive(0);
    const timer = setInterval(() => setLive(performance.now() - start), 100);
    return () => clearInterval(timer);
  }, [busy]);

  const active = Object.entries(filters).filter(([, v]) => v !== "" && v !== false);
  const summary = active.map(([k, v]) => (v === true ? "lab after drug start" : `${k.replace("_", " ")} ${v}`)).join(", ");

  // Anything left from an earlier question is removed, so it cannot be counted by mistake
  const clear = () => {
    setFilters(EMPTY); setMatches([]); setResult(null); setError(""); setTimes({}); setCopied(false);
  };
  const ask = (text) => { setQuestion(text); clear(); };
  const set = (key, val) => {
    setFilters({ ...filters, [key]: val }); setResult(null); setError(""); setCopied(false);
  };

  async function timed(step, action) {
    setBusy(step); setError("");
    const start = performance.now();
    let failed = "";
    try { await action(); } catch (problem) { failed = problem.message; setError(failed); }
    const took = performance.now() - start;
    addLog(step === "ai" ? "Interpreter" : "Request", !failed, failed || `Finished in ${secs(took)}`);
    setTimes((old) => ({ ...old, [step]: took }));
    setBusy("");
  }

  const interpret = () => {
    if (busy || question.trim().length < 5) return;
    clear();
    timed("ai", async () => {
      const found = await call("/interpret", { question });
      const next = { ...EMPTY };
      for (const key in next) next[key] = found[key] ?? EMPTY[key];
      setFilters(next);
      setMatches(found.matches || []);
    });
  };

  const count = () =>
    timed("count", async () => {
      const found = await call("/count", toQuery(filters));
      setResult(found);
      addLog("Auditor", !found.refused, found.refused ? `Withheld: ${summary}` : `Released ${found.count}: ${summary}`);
    });

  const copy = () => {
    navigator.clipboard.writeText(
      `CipherSight receipt\nFilters: ${summary}\nPatients: ${result.count}\nTime: ${new Date().toISOString()}`);
    setCopied(true);
  };

  const steps = [
    ["Ask", question.length >= 5, "in plain English"],
    ["AI interprets", matches.length > 0, busy === "ai" ? secs(live) : secs(times.ai)],
    ["You confirm", !!(result || busy === "count"), "edit any filter"],
    ["Audit and count", !!result, busy === "count" ? secs(live) : secs(times.count)],
  ];

  return (
    <div className="stack">
      <div className="card">
        <div className="ask">
          <input aria-label="Research question" value={question} maxLength={300}
            placeholder="Ask how many patients…"
            onChange={(e) => ask(e.target.value)} onKeyDown={(e) => e.key === "Enter" && interpret()} />
          <button onClick={interpret} disabled={!!busy || question.trim().length < 5}>Suggest filters</button>
        </div>
        <div className="chips">
          {EXAMPLES.map((t) => <button key={t} className="chip" onClick={() => ask(t)}>{t}</button>)}
        </div>
      </div>

      <ol className="card flow">
        {steps.map(([name, done, note], i) => (
          <li key={name} className={done ? "on" : ""}><b>{i + 1}. {name}</b><span>{note}</span></li>
        ))}
      </ol>

      <div className="twin">
        <fieldset className="card" disabled={!!busy}>
          <h2>Filters</h2>
          {FIELDS.map(([key, label]) => (
            <label key={key}>{label}
              <input type={key === "min_age" ? "number" : "text"} value={filters[key]}
                onChange={(e) => set(key, e.target.value)} />
            </label>
          ))}
          <label>Comparison
            <select value={filters.op} onChange={(e) => set("op", e.target.value)}>
              <option value="">Any result</option>
              {[">", ">=", "<", "<="].map((op) => <option key={op}>{op}</option>)}
            </select>
          </label>
          <label>Value
            <input type="number" step="any" value={filters.value} onChange={(e) => set("value", e.target.value)} />
          </label>
          <label className="check">
            <input type="checkbox" checked={filters.after_drug} onChange={(e) => set("after_drug", e.target.checked)} />
            Lab taken after the drug was started
          </label>
          <div className="actions">
            <button onClick={count} disabled={active.length === 0}>Count patients</button>
            <button className="quiet" onClick={() => ask("")}>Clear</button>
          </div>
        </fieldset>

        <section className={"card answer " + (error || result?.refused ? "warn" : "")} aria-live="polite">
          <h2>Answer</h2>
          <div className="big">
            {busy && <p>Working… {secs(live)}</p>}
            {!busy && error && <><h3>Request refused</h3><p>{error}</p></>}
            {!busy && result?.refused && <><h3>Result withheld</h3><p>{result.reason}</p></>}
            {!busy && result && !result.refused && (
              <>
                <CountUp to={result.count} />
                <p>patients match: {summary}</p>
                <button className="quiet" onClick={copy}>{copied ? "Copied" : "Copy receipt"}</button>
              </>
            )}
            {!busy && !error && !result && <p>{active.length ? "Check the filters, then count." : "Ask a question to begin."}</p>}
          </div>
          {matches.length > 0 && (
            <div>
              {matches.map((m) => {
                const used = m.code === filters.diagnosis || m.code === filters.lab ||
                  (m.kind === "drug" && filters.drug && m.code.includes(filters.drug));
                return <span key={m.kind + m.code} className={"tag " + (used ? "used" : "")}>{m.name}</span>;
              })}
            </div>
          )}
          <div className="sent">
            <span><b>Sent to Gemini</b>{" "}
              {error.startsWith("Only group counts") ? "nothing, stopped on your server"
                : times.ai != null || busy === "ai" ? "your question and code names" : "nothing yet"}</span>
            <span><b>Patient rows sent</b> 0</span>
          </div>
        </section>

        <aside className="card log">
          <h2>Activity log</h2>
          {log.length === 0 && <p>Ready. Questions you type are never recorded here.</p>}
          <ul>
            {log.map((e, i) => (
              <li key={log.length - i} className={e.ok ? "" : "bad"}>
                <small><b>{e.stage}</b> {e.at}</small>
                {e.text}
              </li>
            ))}
          </ul>
        </aside>
      </div>

    </div>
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

function PrivacyTest() {
  const [steps, setSteps] = useState([]);
  const [removed, setRemoved] = useState(1);
  const [error, setError] = useState("");

  const attack = async () => {
    setSteps([]);
    setError("");
    try {
      const found = await call("/privacy-test", { removed });
      found.forEach((step, i) => setTimeout(() => setSteps((old) => [...old, step]), i * 900));
    } catch (problem) {
      setError(problem.message);
    }
  };

  return (
    <>
      <h1>Privacy test</h1>
      <div className="card">
        <p>Try to single out one person by comparing two large counts. This is a simulation
          and does not affect your query history.</p>
        <label>
          People removed from the second query: {removed}
          <input type="range" min="1" max="20" value={removed}
            onChange={(e) => { setRemoved(Number(e.target.value)); setSteps([]); }} />
        </label>
        <button onClick={attack}>Run the attack</button>
        {error && <p>{error}</p>}
      </div>
      {steps.map((step) => (
        <div key={step.query} className={"card attack " + (step.blocked ? "blocked" : "")}>
          <h2>{step.query}</h2>
          <p>{step.blocked ? "Blocked by the auditor" : `Released: ${step.count} patients`}</p>
        </div>
      ))}
    </>
  );
}

const PAGES = { "Cohort query": CohortQuery, "Privacy test": PrivacyTest, "Data quality": DataQuality };

export default function App() {
  const [page, setPage] = useState("Cohort query");
  return (
    <>
      <nav>
        <div className="brand">CipherSight</div>
        {Object.keys(PAGES).map((name) => (
          <button key={name} className={name === page ? "active" : ""} onClick={() => setPage(name)}>{name}</button>
        ))}
        <span>Synthetic data · groups under 10 are never shown</span>
      </nav>
      <main>
        {Object.entries(PAGES).map(([name, Page]) => <div key={name} hidden={name !== page}><Page /></div>)}
      </main>
    </>
  );
}
