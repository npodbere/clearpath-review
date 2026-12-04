"""Pre-check rules: ClearPath's compliance checklist written down so the computer can run it.

`run_rules` takes a version's copy and returns findings; saving them as flags is the caller's job
(the submissions API does it in the same transaction as the version).
"""

from app.rules.engine import Finding, run_rules

__all__ = ["Finding", "run_rules"]
