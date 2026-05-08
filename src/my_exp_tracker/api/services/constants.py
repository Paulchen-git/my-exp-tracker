"""Domain constants and business rules.

Defines:
- Run status constants
- Valid state transitions
- Business constraints
"""

from __future__ import annotations

# ─── Run Status Constants ────────────────────────────────

class RunStatus:
    """Valid run statuses in the experiment lifecycle."""

    PENDING = "PENDING"
    """Run is created but not yet started."""

    RUNNING = "RUNNING"
    """Run is currently executing."""

    FINISHED = "FINISHED"
    """Run completed succesfully."""

    FAILED = "FAILED"
    """Run completed with failure."""

    CANCELED = "CANCELED"
    """Run was manually canceled."""

    ALL = {PENDING, RUNNING, FINISHED, FAILED, CANCELED}
    """Set of all valid statuses."""

    TERMINAL = {FINISHED, FAILED, CANCELED}
    """Set of terminal statuses (no further transitions allowed)."""


# ─── Valid State Transitions──────────────────────────────

RUN_STATUS_TRANSITIONS = {
    RunStatus.PENDING: {RunStatus.RUNNING},
    RunStatus.RUNNING: {RunStatus.FINISHED, RunStatus.FAILED, RunStatus.CANCELED},
    RunStatus.FINISHED: set(),
    RunStatus.FAILED: set(),
    RunStatus.CANCELED: set(),
}


# ─── Business Constraints ────────────────────────────────


ALLOW_METRICS_AFTER_RUN_COMPLETION = False
"""Whether to allow logging metrics after a run enters a terminal state.

If False (strict mode):
  - Metrics can only be logged while run.status == RUNNING
  - Raises ConstraintViolationError if attempted on finished run

If True (lenient mode):
  - Metrics can be logged regardless of run status
  - Useful for post-hoc analysis

Currently: STRICT mode (False) - enforces tight invariants.
"""
