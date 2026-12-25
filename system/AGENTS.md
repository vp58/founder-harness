# Agent instructions (Codex and any agent that reads AGENTS.md)

`CLAUDE.md` is the source of truth for this folder. It is generated from `x_System/Assistant/bootstrap/rules.yaml`.

Claude Code loads the remaining rules by task through a hook. Other agents do not run that hook, so read every file in `x_System/Assistant/bootstrap/generated/codex/` in order at the start of work. Together they are the full rule set.

To change a rule, edit `rules.yaml` and run `python3 x_System/Assistant/bootstrap/build.py`. Never edit the generated files.
