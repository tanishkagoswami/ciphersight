# AI log

Tools: Claude (design, most code, tests, documentation), Gemini (an alternative interface), Gemini API (the question interpreter inside the product).

| What AI got wrong | How it was noticed | What changed |
|---|---|---|
| Unit rule assumed one unit per test was correct and removed 14,680 lab rows | Count looked too high | Inspected values; relabelled instead |
| Embedded all code names at once and hit the free limit | 429 error | Batches of 90, cached |
| Missing API key shown as "could not turn this into a safe query" | Every question failed | Setup and call errors separated |
| Interpreter refused "How many patients have taken metformin?" after a new rule | Evaluation run | Added a clarification |
| Interpreter treated "list the names" as a count | Evaluation run | Added a rule and a server-side block |
| Old filters stayed after a refusal and could be counted | Manual testing | Filters clear when the question changes |

**Rejected:** fine-tuning a model; letting a model write or run pandas code; retrieval over patient records; Gemini's interface text that claimed refused questions never left the server.
