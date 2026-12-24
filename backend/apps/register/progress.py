"""
Plan progress (1.41; by activity since 1.43): the tasks in the Master Plan and how far they are.

Every task included in the Master Plan, and each of its activities, starts "Not started". The group's Focal
Point (or leader) opens the task and updates its activities: status (Not started, In progress, Completed), %
done, actual start and finish. The task's progress is worked out from them (read only): its % is the average
of its activities weighted by their planned working days; it is Completed when all are, Not started while
none has started, In progress otherwise. A task without activities is updated as a whole. The change goes to
the TMO, who approves it (then it is in the plan) or rejects it with a reason. A new request while one is
waiting replaces it.

GET  /api/progress/                          the tasks in the plan with their progress and any waiting change
POST /api/progress/<task id>/request/         {note, activities: [{activity, progress, progress_percent,
                                             actual_start, actual_finish}]}; a task without activities:
                                             {progress, progress_percent, actual_start, actual_finish, note}
POST /api/progress/requests/<id>/decide/      {decision: approved | rejected, note}
POST /api/progress/requests/<id>/withdraw/    the person who asked (or an administrator) takes it back
GET  /api/progress/<task id>/history/         every request on the task, newest first
"""

from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import roles
from apps.core import audit
from apps.masterdata.models import LookupValue

from . import visibility
from .extra_fields import add_to_rows as add_extra_fields
from .models import Activity, ProgressUpdate, ProgressUpdateActivity, Task
from .serializers import person
from .services.workdays import working_days

P = Task.Progress
# The values a progress change carries; "progress_status" is the status's id (Reference data, 1.44) and
# "progress" its phase (Not started, Under way, Finished), which the dates, the % and the roll-up rely on.
VALUE_FIELDS = ("progress", "progress_status", "progress_percent", "actual_start", "actual_finish")
SAVE_FIELDS = ["progress", "progress_status", "progress_percent", "actual_start", "actual_finish"]


def values_of(obj) -> dict:
    out = {f: getattr(obj, f) for f in VALUE_FIELDS if f != "progress_status"}
    out["progress_status"] = obj.progress_status_id
    return out


def apply_values(obj, vals: dict) -> None:
    for f, v in vals.items():
        setattr(obj, "progress_status_id" if f == "progress_status" else f, v)


def statuses() -> dict[int, LookupValue]:
    """The Activity / Task statuses, by id (Reference data)."""
    return {s.id: s for s in LookupValue.objects.filter(list_key=LookupValue.ListKey.PROGRESS_STATUS)}


def core_status(phase: str, known: dict[int, LookupValue] | None = None) -> int | None:
    """The standard status of a phase (Not started, In progress, Completed)."""
    meaning = {P.NOT_STARTED: "status_not_started", P.IN_PROGRESS: "status_in_progress",
               P.COMPLETED: "status_completed"}[phase]  # fmt: skip
    for st in (known or statuses()).values():
        if st.semantic == meaning:
            return st.id
    return None


def weight(a: Activity) -> int:
    """An activity counts in its task's % by its planned duration in working days (at least 1)."""
    return max(1, working_days(a.start_date, a.finish_date) or 1)


# ---- Planned against actual (1.49) ------------------------------------------------------------------
# Planned % by today: the share of the planned working days already past. The gap is actual − planned
# (percentage points): on track (green) when at most AMBER_GAP points behind, watch (amber) up to RED_GAP
# points behind, behind (red) beyond.
AMBER_GAP = 5
RED_GAP = 15


def planned_percent_of(start, finish, today) -> int | None:
    """How far work planned from `start` to `finish` should be today (0–100), or None without dates."""
    if not start or not finish or finish < start:
        return None
    if today < start:
        return 0
    if today >= finish:
        return 100
    total = working_days(start, finish) or 1
    done = working_days(start, today) or 0
    return max(0, min(100, round(100 * done / total)))


def task_weight(t: Task, acts: list[Activity]) -> int:
    """A task counts in a group's or the plan's average by its planned duration in working days."""
    days = working_days(t.planned_start, t.planned_finish)
    if days:
        return days
    return sum(weight(a) for a in acts) or 1


