import { useEffect, useState } from "react";
import "./Landing.css";

// Invented examples that illustrate the transformation. No real data.
const ROWS = [
  ["Asha Verma", "14 Mar 1968", "P-7f3a9c", "02 Nov 1967"],
  ["Daniel Ortiz", "30 Jul 1975", "P-1be04d", "11 Jan 1975"],
  ["Mei Lin", "05 Jan 1959", "P-c29e51", "19 Aug 1958"],
];
const DOTS = Array.from({ length: 96 }, (_, i) => i);

export default function Landing({ children }) {
  const [inside, setInside] = useState(false);
  const [phase, setPhase] = useState(0);

  useEffect(() => {
    if (inside) return;
    const timer = setInterval(() => setPhase((p) => (p + 1) % 3), 2800);
    return () => clearInterval(timer);
  }, [inside]);

  if (inside) return children;

  const captions = [
    "Raw records identify people",
    "Identities are replaced and dates shifted",
    "Groups are counted. One person is never released",
  ];

  return (
    <div className="lp">
      <section className="lp-story">
        <div className="lp-logo">CipherSight</div>

        <h1>Answers about patients.<br /><em>Never the patients.</em></h1>
        <p>Hospitals hold answers researchers need, but raw records can’t be shared, and even a simple count can expose someone.</p>
        <p>CipherSight de-identifies the records and releases only counts, guarded by an auditor that blocks queries built to single a person out.</p>

        <div className="lp-stage" aria-hidden="true">
          {phase < 2 ? (
            <div className="lp-records">
              {ROWS.map((r, i) => (
                <div key={r[2]} className={"lp-row " + (phase ? "masked" : "")} style={{ transitionDelay: `${i * 150}ms` }}>
                  <b>{phase ? r[2] : r[0]}</b>
                  <span>{phase ? r[3] : r[1]}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="lp-dots">
              {DOTS.map((i) => (
                <i key={i} className={i === 77 ? "one" : i % 4 === 1 ? "group" : ""} style={{ animationDelay: `${(i % 24) * 30}ms` }} />
              ))}
            </div>
          )}
        </div>
        <div className="lp-steps">
          {captions.map((text, i) => (
            <button key={text} className={i === phase ? "on" : ""} onClick={() => setPhase(i)}>{text}</button>
          ))}
        </div>
        <small>Illustration with invented names. The project runs on synthetic patient data.</small>
      </section>

      <section className="lp-door">
        <form onSubmit={(e) => { e.preventDefault(); setInside(true); }}>
          <h2>Researcher sign-in</h2>
          <p>Ask how many patients match a condition, a drug or a lab result.</p>
          <label>Email<input type="email" defaultValue="researcher@demo.local" autoComplete="off" /></label>
          <label>Password<input type="password" defaultValue="demo" autoComplete="off" /></label>
          <button type="submit">Enter workspace</button>
          <small>Demo sign-in: nothing is checked, sent or stored. Please don’t type a real password.</small>
        </form>
      </section>
    </div>
  );
}
