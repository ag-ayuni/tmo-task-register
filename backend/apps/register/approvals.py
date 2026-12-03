"""
TMO Escalation (1.40): every leader decision still to come, with how long it has been waiting.

Two kinds of approval are tracked, both decided by a work group leader (or their delegate):
  leader  a task set to Ready to include waits for its own group's leader (Direct, Enable or Support tasks).
  link    a partner row (what a task needs from another group, which enables or supports it) waits for the review of
          the other group's leader.

A decision waiting longer than the TMO escalation days (System settings, working days) is escalated: the TMO
sees it in the escalation zone of the approvals page, and the leader sees it flagged on their desk.

Lateness (1.46): Master Plan tasks past their planned start and not started, or past their planned finish and
not finished, with how many working days late and how many of their activities are late. The page is open
to every work group (Focal Points and leaders see their own groups), so the escalations and the lateness
reach the people who can act on them.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts import policy, roles
from apps.masterdata.models import WorkGroup

from .models import Decision, Task, TaskPartner
from .serializers import person
from .services.checks import check_task, summary
from .waiting import link_waiting_since, waiting_days

__all__ = ["dependencies", "escalation_days", "link_waiting_since", "tracker", "waiting_days"]

SUBMITTED = (Task.Status.READY, Task.Status.LEADER_APPROVED, Task.Status.IN_MASTER_PLAN)


def escalation_days() -> int:
    return int(policy.current().tmo_escalation_days or 5)


def _leaders() -> dict[int, str]:
    return {g.id: person(g.leader) for g in WorkGroup.objects.select_related("leader")}


def leader_row(task: Task, user, days: int, leaders: dict[int, str], now) -> dict:
    """A task waiting for its own group's leader."""
    since = task.ready_at
    wait = waiting_days(since, now)
    return {
        "id": task.id,
        "code": task.code,
        "title": task.title,
        "work_group": task.work_group_id,
        "work_group_code": task.work_group.code,
        "leader": leaders.get(task.work_group_id, ""),
        "owner_role": task.owner_role.value if task.owner_role_id else "",
        "priority": task.priority,
        "status": task.status,
        "approval": task.approval,
        "check_summary": summary(check_task(task)),
        "planned_start": task.planned_start,
        "waiting_since": since,
        "waiting_days": wait,
        "escalated": wait > days,
        "can_decide": roles.can_approve_task(user, task),
    }


def link_row(kind: str, row, user, days: int, leaders: dict[int, str], now) -> dict:
    """A partner row: the partner group's leader reviews it."""
    task = row.task
    group = row.work_group
    submitted = task.status in SUBMITTED
    pending = row.review == Decision.PENDING
    since = link_waiting_since(row, task) if submitted and pending else None
    wait = waiting_days(since, now) if since else 0
    their = row.their_task
    return {
        "kind": kind,
        "id": row.id,
        "task": task.id,
        "task_code": task.code,
        "task_title": task.title,
        "task_status": task.status,
        "priority": task.priority,
        "from_group": task.work_group.code,
        "from_group_id": task.work_group_id,
        "group": group.code if group else "",
        "group_id": group.id if group else None,
        "group_leader": leaders.get(group.id, "") if group else "",
        "what": row.need,
        "their_task_ref": row.their_task_ref,
        "their_task": their.id if their else None,
        "their_task_status": their.status if their else "",
        "review": row.review,
        "review_note": row.review_note,
        "reviewed_by_name": person(row.reviewed_by),
        "reviewed_at": row.reviewed_at,
        "submitted": submitted,
        "waiting_since": since,
        "waiting_days": wait,
        "escalated": bool(since) and wait > days,
        "role": row.role.value if row.role_id else "",
        "can_review": bool(group) and roles.can_review_link(user, group.id),
    }


def _links(partners: QuerySet) -> list[tuple[str, object]]:
    partners = partners.select_related("task__work_group", "work_group", "their_task", "reviewed_by", "role")
    return [("partner", p) for p in partners.order_by("task__code", "slot")]


def tracker(user, group_id: int | None = None) -> dict:
    """
    Every decision still waiting: tasks Ready to include (their leader) and the pending links of submitted
    tasks (the other group's leader). The TMO, administrators and viewers see all groups; a leader or a team
    sees what involves their groups (their tasks, or links pointing at them).
    """
    days, now, leaders = escalation_days(), timezone.now(), _leaders()
    groups = None if roles.sees_all(user) else (roles.decide_group_ids(user) | _team_groups(user))
    tasks = Task.objects.filter(status=Task.Status.READY).select_related("work_group", "owner_role", "direction")
    tasks = tasks.prefetch_related("partners__work_group", "activities")
    partners = TaskPartner.objects.filter(review=Decision.PENDING, task__status__in=SUBMITTED)
    if groups is not None:
        tasks = tasks.filter(work_group_id__in=groups)
        partners = partners.filter(Q(task__work_group_id__in=groups) | Q(work_group_id__in=groups))
    if group_id is not None:
        tasks = tasks.filter(work_group_id=group_id)
        partners = partners.filter(Q(task__work_group_id=group_id) | Q(work_group_id=group_id))
    leader = sorted((leader_row(t, user, days, leaders, now) for t in tasks), key=lambda r: -r["waiting_days"])
    links = sorted(
        (link_row(k, r, user, days, leaders, now) for k, r in _links(partners)),
        key=lambda r: -r["waiting_days"],
    )
    every = leader + links
    late = late_tasks(user, group_id)
    return {
        "late": late,
        "escalation_days": days,
        "generated_at": now,
        "leader": leader,
        "links": links,
        "summary": {
            "leader_pending": len(leader),
            "links_pending": len(links),
            "escalated": sum(1 for r in every if r["escalated"]),
            "escalated_leader": sum(1 for r in leader if r["escalated"]),
            "escalated_links": sum(1 for r in links if r["escalated"]),
            "oldest_days": max((r["waiting_days"] for r in every), default=0),
            "late": len(late),
            # What a Focal Point or leader must act on: decisions of their groups escalated, and late tasks.
            "mine_escalated": sum(1 for r in leader if r["escalated"] and r["can_decide"])
            + sum(1 for r in links if r["escalated"] and r["can_review"]),
        },
    }


