"""
A partner link approved with no task of the partner group yet (1.50).

When the leader of a partner group approves a link (a partner row of another group's task) and the row names
no task of theirs, a Draft task is created in their register from the requesting task:

  * title and priority of the requesting task; the owner role is the partner's role (Enable or Support);
  * a description saying where it comes from, what is needed and when;
  * planned dates from "When needed": Before start → to finish the day before the requesting task starts;
    During execution → the requesting task's planned start and finish;
  * the workstream of the requesting task when it is shared by every group.

Both tasks then point at each other (the row's "Their task" is the new task, and the new task has a partner
row for the requesting group pointing back), so the link counts as agreed at once. The new task stays a Draft
for the partner group to complete and submit through the usual cycle.
"""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts import roles
from apps.core import audit
from apps.masterdata.models import LookupValue

from .models import Decision, Task, TaskPartner

LK = LookupValue.ListKey


def _owner_role_for(partner_role: LookupValue | None) -> LookupValue | None:
    """The owner role of the new task: Enable or Support, as the partner's role on the link."""
    if partner_role is None:
        return None
    wanted = partner_role.value.strip().lower()
    return (
        LookupValue.objects.filter(list_key=LK.OWNER_ROLE, semantic=wanted).first()
        or LookupValue.objects.filter(list_key=LK.OWNER_ROLE, value__iexact=partner_role.value.strip()).first()
    )


def _support_role() -> LookupValue | None:
    """The role of the requesting group on the new task's back row (it is supported by it)."""
    return LookupValue.objects.filter(list_key=LK.PARTNER_ROLE, value__iexact="Support").first()


def _dates(row: TaskPartner, source: Task):
    when = row.needed_when
    before_start = bool(when and (when.semantic == "before_start" or when.value.strip().lower() == "before start"))
    if before_start:
        finish = source.planned_start - timedelta(days=1) if source.planned_start else None
        return None, finish
    return source.planned_start, source.planned_finish


def _description(row: TaskPartner, source: Task) -> str:
    lines = [
        f"Created automatically when the {row.work_group.code} leader approved the link from "
        f"{source.code} – {source.title} ({source.work_group.code}).",
    ]
    if row.need.strip():
        lines.append(f"What {source.work_group.code} needs: {row.need.strip()}")
    if row.needed_when:
        lines.append(f"When needed: {row.needed_when.value}")
    lines.append("Complete the details, then submit it as usual.")
    return "\n".join(lines)[:3000]


def needs_task(row: TaskPartner) -> bool:
    """An approved link that names no task of the partner group (no number written)."""
    return row.review == Decision.APPROVED and row.their_task_id is None and not (row.their_task_ref or "").strip()


@transaction.atomic
def create_partner_task(row: TaskPartner, user) -> Task | None:
    """Create the partner group's Draft task for an approved link, and link both ways. None if not needed."""
    # Lock the row only (Postgres refuses FOR UPDATE on the optional joins), so two approvals at once
    # cannot create two tasks.
    row = (
        TaskPartner.objects.select_for_update(of=("self",))
        .select_related("task__work_group", "task__workstream", "work_group", "role", "needed_when")
        .get(pk=row.pk)
    )
    if not needs_task(row):
        return None
    source = row.task
    start, finish = _dates(row, source)
    if row.plan_start and row.plan_finish:  # the dates the group planned it for (Work Map)
        start, finish = row.plan_start, row.plan_finish
    workstream = source.workstream
    if workstream is not None and workstream.work_group_id not in (None, row.work_group_id):
        workstream = None
    task = Task.objects.create(
        work_group=row.work_group,
        title=source.title,
        description=_description(row, source),
        priority=source.priority,
        owner_role=_owner_role_for(row.role),
        workstream=workstream,
        planned_start=start,
        planned_finish=finish,
        status=Task.Status.DRAFT,
        is_sample=source.is_sample,
        created_from=source,
        created_by=user,
        updated_by=user,
    )
    now = timezone.now()
    # The new task names the requesting group, pointing back: agreed by the approval that created it.
    TaskPartner.objects.create(
        task=task,
        slot=1,
        work_group=source.work_group,
        role=_support_role(),
        need=f"Coordination with {source.code}: {source.title}"[:300],
        needed_when=row.needed_when,
        their_task_ref=source.code,
        their_task=source,
        review=Decision.APPROVED,
        review_note=f"Agreed when {task.work_group.code} approved the link from {source.code}.",
        reviewed_by=user,
        reviewed_at=now,
    )
    row.their_task_ref, row.their_task = task.code, task
    row.save(update_fields=["their_task_ref", "their_task"])

    audit.record(
        user,
        "create",
        "Task",
        task,
        f"{task.code} added as Draft from the approved link of {source.code}",
        changes={"Created from": [None, f"{source.code} – {source.title}"], "Readiness status": [None, "Draft"]},
    )
    audit.record(
        user,
        "update",
        "Partner row",
        source,
        f"{source.code} partner {row.work_group.code}: their task {task.code} created",
        changes={"Their task": [None, task.code]},
    )
    return task


# ---- A rejected link lets go of the task it named (1.58) --------------------------------------------------
def unlink_rejected(task: Task, user) -> list[str]:
    """
    Take the partner group's task off every rejected link of a task its group can edit (Draft or Needs
    completion). A submitted task is locked: its links let go when it comes back to its group. The row keeps
    the rejection, its reason and the number of the task it was about. Returns the numbers taken off.
    """
    if task.status not in roles.EDITABLE:
        return []
    gone = []
    rows = TaskPartner.objects.filter(task=task, review=Decision.REJECTED).exclude(their_task_ref="")
    for row in rows.select_related("work_group"):
        ref = row.their_task_ref
        row.rejected_task_ref, row.their_task_ref, row.their_task = ref, "", None
        row.save(update_fields=["rejected_task_ref", "their_task_ref", "their_task"])
        audit.record(
            user,
            "update",
            "Partner row",
            task,
            f"{task.code} partner {row.work_group.code}: {ref} unlinked, the link was rejected",
            changes={"Their task": [ref, None]},
        )
        gone.append(ref)
    if gone:
        getattr(task, "_prefetched_objects_cache", {}).pop("partners", None)
    return gone