def planned_percent(t: Task, acts: list[Activity], today) -> int | None:
    """
    Planned % by today: from its activities' planned dates, weighted by their duration (as the actual % is);
    from the task's planned dates when it has no dated activities.
    """
    dated = [(planned_percent_of(a.start_date, a.finish_date, today), weight(a)) for a in acts]
    dated = [(p, w) for p, w in dated if p is not None]
    if dated:
        return round(sum(p * w for p, w in dated) / sum(w for _, w in dated))
    return planned_percent_of(t.planned_start, t.planned_finish, today)


def schedule(actual: int, planned: int | None, phase: str) -> str:
    """green (on track or ahead), amber (a little behind), red (behind), or "" (no planned dates)."""
    if planned is None:
        return ""
    if phase == P.COMPLETED:
        return "green"
    gap = actual - planned
    if gap >= -AMBER_GAP:
        return "green"
    return "amber" if gap >= -RED_GAP else "red"


def rollup(rows: list[tuple[dict, int]], known: dict[int, LookupValue] | None = None) -> dict:
    """
    The task's progress from its activities' values (each with its weight): % weighted by planned working
    days; Finished when all are, Not started while none has started, otherwise Under way with the most
    serious status of the activities under way (the one furthest down the Reference data list).
    """
    known = known if known is not None else statuses()
    blank = {"progress": P.NOT_STARTED, "progress_status": core_status(P.NOT_STARTED, known), "progress_percent": 0,
             "actual_start": None, "actual_finish": None}  # fmt: skip
    if not rows:
        return blank
    phases = {v["progress"] for v, _ in rows}
    total = sum(w for _, w in rows)
    pct = round(sum(v["progress_percent"] * w for v, w in rows) / total)
    starts = [v["actual_start"] for v, _ in rows if v["actual_start"]]
    if phases == {P.COMPLETED}:
        finishes = [v["actual_finish"] for v, _ in rows if v["actual_finish"]]
        return {"progress": P.COMPLETED, "progress_status": core_status(P.COMPLETED, known), "progress_percent": 100,
                "actual_start": min(starts, default=None), "actual_finish": max(finishes, default=None)}  # fmt: skip
    if phases == {P.NOT_STARTED}:
        return blank
    under_way = [known[v["progress_status"]] for v, _ in rows
                 if v["progress"] == P.IN_PROGRESS and v["progress_status"] in known]  # fmt: skip
    worst = max(under_way, key=lambda st: (st.sort_order, st.id), default=None)
    return {"progress": P.IN_PROGRESS, "progress_status": worst.id if worst else core_status(P.IN_PROGRESS, known),
            "progress_percent": min(99, pct), "actual_start": min(starts, default=None),
            "actual_finish": None}  # fmt: skip


def rollup_task(task: Task, save: bool = True) -> dict:
    """Work the task's progress out again from its activities (after an administrator changes them)."""
    acts = list(task.activities.all())
    if not acts:
        return values_of(task)
    vals = rollup([(values_of(a), weight(a)) for a in acts])
    if save and vals != values_of(task):
        apply_values(task, vals)
        task.save(update_fields=[*SAVE_FIELDS, "updated_at"])
    return vals


def resolve_status(attrs: dict, known: dict[int, LookupValue]) -> dict[str, str]:
    """
    Fill the status and its phase: from `status` (a Reference data status) when given, else the standard
    status of `progress`. Returns the errors by field.
    """
    sid = attrs.pop("status", None)
    if sid is not None:
        st = known.get(sid)
        if st is None or not st.phase:
            return {"status": "Pick a status from the list (Reference data › Activity / Task statuses)."}
        attrs["progress"], attrs["progress_status"] = st.phase, st.id
        return {}
    if not attrs.get("progress"):
        return {"status": "Pick a status."}
    attrs["progress_status"] = core_status(attrs["progress"], known)
    return {}


def check_values(attrs: dict, planned_start=None) -> dict[str, str]:
    """Clean one set of progress values in place; return the errors by field."""
    today = timezone.localdate()
    state, pct = attrs["progress"], attrs["progress_percent"]
    start, finish = attrs.get("actual_start"), attrs.get("actual_finish")
    errors: dict[str, str] = {}
    if state == P.NOT_STARTED:
        attrs.update(progress_percent=0, actual_start=None, actual_finish=None)
        return errors
    if not start:
        errors["actual_start"] = "Give the date the work actually started."
    elif start > today:
        errors["actual_start"] = "The actual start cannot be in the future."
    elif planned_start and (planned_start - start).days > 366:
        errors["actual_start"] = "The actual start is more than a year before the planned start: check the date."
    if state == P.IN_PROGRESS:
        attrs["actual_finish"] = None
        if pct >= 100:
            errors["progress_percent"] = "100% means Completed: choose a finished status, or a lower percentage."
    if state == P.COMPLETED:
        attrs["progress_percent"] = 100
        if not finish:
            errors["actual_finish"] = "Give the date the work actually finished."
        elif finish > today:
            errors["actual_finish"] = "The actual finish cannot be in the future."
        elif start and finish < start:
            errors["actual_finish"] = "The actual finish cannot be before the actual start."
    return errors