def dependencies(user, group_ids: set[int]) -> list[dict]:
    """
    What the given groups' tasks depend on: their partner rows with other
    groups, whatever the answer, so the leader sees what is approved, still pending and for how long.
    """
    days, now, leaders = escalation_days(), timezone.now(), _leaders()
    partners = TaskPartner.objects.filter(task__work_group_id__in=group_ids).exclude(work_group_id__in=group_ids)
    return [link_row(k, r, user, days, leaders, now) for k, r in _links(partners)]


def late_activity(a, today) -> str:
    """'start' (not started after its planned start), 'finish' (not finished after its planned finish) or ''."""
    if a.progress == Task.Progress.NOT_STARTED and a.start_date and a.start_date < today:
        return "start"
    if a.progress != Task.Progress.COMPLETED and a.finish_date and a.finish_date < today:
        return "finish"
    return ""


def days_late(planned, today) -> int:
    """Working days since the planned date (the day after it counts as the first)."""
    from datetime import timedelta

    from .services.workdays import working_days

    if not planned or planned >= today:
        return 0
    return working_days(planned + timedelta(days=1), today) or 0


def late_tasks(user, group_id: int | None = None) -> list[dict]:
    """Master Plan tasks late to start or to finish, most late first, for the groups the person sees."""
    from .visibility import tasks as visible

    today = timezone.localdate()
    qs = Task.objects.filter(status=Task.Status.IN_MASTER_PLAN).exclude(progress=Task.Progress.COMPLETED)
    qs = visible(user, qs).select_related("work_group", "progress_status").prefetch_related("activities")
    if group_id is not None:
        qs = qs.filter(work_group_id=group_id)
    leaders = _leaders()
    rows = []
    for t in qs:
        late_start = t.progress == Task.Progress.NOT_STARTED and t.planned_start and t.planned_start < today
        late_finish = t.planned_finish and t.planned_finish < today
        acts = [a for a in t.activities.all() if late_activity(a, today)]
        if not (late_start or late_finish or acts):
            continue
        kind = "finish" if late_finish else "start" if late_start else "activities"
        planned = t.planned_finish if late_finish else t.planned_start if late_start else None
        days = days_late(planned, today) if planned else max(
            (days_late(a.finish_date if late_activity(a, today) == "finish" else a.start_date, today) for a in acts),
            default=0,
        )  # fmt: skip
        rows.append({
            "id": t.id, "code": t.code, "title": t.title, "work_group": t.work_group_id,
            "work_group_code": t.work_group.code, "leader": leaders.get(t.work_group_id, ""), "priority": t.priority,
            "planned_start": t.planned_start, "planned_finish": t.planned_finish, "progress": t.progress,
            "status_label": t.progress_status.value if t.progress_status_id else "",
            "progress_percent": t.progress_percent, "late": kind, "days_late": days,
            "late_activities": len(acts), "activities": len(t.activities.all()),
            "can_update": _can_progress(user, t),
        })  # fmt: skip
    return sorted(rows, key=lambda r: -r["days_late"])


def _can_progress(user, task) -> bool:
    from .progress import can_request

    return can_request(user, task)


def _team_groups(user) -> set[int]:
    from .visibility import my_groups

    return set(my_groups(user))


# ---- Filters (1.42) ---------------------------------------------------------------------------------
FILTERS = ("q", "decides", "owner", "priority", "waiting", "min_days")


def _text(row: dict) -> str:
    keys = ("code", "title", "task_code", "task_title", "what", "their_task_ref", "work_group_code", "from_group",
            "group", "leader", "group_leader", "owner_role", "role")  # fmt: skip
    return " ".join(str(row.get(k) or "") for k in keys).lower()


