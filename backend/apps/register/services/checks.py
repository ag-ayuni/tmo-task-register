"""
The automatic check, following sheet 5 (Check) of the Simplified Task Register.

It checks one task row together with its partner rows (what we need from each partner group, which
enables or supports us) and its activities.

"error"   must be fixed (red in the app)
"warning" still to complete before the task can be Ready to include (amber)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace
from datetime import date

from apps.masterdata.models import LookupValue

S = LookupValue.Semantic
DRAFT, NEEDS, READY, APPROVED, IN_PLAN = "draft", "needs_completion", "ready", "leader_approved", "in_master_plan"

LABELS = {
    "title": "Task",
    "direction": "Direction",
    "workstream": "Main workstream",
    "sub_objective": "Sub-objective",
    "owner_role": "Owner role",
    "planned_start": "Planned start",
    "planned_finish": "Planned finish",
    "status": "Readiness status",
    "activities": "Activities",
    "approval": "Leader approval",
    "reviews": "Link reviews",
}
REQUIRED = ("title", "direction", "workstream", "owner_role")
BEFORE_READY = ("planned_start", "planned_finish")
TASK_NUMBER = re.compile(r"^([A-Z]{2,5})-T\d{3}$")
MAX_ROWS = 20


@dataclass(frozen=True)
class Issue:
    field: str
    label: str
    message: str
    level: str  # "error" | "warning"
    # On a Draft task every point is "to complete" (1.40): a draft is work in progress, never "not OK".
    draft: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class PartnerData:
    """A partner row, saved or as typed in the form."""

    slot: int
    group_id: int | None
    group_code: str
    role_id: int | None
    need: str
    needed_when_id: int | None
    their_task_ref: str


def their_task_problem(ref: str, group_code: str) -> str | None:
    """Their task must be a task number of that group, written like HCM-T012."""
    match = TASK_NUMBER.match((ref or "").strip())
    if not match or match.group(1) != group_code:
        return f"Their task must be a task number of {group_code}, written like {group_code}-T012"
    return None


def is_submitted(status: str) -> bool:
    """Ready to include, Leader Approved or In Master Plan: the task went to its leader."""
    return status in (READY, APPROVED, IN_PLAN)


def partner_issues(p: PartnerData, own_group_id: int, submitted: bool = True) -> list[str]:
    """
    Problems of one partner row. Their task (the other group's task number) is optional since 1.50: when it is
    empty, the partner leader's approval creates the task in their register and fills it in.
    """
    out: list[str] = []
    if not p.role_id:
        out.append(f"Role {p.slot} is empty: choose Enable or Support for partner group {p.group_code}")
    if p.group_id == own_group_id:
        out.append("A partner must be another work group")
    if not (p.need or "").strip() and not p.needed_when_id and not (p.their_task_ref or "").strip():
        out.append("Partner details missing: fill in what we need and when")
        return out
    if not (p.need or "").strip():
        out.append("What we need is empty: name the output we need from them")
    if not p.needed_when_id:
        out.append("When needed is empty: Before start or During execution")
    if not (p.their_task_ref or "").strip():
        # 1.50: optional. Approving the link creates the partner group's task and fills it in.
        pass
    elif problem := their_task_problem(p.their_task_ref, p.group_code):
        out.append(problem)
    return out


def activity_issues(a, task_start: date | None, task_finish: date | None) -> list[str]:
    """The rules of sheet 4 (Activities) for one saved activity."""
    out: list[str] = []
    if a.finish_date < a.start_date:
        out.append("Finish is before Start")
    for owner in a.owners() if a.owner_mode in ("person", "people") else []:
        if owner.work_group_id != a.task.work_group_id:
            group, own = owner.work_group.code, a.task.work_group.code
            out.append(f"Owner {owner.name} is a member of {group}, not {own}: pick a member of {own}")
    if task_start and a.start_date < task_start:
        out.append("Start is before the task's planned start")
    if task_finish and a.finish_date > task_finish:
        out.append("Finish is after the task's planned finish")
    for p in sorted(a.predecessors.all(), key=lambda x: x.order):
        if p.pk == a.pk:
            out.append("A predecessor is this activity itself")
        elif p.task_id != a.task_id:
            out.append(f"Predecessor {p.code} belongs to another task: only activities of the same task")
        elif a.start_date <= p.finish_date:
            out.append(f"Start is not after the finish of predecessor {p.code}")
    return out


def partners_of(task) -> list[PartnerData]:
    if not task.pk:
        return []
    return [
        PartnerData(p.slot, p.work_group_id, p.work_group.code, p.role_id, p.need, p.needed_when_id, p.their_task_ref)
        for p in task.partners.all()
    ]


def check_task(task, partners: list[PartnerData] | None = None) -> list[Issue]:
    """Run every rule. The form passes `partners` as typed; left as None they are read from the saved task."""
    issues: list[Issue] = []

    def add(field: str, message: str, level: str = "error", label: str | None = None) -> None:
        issues.append(Issue(field, label or LABELS.get(field, field), message, level))

    def empty(field: str) -> bool:
        if hasattr(task, f"{field}_id"):
            return getattr(task, f"{field}_id") is None
        value = getattr(task, field)
        return value is None or (isinstance(value, str) and not value.strip())

    for f in REQUIRED:
        if empty(f):
            add(f, f"{LABELS[f]} is empty (required)")
    # Draft is a readiness status like the others (1.40): nothing to report on the status itself.

    ready = task.status in (READY, APPROVED, IN_PLAN)
    for f in BEFORE_READY:
        if empty(f):
            if ready:
                add(f, f'{LABELS[f]} is required before "Ready to include"')
            else:
                add(f, f'{LABELS[f]} is needed before the task can be "Ready to include"', "warning")

    if task.direction_id and task.direction.work_group_id != task.work_group_id:
        add("direction", "The direction belongs to another work group")
    if task.planned_start and task.planned_finish and task.planned_finish < task.planned_start:
        add("planned_finish", "Planned finish is before the planned start")

    from_form = partners is not None
    rows = partners_of(task) if partners is None else partners
    if len(rows) > MAX_ROWS:
        add("partners", f"A task can have up to {MAX_ROWS} partner groups", label="Partners")
    seen: set[int] = set()
    for p in rows:
        label = f"Partner group {p.slot}"
        if p.group_id in seen:
            add(f"partner_{p.slot}", f"{p.group_code} is named twice: name each partner once", label=label)
        seen.add(p.group_id)
        for message in partner_issues(p, task.work_group_id, is_submitted(task.status)):
            add(f"partner_{p.slot}", f"Partner {p.group_code}: {message}", label=label)

    if task.pk and not from_form:
        for message, level in review_issues(task):
            add("reviews", message, level)
    # The leader's decision (every task, once Ready) and the TMO's reason when it sent the task back.
    decision, note = getattr(task, "approval", "pending"), (getattr(task, "approval_note", "") or "").strip()
    tail = f": {note}" if note else ""
    if decision == "rejected":
        add("approval", f"Leader rejected this task{tail}")
    elif decision == "clarification":
        add("approval", f"Leader asks for clarification{tail}", "warning")
    elif decision == "pending" and task.status == READY:
        add("approval", "Waiting for the work group leader's decision", "warning")
    tmo_note = (getattr(task, "tmo_note", "") or "").strip()
    if tmo_note and task.status in (DRAFT, NEEDS):
        add("approval", f"TMO sent this task back: {tmo_note}", "warning")

    if task.pk and not from_form:
        for a in task.activities.all():
            for message in activity_issues(a, task.planned_start, task.planned_finish):
                add("activities", f"{a.code}: {message}")
    if task.status == DRAFT:
        issues = [replace(i, level="warning", draft=True) for i in issues]
    return issues


def missing_their_task(task, partners: list[PartnerData] | None = None) -> list[str]:
    """Partner groups whose row has no "Their task" yet (created when their leader approves the link, 1.50)."""
    rows = partners_of(task) if partners is None else partners
    return [p.group_code for p in rows if not (p.their_task_ref or "").strip()]


def links_waiting(task) -> list[str]:
    """
    The partner groups whose leader has not approved this task's link yet (1.51): every link needs its
    leader's approval before the task goes into the Master Plan, whether "Their task" was picked (an existing
    task of theirs) or left empty (the approval then creates it).
    """
    return [p.work_group.code for p in task.partners.all() if p.review != "approved"]


def review_issues(task) -> list[tuple[str, str]]:
    """What the other groups' leaders answered on this task's links: rejections are errors, questions warnings."""
    out: list[tuple[str, str]] = []
    rows = [("Partner", p.work_group.code, p) for p in task.partners.all()]
    for kind, code, row in rows:
        note = (row.review_note or "").strip()
        tail = f": {note}" if note else ""
        if row.review == "rejected":
            when = f" (they can do it from {row.review_date.isoformat()})" if row.review_date else ""
            out.append((f"{kind} {code}: {code} leader rejected this link{when}{tail}", "error"))
        elif row.review == "clarification":
            out.append((f"{kind} {code}: {code} leader asks for clarification{tail}", "warning"))
        elif row.review == "timeline":
            when = f" (proposed {row.review_date.isoformat()})" if row.review_date else ""
            out.append((f"{kind} {code}: {code} leader asks to change the timeline{when}{tail}", "warning"))
    return out


def is_ok(issues: list[Issue]) -> bool:
    """No error and nothing missing before Ready. A Draft's points are to complete, never "not OK"."""
    return not any(
        not i.draft and (i.level == "error" or (i.level == "warning" and i.field in BEFORE_READY)) for i in issues
    )


def summary(issues: list[Issue]) -> dict:
    return {
        "errors": sum(1 for i in issues if i.level == "error"),
        "warnings": sum(1 for i in issues if i.level == "warning"),
        # Points to complete on a Draft task (shown as "to complete", not as a problem).
        "todo": sum(1 for i in issues if i.draft),
        "ok": is_ok(issues),
    }