def can_request(user, task: Task) -> bool:
    """The group's Focal Point or leader (or an administrator), for a task in the Master Plan."""
    if task.status != Task.Status.IN_MASTER_PLAN:
        return False
    return roles.is_admin(user) or task.work_group_id in roles.work_group_ids(user)


def can_decide(user) -> bool:
    return roles.is_tmo(user) or roles.is_admin(user)


def _update_row(u: ProgressUpdate | None) -> dict | None:
    if u is None:
        return None
    return {
        "id": u.id,
        "task_code": u.task.code,
        "progress": u.progress,
        "progress_status": u.progress_status_id,
        "status_label": _label(u.progress_status, u.progress),
        "progress_percent": u.progress_percent,
        "actual_start": u.actual_start,
        "actual_finish": u.actual_finish,
        "note": u.note,
        "requested_by": person(u.requested_by),
        "requested_at": u.requested_at,
        "decision": u.decision,
        "decided_by": person(u.decided_by),
        "decided_at": u.decided_at,
        "decision_note": u.decision_note,
        "activities": [_activity_row(r, u) for r in u.activity_rows.all()],
    }


def _label(st: LookupValue | None, phase: str) -> str:
    return st.value if st else dict(P.choices).get(phase, phase)


def _activity_row(r: ProgressUpdateActivity, u: ProgressUpdate) -> dict:
    a = r.activity
    row = {"activity": a.id, "code": f"{u.task.code}-A{a.order:02d}", "name": a.name, **values_of(r),
           "status_label": _label(r.progress_status, r.progress)}  # fmt: skip
    if u.decision == ProgressUpdate.Decision.PENDING:
        # What the plan shows now.
        row["before"] = values_of(a) | {"status_label": _label(a.progress_status, a.progress)}
    return row


def _row(t: Task, user, pending: ProgressUpdate | None, last: ProgressUpdate | None, today) -> dict:
    acts = list(t.activities.all())
    planned = planned_percent(t, acts, today)
    late_start = t.progress == P.NOT_STARTED and bool(t.planned_start and t.planned_start < today)
    late_finish = t.progress != P.COMPLETED and bool(t.planned_finish and t.planned_finish < today)
    return {
        "id": t.id,
        "code": t.code,
        "title": t.title,
        "work_group": t.work_group_id,
        "work_group_code": t.work_group.code,
        "priority": t.priority,
        "planned_start": t.planned_start,
        "planned_finish": t.planned_finish,
        "progress": t.progress,
        "progress_status": t.progress_status_id,
        "status_label": _label(t.progress_status, t.progress),
        "progress_percent": t.progress_percent,
        "actual_start": t.actual_start,
        "actual_finish": t.actual_finish,
        "progress_note": t.progress_note,
        "progress_at": t.progress_at,
        "late_start": late_start,
        "late_finish": late_finish,
        # 1.49: planned % by today, the gap with the actual %, its colour, and the task's weight.
        "planned_percent": planned,
        "variance": None if planned is None else t.progress_percent - planned,
        "schedule": schedule(t.progress_percent, planned, t.progress),
        "weight": task_weight(t, acts),
        "duration_days": working_days(t.planned_start, t.planned_finish),
        "pending": _update_row(pending) | {"can_withdraw": pending.requested_by_id == user.id or roles.is_admin(user)}
        if pending
        else None,
        "last_decision": _update_row(last),
        "can_request": can_request(user, t),
    }


def _weighted(rows: list[dict], key: str) -> float:
    total = sum(r["weight"] for r in rows)
    return round(sum(r[key] * r["weight"] for r in rows) / total, 1) if total else 0


