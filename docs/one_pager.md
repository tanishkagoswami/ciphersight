# CipherSight: one-page summary

**Design.** Four CSVs → ingest → clean with a log → de-identify → pandas query engine → query auditor → API → React screen. `python run.py --data FOLDER` runs the pipeline. For English questions, LangChain retrieves code names, Gemini suggests filters, code validates them and the researcher confirms. No patient rows go to Gemini.

**Result.** 66 patients, matched by a separate plain-Python calculation, including after date shifting. Cleaning removed 1,249 repeated lab rows, blanked 70 stop dates and relabelled 27,443 units.

**Privacy.** Keyed-hash IDs, column allowlist, per-patient date shift, counts under 10 refused.

**Combined queries.** Two large counts can expose one person. Our auditor refuses a group that differs from an earlier released group by 1–9 people (idea from the brief's own question). It cannot stop every combination of three or more; next steps would be query budgets and differential privacy.

**Limits.** Pseudonymised is not anonymous. Identity check and keyword block are not exhaustive. The sign-in screen is a demo with no authentication. Drug-name cleaning is pattern-based. eGFR unit is an assumption. The AI can misread questions (17/18 on our own, tuned-on test set).

**Left out, and why.** Fine-tuning (no labelled data; counting must be exact). AI-written queries or cleaning (unpredictable, risky). Accounts and a database server (beyond 24 hours).

**AI log.** *Used for:* design discussion, most code, tests and documentation (Claude); an alternative interface (Gemini). I ran each step locally and checked outputs.
*Got wrong:* a unit rule removed 14,680 valid lab rows; a setup failure was reported as a bad question; a prompt rule made a valid question fail; old filters could be counted after a refusal.
*Changed or rejected:* corrected units after inspecting values; rejected fine-tuning; did not keep Gemini's screen, which repeated a typed name in its log and overstated its privacy block.
