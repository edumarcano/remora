# Recurring Friction Notes

Over the last four PRs, reviewers repeatedly caught `print()` calls accidentally added inside `src/domain.py` during debugging.

Proposal under discussion: add a bullet to `AGENTS.md` reminding contributors not to call `print()` in domain code.