class ProgressListView(APIView):
    @extend_schema(parameters=[OpenApiParameter("work_group", int)], responses={200: dict})
    def get(self, request):
        user = request.user
        qs = visibility.tasks(user, Task.objects.filter(status=Task.Status.IN_MASTER_PLAN))
        qs = qs.select_related("work_group", "progress_status").prefetch_related("activities")
        wg = request.query_params.get("work_group")
        if wg:
            if not str(wg).isdigit():
                raise ValidationError({"work_group": "Pick a work group by its number."})
            qs = qs.filter(work_group_id=int(wg))
        tasks = list(qs.order_by("work_group__code", "code"))
        ids = [t.id for t in tasks]
        updates = ProgressUpdate.objects.filter(task_id__in=ids).select_related("requested_by", "decided_by", "task")
        updates = updates.select_related("progress_status").prefetch_related(
            "activity_rows__activity__progress_status", "activity_rows__progress_status"
        )
        pending, last = {}, {}
        for u in updates:  # newest first
            if u.decision == ProgressUpdate.Decision.PENDING:
                pending.setdefault(u.task_id, u)
            elif u.decision in (ProgressUpdate.Decision.APPROVED, ProgressUpdate.Decision.REJECTED):
                last.setdefault(u.task_id, u)
        today = timezone.localdate()
        rows = [_row(t, user, pending.get(t.id), last.get(t.id), today) for t in tasks]
        add_extra_fields(rows, user)  # 1.50.2: the TMO searches the tracker on its additional fields
        count = lambda key: sum(1 for r in rows if r["progress"] == key)  # noqa: E731
        return Response({
            "can_decide": can_decide(user),
            "tasks": rows,
            "summary": {
                "total": len(rows),
                "not_started": count(P.NOT_STARTED),
                "in_progress": count(P.IN_PROGRESS),
                "completed": count(P.COMPLETED),
                # Weighted by each task's planned duration (working days), like a task by its activities.
                "average_percent": _weighted(rows, "progress_percent"),
                "planned_percent": _weighted([r for r in rows if r["planned_percent"] is not None], "planned_percent"),
                "on_track": sum(1 for r in rows if r["schedule"] == "green"),
                "watch": sum(1 for r in rows if r["schedule"] == "amber"),
                "behind": sum(1 for r in rows if r["schedule"] == "red"),
                "amber_gap": AMBER_GAP,
                "red_gap": RED_GAP,
                "pending": sum(1 for r in rows if r["pending"]),
                "late_start": sum(1 for r in rows if r["late_start"]),
                "late_finish": sum(1 for r in rows if r["late_finish"]),
            },
        })  # fmt: skip


class ValuesSerializer(serializers.Serializer):
    """One set of progress values: `status` (an Activity / Task status) or, from older clients, `progress`."""

    status = serializers.IntegerField(required=False)
    progress = serializers.ChoiceField(choices=P.choices, required=False)
    progress_percent = serializers.IntegerField(min_value=0, max_value=100)
    actual_start = serializers.DateField(required=False, allow_null=True)
    actual_finish = serializers.DateField(required=False, allow_null=True)


class ActivityValuesSerializer(ValuesSerializer):
    activity = serializers.IntegerField()