def keep(row: dict, f: dict) -> bool:
    """One waiting decision against the page's filters (the same rules as the web page)."""
    decides = row.get("work_group_code") if "code" in row else row.get("group")
    owner = row.get("work_group_code") if "code" in row else row.get("from_group")
    if f.get("q") and f["q"].lower() not in _text(row):
        return False
    if f.get("decides") and decides != f["decides"]:
        return False
    if f.get("owner") and owner != f["owner"]:
        return False
    if f.get("priority") and row.get("priority") != f["priority"]:
        return False
    if f.get("waiting") == "escalated" and not row["escalated"]:
        return False
    if f.get("waiting") == "on_time" and row["escalated"]:
        return False
    return not (f.get("min_days") and row["waiting_days"] < f["min_days"])


def filtered(data: dict, f: dict) -> dict:
    """The tracker with only the rows that pass the filters, and its summary counted again."""
    if not any(f.values()):
        return data
    leader = [r for r in data["leader"] if keep(r, f)]
    links = [r for r in data["links"] if keep(r, f)]
    every = leader + links
    return {**data, "leader": leader, "links": links, "filters": f, "summary": {
        "leader_pending": len(leader),
        "links_pending": len(links),
        "escalated": sum(1 for r in every if r["escalated"]),
        "escalated_leader": sum(1 for r in leader if r["escalated"]),
        "escalated_links": sum(1 for r in links if r["escalated"]),
        "oldest_days": max((r["waiting_days"] for r in every), default=0),
        "late": data["summary"].get("late", 0), "mine_escalated": data["summary"].get("mine_escalated", 0),
    }}  # fmt: skip


# ---- Excel export (1.41) ----------------------------------------------------------------------------
TABLES = {"leader": "Leader decisions", "links": "Link reviews", "escalated": "Escalation zone"}
STATUS = dict(Task.Status.choices)
PRIORITY = dict(Task.Priority.choices)


def _when(value) -> str:
    return f"{timezone.localtime(value):%Y-%m-%d %H:%M}" if value else ""


def export_workbook(data: dict, table: str) -> bytes:
    """The tracker's tables as an Excel file: one table, or (table "all") every one on its own sheet."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Font

    from apps.backup.excel import _sheet

    limit = data["escalation_days"]
    leader_headers = ["Task ID", "Task", "Work group", "Waiting for (leader)", "Type", "Priority", "Check",
                      "Submitted", "Waiting (working days)", "Escalated"]  # fmt: skip
    link_headers = ["Task ID", "Task", "Task status", "Task's group", "Partner group", "Waiting for (leader)",
                    "Role", "What they need", "Their task", "Their task status", "Priority", "Waiting since",
                    "Waiting (working days)", "Escalated"]  # fmt: skip

    def leader_rows(rows):
        for r in rows:
            check = r["check_summary"]
            ok = "OK" if check["ok"] and not check["errors"] else f"{check['errors']} to fix"
            yield [r["code"], r["title"], r["work_group_code"], r["leader"], r["owner_role"],
                   PRIORITY.get(r["priority"]), ok,
                   _when(r["waiting_since"]), r["waiting_days"], "Yes" if r["escalated"] else ""]  # fmt: skip

    def link_rows(rows):
        for r in rows:
            yield [r["task_code"], r["task_title"], STATUS.get(r["task_status"]), r["from_group"], r["group"],
                   r["group_leader"], r.get("role", ""), r["what"], r["their_task_ref"],
                   STATUS.get(r["their_task_status"], ""), PRIORITY.get(r["priority"]), _when(r["waiting_since"]),
                   r["waiting_days"], "Yes" if r["escalated"] else ""]  # fmt: skip

    wb = Workbook()
    about = wb.active
    about.title = "About"
    about.append(["TMO Escalation"])
    about["A1"].font = Font(bold=True, size=14)
    about.append(["Exported", _when(timezone.now())])
    about.append(["Escalation after", f"{limit} working days (Friday and Saturday off)"])
    sm = data["summary"]
    about.append(["Waiting", f"{sm['leader_pending']} leader decisions, {sm['links_pending']} link reviews; "
                  f"{sm['escalated']} escalated"])  # fmt: skip
    labels = {"q": "Search", "decides": "Deciding group", "owner": "Task's group", "priority": "Priority",
              "waiting": "Waiting", "min_days": "Waiting at least (working days)"}  # fmt: skip
    for k, v in (data.get("filters") or {}).items():
        if v:
            about.append([f"Filter: {labels[k]}", str(v)])
    if table in ("leader", "all"):
        _sheet(wb, TABLES["leader"], leader_headers, leader_rows(data["leader"]))
    if table in ("links", "all"):
        _sheet(wb, TABLES["links"], link_headers, link_rows(data["links"]))
    if table in ("escalated", "all"):
        late_leader = [r for r in data["leader"] if r["escalated"]]
        late_links = [r for r in data["links"] if r["escalated"]]
        headers = ["Kind", *link_headers]
        rows = [["Leader decision", r["code"], r["title"], STATUS.get(r["status"]), r["work_group_code"], "",
                 r["leader"], r["owner_role"], "", "", "", PRIORITY.get(r["priority"]), _when(r["waiting_since"]),
                 r["waiting_days"], "Yes"] for r in late_leader]  # fmt: skip
        rows += [["Partner review", *row] for row in link_rows(late_links)]
        rows.sort(key=lambda x: -(x[-2] or 0))
        _sheet(wb, TABLES["escalated"], headers, rows)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
