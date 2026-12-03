# Program artifacts: AI evaluation program

The documents I'd produce running this as a program at work, written for the evaluation in this repo. Everything here comes from the real program: dates match the commit history, numbers match `results/`, and the issues are ones that actually happened.

**The program in one line:** decide, with evidence, whether the second "audit" model call in my insurance-claims AI product earns its cost, and whether that answer holds across models, using only free tools.

**Shape:** solo, 4 days (Nov 30 – Dec 3, 2026), with dependencies on five external vendors (Google Gemini API, Groq, Ollama, Streamlit Community Cloud, GitHub Actions). No team to manage, so the work here is the planning, risk and decision side of the job: scope, dependencies, re-planning when vendors failed, and a go/no-go call backed by data.

| # | Artifact | What it shows |
|---|---|---|
| 1 | [Program charter](01-charter.md) | Problem, scope, success criteria, constraints |
| 2 | [Milestone plan](02-plan.md) | Phases, dependencies, planned vs actual |
| 3 | [RAID log](03-raid-log.md) | Risks, assumptions, issues and decisions as they happened |
| 4 | [Status report: Dec 1](04-status-2026-12-01.md) | A week going wrong: second model blocked, re-plan |
| 5 | [Status report: Dec 3](05-status-2026-12-03.md) | Recovery and close |
| 6 | [Ship decision](06-ship-decision.md) | Go/no-go on the audit pass, with launch criteria |
| 7 | [Retrospective](07-retro.md) | What worked, what didn't, what changes |
