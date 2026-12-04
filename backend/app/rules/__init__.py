"""Pre-check rules: ClearPath's compliance checklist written down so the computer can run it.

`run_rules` takes a version's copy and returns findings. It doesn't save anything: storing findings
as flags is the caller's job, and isn't wired in yet (it comes with the submissions API, in the same
transaction as the version).
"""

from app.rules.engine import Finding, run_rules

__all__ = ["Finding", "run_rules"]
