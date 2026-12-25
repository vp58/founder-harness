# Router eval: Sonnet 5.5 vs Opus 5.5 for subagents

Question: can crons and chat workers default to Sonnet 5.5 instead of Opus 5.5 without losing quality?

## What it runs
- 12 read-only tasks in `tasks.py`, one per common job type: router-log report, cron log diagnosis, task verification, sheet update (dry run), image QA, deck edit (dry run), outbound pre-send check, Slack drafting, coding fix, routing judgment, thread summary, vault research.
- Fixtures are scratch copies built fresh into the run workspace (router log, cron error log, task note, thread transcript, plus seeded sheet, deck, email, banner and buggy code). Nothing live is touched.
- Each task runs on each model through headless `claude -p` on the first non-main router profile (c2 today), with Write, Edit, NotebookEdit, Agent and web tools disallowed and the vault hook layer on.

## How it scores
1. **Auto grade (0 to 1)** against fixed ground truth computed from the same fixture bytes.
2. **Em-dash check** on every answer.
3. **Blind pairwise judge**: answers shuffled as A and B, graded 1 to 10 by Codex (a different model family, so neither Claude grades itself). Claude Opus is the fallback judge.
4. **Cost and speed**: wall time, turns, output tokens and the CLI's reported cost per run.

## Run
```
python3 x_System/Assistant/router/evals/model-eval/run_eval.py                 # all tasks, 2 trials
python3 x_System/Assistant/router/evals/model-eval/run_eval.py --tasks T5,T9 --trials 1
python3 x_System/Assistant/router/evals/model-eval/run_eval.py --report <run_dir>
```
Results land in `x_System/Assistant/logs/router-evals/model-eval-<stamp>/` (gitignored). Dated summaries are kept in `results/`.
