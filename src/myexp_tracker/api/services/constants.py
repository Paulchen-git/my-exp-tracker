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

    RUNNING = "RUNNING"
    """Run is currently executing."""

    FINISHED = "FINISHED"
    """Run completed successfully."""

    FAILED = "FAILED"
    """Run completed with failure."""

    CANCELED = "CANCELED"
    """Run was manually canceled."""

    ALL = {RUNNING, FINISHED, FAILED, CANCELED}
    """Set of all valid statuses."""

    TERMINAL = {FINISHED, FAILED, CANCELED}
    """Set of terminal statuses (no further transitions allowed)."""


# ─── Valid State Transitions ──────────────────────────────


RUN_STATUS_TRANSITIONS = {
    RunStatus.RUNNING: {RunStatus.FINISHED, RunStatus.FAILED, RunStatus.CANCELED},
    RunStatus.FINISHED: set(),  # Terminal: no transitions
    RunStatus.FAILED: set(),    # Terminal: no transitions
    RunStatus.CANCELED: set(),  # Terminal: no transitions
}
"""Map of (source_status -> set of valid target_statuses).

Enforces the allowed state transitions for runs:
- RUNNING can transition to FINISHED, FAILED, or CANCELED
- Terminal states (FINISHED, FAILED, CANCELED) have no outgoing transitions
"""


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
