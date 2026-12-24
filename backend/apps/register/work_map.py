"""
Work Map (1.56; "Demand & Capacity" in 1.55): all the work of a group in one place, its own tasks and what
the other groups ask of it, to decide on it with the whole picture.

* GET  /api/work-map/?work_group=ID   the work items
* POST /api/work-map/dates/           the group's own dates for a request (both empty: the asking group's)

Each piece of work shows once. A request that has a task of the group behind it (picked by the other group,
or created when the leader approved it) is carried by that task: it adds no work of its own.
The group's own dates are its planning: the groups that ask do not see them.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import roles
from apps.core import audit
from apps.core.params import int_param
from apps.masterdata.models import LookupValue, WorkGroup

from .models import Decision, Task, TaskPartner
from .serializers import is_direct, person

S = Task.Status
DONE = Task.Progress.COMPLETED
# Work needed "Before start" has only an end: four weeks are assumed until the group gives its own dates.
LEAD_DAYS = 27


def can_plan(user, group_id: int) -> bool:
    """The group's Focal Point, leader or delegate (or an administrator) sets its dates for a request."""
    return roles.is_admin(user) or group_id in (roles.work_group_ids(user) | roles.decide_group_ids(user))


def _group(user, group_id: int | None) -> WorkGroup:
    if group_id is None:
        raise ValidationError({"work_group": "Pick a work group by its number."})
    group = WorkGroup.objects.filter(pk=group_id).first()
    if group is None or not (roles.sees_all(user) or group.id in roles.view_group_ids(user)):
        raise NotFound("No such work group, or it is not one of yours.")
    return group


def _before_start(when: LookupValue | None) -> bool:
    return bool(when and (when.semantic == "before_start" or when.value.strip().lower() == "before start"))


def _span(start: date | None, finish: date | None) -> tuple[date | None, date | None, bool]:
    """(start, finish, assumed): a missing start is assumed; without a finish there is no span."""
    if finish and not start:
        return finish - timedelta(days=LEAD_DAYS), finish, True
    return (start, finish, False) if start and finish and start <= finish else (None, None, False)


def request_span(row: TaskPartner) -> tuple[date | None, date | None, bool]:
    """When the group would work on a request: its own dates, else worked out from the asking task."""
    if row.plan_start and row.plan_finish:
        return row.plan_start, row.plan_finish, False
    if _before_start(row.needed_when):
        return _span(None, row.task.planned_start - timedelta(days=1) if row.task.planned_start else None)
    return _span(row.task.planned_start, row.task.planned_finish)


def _asked_by(row: TaskPartner, user) -> dict:
    return {
        "link": row.id,
        "task": row.task_id,
        "code": row.task.code,
        "title": row.task.title,
        "group": row.task.work_group.code,
        "review": row.review,
        "can_review": roles.can_review_link(user, row.work_group_id),
    }


def _stage(task: Task, for_others: bool) -> str:
    """decide: the leader's decision is waited for; preparing: a draft of our own; committed: agreed work."""
    if task.status == S.READY:
        return "decide"
    if task.status in (S.LEADER_APPROVED, S.IN_MASTER_PLAN) or for_others:
        return "committed"
    return "preparing"


