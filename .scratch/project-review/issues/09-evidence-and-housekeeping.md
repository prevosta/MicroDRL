# One results table, three trainings per claim, and stale docs

Status: ready-for-agent

## What

- **Results in one place:** a `RESULTS.md` (or a page of the dashboard) with every comparison that a decision rests on: what was compared, how many trainings, the numbers with error bars, where the files are. Today they are spread over tickets, `facts.md` and `runs/`.
- **Rule, in the README:** a claim that one variant is better needs at least 3 trainings each. `facts.md` itself calls its wall evidence "one run each".
- **README:** the default folder `runs/reaper` and the line that the bot always sees everything are out of date; say how to run the tests (ticket 02).
- **Tickets:** model-inputs 09 and 13 are open and blocked by resolved tickets: resolve or close them.
- **Skills:** `.claude/skills` holds skills for other kinds of projects (TypeScript, course exercises). List them for the user before removing any.
- **Decisions:** record the ones that are hard to reverse as ADRs in `docs/adr/`: the version is the number of commits, a Reaper is worth 3 workers, the ladder's limit for fights.
