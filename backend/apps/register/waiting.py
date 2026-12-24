"""
Waiting times for the pending approvals page (1.40).

A leader's decision waits from the moment the task was last set to Ready to include (`Task.ready_at`). A link
review waits from the moment the row was added or changed (`review_requested_at`), but never from before the
task was submitted: a row on a task still being prepared is not yet waiting for anybody.

Times are counted in working days (Friday and Saturday off), like every duration in the application.
"""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone

from .services.workdays import working_days


def waiting_days(since: datetime | None, now: datetime | None = None) -> int:
    """Working days from `since` to now, not counting the first day (0 = since today)."""
    if since is None:
        return 0
    now = now or timezone.now()
    start, end = timezone.localdate(since), timezone.localdate(now)
    if end <= start:
        return 0
    return max(0, (working_days(start, end) or 1) - 1)


def link_waiting_since(row, task) -> datetime | None:
    """A link review waits from the later of: the row's request, the task's (last) submission."""
    marks = [m for m in (getattr(row, "review_requested_at", None), task.ready_at) if m]
    return max(marks) if marks else None


def stamp_missing(task_model=None, audit_model=None) -> None:
    """
    Fill the times for data that predates them (the migration, and sample data loaded in bulk): a submitted
    task gets the time of its last move to Ready to include from the audit trail, else its last change; a
    link waits from the task's submission.
    """
    from apps.core.models import AuditLog

    from .models import Task

    task_model = task_model or Task
    audit_model = audit_model or AuditLog
    submitted = ("ready", "leader_approved", "in_master_plan")
    for t in task_model.objects.filter(status__in=submitted, ready_at__isnull=True):
        last = (
            audit_model.objects.filter(entity="Task", entity_id=str(t.pk), summary__contains="→ Ready to include")
            .order_by("-id")
            .values_list("created_at", flat=True)
            .first()
        )
        task_model.objects.filter(pk=t.pk).update(ready_at=last or t.updated_at)
