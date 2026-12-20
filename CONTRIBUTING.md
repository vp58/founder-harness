# Contributing to Founder Harness

Contributions are welcome, especially reusable rules, context-sweep adapters, and benchmark traps.

## Two Great First Contributions

1. **Add a starter rule:** Add a clean, generic rule to `config/rules.example.yaml` with a clear `invariant` explaining what is at stake, plus a unit test in `tests/`.
2. **Add a read-only connector adapter:** Implement a `ContextSource` in `adapters/` so pre-send sweeps can inspect another channel (email, chat, CRM, calendar, or memory engine).

## Pull Request Checklist

- Keep the core package dependency-free (Python 3.10+ standard library).
- Run the standalone unit suite: `python3 -m unittest discover -s tests -v`.
- Run the built-in leak audit: `python3 scripts/leak_audit.py .`.
- Keep all examples synthetic (`example.com`, `acme.example`, fictional contacts).