class RequestSerializer(serializers.Serializer):
    """A task with activities sends `activities` (only those that change are needed); one without, the values."""

    status = serializers.IntegerField(required=False)
    progress = serializers.ChoiceField(choices=P.choices, required=False)
    progress_percent = serializers.IntegerField(min_value=0, max_value=100, required=False)
    actual_start = serializers.DateField(required=False, allow_null=True)
    actual_finish = serializers.DateField(required=False, allow_null=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    activities = ActivityValuesSerializer(many=True, required=False)

    def validate_note(self, value):
        return " ".join(value.split())


def _clean(raw: dict, known: dict[int, LookupValue], planned_start) -> tuple[dict, dict[str, str]]:
    vals = {"status": raw.get("status"), "progress": raw.get("progress"),
            "progress_percent": raw.get("progress_percent", 0), "actual_start": raw.get("actual_start"),
            "actual_finish": raw.get("actual_finish")}  # fmt: skip
    errors = resolve_status(vals, known)
    if not errors:
        errors = check_values(vals, planned_start)
    return {f: vals.get(f) for f in VALUE_FIELDS}, errors


def _no_longer(u: ProgressUpdate) -> str:
    return f"This change is no longer waiting: it is {u.get_decision_display()}. Reload the page."


def _changes(task: Task, u: ProgressUpdate) -> dict:
    out = {}
    if task.progress_status_id != u.progress_status_id or task.progress != u.progress:
        out["Status"] = [_label(task.progress_status, task.progress), _label(u.progress_status, u.progress)]
    if task.progress_percent != u.progress_percent:
        out["% done"] = [task.progress_percent, u.progress_percent]
    for f, label in (("actual_start", "Actual start"), ("actual_finish", "Actual finish")):
        if getattr(task, f) != getattr(u, f):
            out[label] = [str(getattr(task, f) or "") or None, str(getattr(u, f) or "") or None]
    return out


class ProgressRequestView(APIView):
    @extend_schema(request=RequestSerializer, responses={201: dict})
    def post(self, request, task_id: int):
        task = get_object_or_404(visibility.tasks(request.user, Task.objects.select_related("work_group")), pk=task_id)
        if task.status != Task.Status.IN_MASTER_PLAN:
            raise ValidationError({"detail": "Progress is tracked for tasks in the Master Plan only."})
        if not can_request(request.user, task):
            raise PermissionDenied("Only the group's Focal Point or leader updates the progress of its tasks.")
        s = RequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        admin = roles.is_admin(request.user)
        known = statuses()
        acts = list(task.activities.all())
        rows: list[dict] = []
        reasons: list[str] = []  # statuses chosen that need a reason for the TMO
        if acts:
            by_id = {a.id: a for a in acts}
            new = {a.id: values_of(a) for a in acts}
            seen: set[int] = set()
            row_errors: dict[str, dict[str, str]] = {}
            for r in data.get("activities") or []:
                a = by_id.get(r["activity"])
                if a is None or a.id in seen:
                    raise ValidationError({"activities": "Each row must be a different activity of this task."})
                seen.add(a.id)
                vals, errors = _clean(r, known, a.start_date)
                if errors:
                    row_errors[str(a.id)] = errors
                    continue
                if a.progress != P.NOT_STARTED and vals["progress"] == P.NOT_STARTED and not admin:
                    row_errors[str(a.id)] = {"status": "Its work has started; only an administrator can set it "
                                                       "back to Not started."}  # fmt: skip
                    continue
                new[a.id] = vals
                if vals != values_of(a):
                    rows.append({"activity": a, **{("progress_status_id" if k == "progress_status" else k): v
                                                   for k, v in vals.items()}})  # fmt: skip
                    st = known.get(vals["progress_status"])
                    if st and st.needs_reason:
                        reasons.append(f"{a.code} {st.value}")
            if row_errors:
                first = next(iter(row_errors.values()))
                raise ValidationError({"activities": next(iter(first.values())), "activity_errors": row_errors})
            summary = rollup([(new[a.id], weight(a)) for a in acts], known)
        else:
            if "progress_percent" not in data or ("status" not in data and "progress" not in data):
                raise ValidationError({"status": "Pick a status and the % done."})
            summary, errors = _clean(data, known, task.planned_start)
            if errors:
                raise ValidationError(errors)
            if task.progress != P.NOT_STARTED and summary["progress"] == P.NOT_STARTED and not admin:
                # 1.42: a started task is locked; setting it back to Not started would unlock it.
                raise ValidationError({"status": "Work on this task has started: only an administrator can set "
                                                 "it back to Not started."})  # fmt: skip
            st = known.get(summary["progress_status"])
            if st and st.needs_reason and summary != values_of(task):
                reasons.append(st.value)
        if reasons and not data["note"]:
            raise ValidationError({"note": f"Explain {', '.join(reasons)} for the TMO: what happened and what is "
                                           "being done."})  # fmt: skip
        create = {("progress_status_id" if k == "progress_status" else k): v for k, v in summary.items()}
        with transaction.atomic():
            replaced = ProgressUpdate.objects.filter(task=task, decision=ProgressUpdate.Decision.PENDING).update(
                decision=ProgressUpdate.Decision.WITHDRAWN, decided_at=timezone.now(), decided_by=request.user,
                decision_note="Replaced by a newer request",
            )  # fmt: skip
            u = ProgressUpdate.objects.create(task=task, requested_by=request.user, note=data["note"], **create)
            ProgressUpdateActivity.objects.bulk_create([ProgressUpdateActivity(update=u, **r) for r in rows])
            if not rows and not _changes(task, u) and not u.note:
                raise ValidationError({"detail": "Nothing changes: the plan already shows this progress."})
            what = f"{len(rows)} activit{'y' if len(rows) == 1 else 'ies'}, " if acts else ""
            label = _label(u.progress_status, u.progress)
            audit.record(request.user, "update", "Task", task,
                         f"{task.code}: progress change sent to the TMO ({what}task {label}, "
                         f"{u.progress_percent}%)" + (" replacing the one waiting" if replaced else ""),
                         changes=_changes(task, u))  # fmt: skip
        # 1.51: every task, those added by the TMO included, waits for the TMO's approval.
        return Response(_update_row(u), status=status.HTTP_201_CREATED)


class DecideSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["note"] = " ".join(attrs["note"].split())
        if attrs["decision"] == "rejected" and not attrs["note"]:
            raise ValidationError({"note": "Write the reason, so the group knows what to correct."})
        return attrs


def decide(u: ProgressUpdate, user, approved: bool, note: str) -> None:
    """Approve (apply to the activities and the task) or reject a progress change. Inside a transaction."""
    task = u.task
    changes = _changes(task, u)
    u.decision = ProgressUpdate.Decision.APPROVED if approved else ProgressUpdate.Decision.REJECTED
    u.decided_by, u.decided_at, u.decision_note = user, timezone.now(), note
    u.save(update_fields=["decision", "decided_by", "decided_at", "decision_note"])
    if approved:
        for r in u.activity_rows.select_related("activity"):
            apply_values(r.activity, values_of(r))
            r.activity.save(update_fields=SAVE_FIELDS)
        if task.activities.exists():
            apply_values(u, rollup_task(task, save=False))
            u.save(update_fields=SAVE_FIELDS)
        apply_values(task, values_of(u))
        task.progress_note, task.progress_at = u.note, u.decided_at
        task.save(update_fields=[*SAVE_FIELDS, "progress_note", "progress_at", "updated_at"])
    summary = f"{task.code}: progress change {'approved' if approved else 'rejected'} by the TMO" + (
        f": {note}" if note else ""
    )
    audit.record(user, "approval", "Task", task, summary, changes=changes if approved else {})


class ProgressDecideView(APIView):
    @extend_schema(request=DecideSerializer, responses={200: dict})
    def post(self, request, update_id: int):
        if not can_decide(request.user):
            raise PermissionDenied("The TMO approves progress changes.")
        s = DecideSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            u = get_object_or_404(ProgressUpdate.objects.select_for_update().select_related("task"), pk=update_id)
            if u.decision != ProgressUpdate.Decision.PENDING:
                raise ValidationError(
                    {"decision": f"This change is no longer waiting: it is {u.get_decision_display()}."}
                )
            decide(u, request.user, s.validated_data["decision"] == "approved", s.validated_data["note"])
        return Response(_update_row(u))


class ProgressWithdrawView(APIView):
    @extend_schema(request=None, responses={200: dict})
    def post(self, request, update_id: int):
        with transaction.atomic():
            u = get_object_or_404(ProgressUpdate.objects.select_for_update().select_related("task"), pk=update_id)
            if u.requested_by_id != request.user.id and not roles.is_admin(request.user):
                raise PermissionDenied("Only the person who asked can withdraw it.")
            if u.decision != ProgressUpdate.Decision.PENDING:
                raise ValidationError(
                    {"detail": f"This change is no longer waiting: it is {u.get_decision_display()}."}
                )
            u.decision, u.decided_by, u.decided_at = ProgressUpdate.Decision.WITHDRAWN, request.user, timezone.now()
            u.save(update_fields=["decision", "decided_by", "decided_at"])
            audit.record(request.user, "update", "Task", u.task, f"{u.task.code}: progress change withdrawn")
        return Response(_update_row(u))


class ProgressHistoryView(APIView):
    @extend_schema(responses={200: dict})
    def get(self, request, task_id: int):
        task = get_object_or_404(visibility.tasks(request.user, Task.objects.all()), pk=task_id)
        rows = ProgressUpdate.objects.filter(task=task).select_related("requested_by", "decided_by", "task")
        rows = rows.select_related("progress_status").prefetch_related(
            "activity_rows__activity__progress_status", "activity_rows__progress_status"
        )
        return Response([_update_row(u) for u in rows])
