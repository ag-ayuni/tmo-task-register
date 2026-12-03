"""
The standard Activity / Task statuses (1.44, Reference data › Activity / Task statuses).

Each status belongs to a phase: Not started, Under way or Finished. The phase decides the dates and the % a
progress change needs, and how a task's progress follows its activities. The three standard statuses (one per
phase) can be renamed but not deleted; the others can be changed, added or removed (while unused).
"""

from __future__ import annotations

from .models import LookupValue

# value, phase, needs a reason, standard meaning, definition
STATUSES = [
    ("Not started", "not_started", False, "status_not_started", "The work has not started yet."),
    ("In progress", "in_progress", False, "status_in_progress", "The work is under way and on track."),
    ("At risk", "in_progress", True, "", "Under way, but the planned finish may be missed unless something changes."),
    ("Delayed", "in_progress", True, "", "Under way and behind its plan: the planned finish will be missed."),
    ("On hold", "in_progress", True, "", "Started, then paused on purpose (a decision, a priority, a budget)."),
    ("Blocked", "in_progress", True, "", "Started, but cannot go on until something outside the group is resolved."),
    ("Completed", "completed", False, "status_completed", "The work is finished."),
]


def ensure() -> int:
    """
    Make sure the standard statuses exist (an old backup restored, a fresh database), and give every
    activity, task and progress change without a status the standard one of its phase. Returns how many
    statuses were added.
    """
    from apps.register.models import Activity, ProgressUpdate, ProgressUpdateActivity, Task

    added, core = 0, {}
    key = LookupValue.ListKey.PROGRESS_STATUS
    configured = LookupValue.objects.filter(list_key=key).exists()
    for order, (value, phase, reason, semantic, definition) in enumerate(STATUSES, start=1):
        existing = LookupValue.objects.filter(list_key=key, semantic=semantic).first() if semantic else None
        existing = existing or LookupValue.objects.filter(list_key=key, value=value).first()
        if existing is None:
            if not semantic and configured:
                continue  # the list is configured: only the standard ones are put back
            existing = LookupValue.objects.create(
                list_key=key, value=value, phase=phase, needs_reason=reason, semantic=semantic,
                definition=definition, sort_order=order * 10,
            )  # fmt: skip
            added += 1
        if semantic:
            core[phase] = existing
    for model in (Task, Activity, ProgressUpdate, ProgressUpdateActivity):
        for phase, status in core.items():
            model.objects.filter(progress=phase, progress_status__isnull=True).update(progress_status=status)
    return added