def work_items(group: WorkGroup, user) -> list[dict]:
    links = list(
        TaskPartner.objects.filter(work_group=group)
        .exclude(task__work_group=group)
        .exclude(task__progress=DONE)
        .select_related("task__work_group", "task__owner_role", "needed_when", "role", "their_task", "reviewed_by")
        .order_by("task__code")
    )
    # A task created from an approved link points back to the task that asked for it: that is no request to us.
    links = [r for r in links if not (r.their_task_id and r.task.created_from_id == r.their_task_id)]
    carried: dict[int, list[TaskPartner]] = {}
    for row in links:
        if row.their_task_id and row.their_task.work_group_id == group.id:
            carried.setdefault(row.their_task_id, []).append(row)

    items = []
    for t in (
        Task.objects.filter(work_group=group)
        .exclude(progress=DONE)
        .select_related("owner_role", "created_from__work_group")
        .order_by("code")
    ):
        behind = [r for r in carried.get(t.id, []) if r.review != Decision.REJECTED]
        accepted = [r for r in behind if r.review == Decision.APPROVED]
        start, finish, assumed = _span(t.planned_start, t.planned_finish)
        asked = [_asked_by(r, user) for r in behind]
        # Linked tasks usually name each other, so a link alone does not say who asked. Work for others is a
        # task created from their request, or an accepted request behind an Enable / Support task of ours.
        for_others = bool(t.created_from_id or (accepted and not is_direct(t)))
        items.append(
            {
                "key": f"task-{t.id}",
                "kind": "task",
                "id": t.id,
                "task": t.id,
                "code": t.code,
                "title": t.title,
                "source": "request" if for_others else "own",
                "from_group": (t.created_from or accepted[0].task).work_group.code if for_others else "",
                "asked_by": asked,
                "covered_by": None,
                "priority": t.priority,
                "owner_role": t.owner_role.value if t.owner_role_id else "",
                "status": t.status,
                "stage": _stage(t, for_others),
                "start": start,
                "finish": finish,
                "dates_assumed": assumed,
                "own_dates": True,
                "progress_percent": t.progress_percent,
                "description": t.description,
                "what": "",
                "needed_when": "",
                "note": t.approval_note if t.status == S.NEEDS_COMPLETION else "",
                "proposed_date": None,
                "decided_by": "",
                "decided_at": None,
                "can_decide": roles.can_approve_task(user, t),
            }
        )
    for r in links:
        ours = r.their_task if r.their_task_id and r.their_task.work_group_id == group.id else None
        if ours and r.review == Decision.APPROVED:
            continue  # shown as our task, with who asked for it
        start, finish, assumed = request_span(r)
        items.append(
            {
                "key": f"link-{r.id}",
                "kind": "partner",
                "id": r.id,
                "task": r.task_id,
                "code": r.task.code,
                "title": r.task.title,
                "source": "request",
                "from_group": r.task.work_group.code,
                "asked_by": [],
                "covered_by": {"id": ours.id, "code": ours.code} if ours else None,
                "priority": r.task.priority,
                "owner_role": r.role.value if r.role_id else "",
                "status": r.task.status,
                "stage": "committed"
                if r.review == Decision.APPROVED
                else "declined"
                if r.review == Decision.REJECTED
                else "decide",
                "start": start,
                "finish": finish,
                "dates_assumed": assumed,
                "own_dates": bool(r.plan_start and r.plan_finish),
                "progress_percent": r.task.progress_percent,
                "description": r.task.description,
                "what": r.need,
                "needed_when": r.needed_when.value if r.needed_when_id else "",
                "note": r.review_note,
                "proposed_date": r.review_date,
                "decided_by": person(r.reviewed_by),
                "decided_at": r.reviewed_at,
                "can_decide": r.review not in (Decision.APPROVED, Decision.REJECTED)
                and roles.can_review_link(user, group.id),
            }
        )
    return items


class RequestDatesSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    start = serializers.DateField(allow_null=True)
    finish = serializers.DateField(allow_null=True)

    def validate(self, attrs):
        start, finish = attrs["start"], attrs["finish"]
        if bool(start) != bool(finish):
            raise serializers.ValidationError({"finish": "Give both dates, or leave both empty."})
        if start and finish < start:
            raise serializers.ValidationError({"finish": "The finish date is before the start date."})
        return attrs


class WorkMapView(APIView):
    @extend_schema(parameters=[OpenApiParameter("work_group", int, required=True)], responses={200: dict})
    def get(self, request):
        group = _group(request.user, int_param(request, "work_group"))
        return Response(
            {
                "group": {"id": group.id, "code": group.code, "name": group.name},
                "can_plan": can_plan(request.user, group.id),
                "items": work_items(group, request.user),
            }
        )


class RequestDatesView(APIView):
    @extend_schema(request=RequestDatesSerializer, responses={200: dict})
    def post(self, request):
        s = RequestDatesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        start, finish = s.validated_data["start"], s.validated_data["finish"]
        row = (
            TaskPartner.objects.filter(pk=s.validated_data["id"])
            .select_related("work_group", "task", "needed_when")
            .first()
        )
        if row is None or not can_plan(request.user, row.work_group_id):
            raise NotFound("This request is not in a register you plan.")
        before = {"Our start": audit.display(row.plan_start), "Our finish": audit.display(row.plan_finish)}
        with transaction.atomic():
            TaskPartner.objects.filter(pk=row.pk).update(plan_start=start, plan_finish=finish)
            changes = audit.diff(before, {"Our start": audit.display(start), "Our finish": audit.display(finish)})
            if changes:
                audit.record(
                    request.user,
                    "update",
                    "Work Map",
                    summary=f"{row.work_group.code} dates for the request of {row.task.code}",
                    label=row.task.code,
                    work_group=row.work_group.code,
                    changes=changes,
                )
        return Response({"id": row.pk, "code": row.task.code, "start": start, "finish": finish})
