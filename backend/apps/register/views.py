from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Prefetch
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts import roles
from apps.core import audit
from apps.core.params import bad_int_param, int_param
from apps.masterdata.models import Direction, GroupMember, LookupValue, WorkGroup

from . import visibility
from .auditing import activity_snapshot, task_snapshot
from .extra_fields import add_to_rows as add_extra_fields
from .filters import PartnerFilter, TaskFilter
from .models import Activity, Decision, Task, TaskPartner
from .notifications import mark_seen, notifications_for
from .partner_tasks import unlink_rejected
from .serializers import (
    ActivitySerializer,
    DecisionSerializer,
    ExtraFieldsSerializer,
    PartnerLinkSerializer,
    SharedTaskSerializer,
    TaskDirectorySerializer,
    TaskListSerializer,
    TaskSerializer,
    TransitionSerializer,
    partner_data,
    person,
)
from .services.checks import (
    Issue,
    activity_issues,
    check_task,
    is_ok,
    is_submitted,
    links_waiting,
    partner_issues,
    summary,
)
from .services.workdays import working_days
from .workflow import task_workflow


def _locked_status(task) -> str:
    """The task's status as saved now, with its row locked until the end of the transaction."""
    return Task.objects.select_for_update().filter(pk=task.pk).values_list("status", flat=True).get()


def _no_longer_waiting(task) -> str:
    return (
        f"This task is not waiting for a decision: it is {task.get_status_display()}. The leader decides on tasks "
        "that are Ready to include; reload the page to see where it stands."
    )


def _asked_of(wg):
    """Partner rows naming the group `wg` (or, for every group, any other group) as partner."""
    rows = TaskPartner.objects.all()
    return rows.filter(work_group_id=wg).exclude(task__work_group_id=wg) if wg else rows


def task_queryset():
    return Task.objects.select_related(
        "work_group",
        "direction",
        "workstream",
        "sub_objective",
        "owner_role",
        "updated_by",
        "approval_by",
        "tmo_by",
        "progress_status",
        "created_from__work_group",
    ).prefetch_related(
        Prefetch("partners", queryset=TaskPartner.objects.select_related("work_group", "their_task", "reviewed_by")),
        Prefetch(
            "activities",
            queryset=Activity.objects.select_related("task__work_group", "owner__work_group").prefetch_related(
                "predecessors__task", Prefetch("co_owners", queryset=GroupMember.objects.select_related("work_group"))
            ),
        ),
    )


def link_row(kind, row, task, group, what, user) -> dict:
    """A partner row as the partner group's leader sees it."""
    return {
        "kind": kind,
        "id": row.id,
        "task": task.id,
        "task_code": task.code,
        "task_title": task.title,
        "from_group": task.work_group.code,
        "group": group.code,
        "role": row.role.value if kind == "partner" and row.role_id else "",
        # The other group's task type: a Direct task naming us as partner, or an Enable / Support task.
        "owner_role": task.owner_role.value if task.owner_role_id else "",
        "what": what,
        "needed_when": row.needed_when.value if row.needed_when_id else "",
        "their_task_ref": row.their_task_ref,
        "rejected_task_ref": row.rejected_task_ref,
        "planned_start": task.planned_start,
        "planned_finish": task.planned_finish,
        "review": row.review,
        "review_note": row.review_note,
        "review_date": row.review_date,
        "reviewed_by_name": person(row.reviewed_by),
        "reviewed_at": row.reviewed_at,
        "can_review": roles.can_review_link(user, group.id),
    }


# 1.53: a leader's approval or rejection of a link is final.
FINAL_DECISIONS = (Decision.APPROVED, Decision.REJECTED)


class ReviewMixin:
    """POST …/<id>/review/: the leader of the group a link points to answers it."""

    review_group_field = "work_group_id"
    entity = "Link"

    @extend_schema(request=DecisionSerializer, responses={200: dict})
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        row = self.get_object()
        if not roles.can_review_link(request.user, getattr(row, self.review_group_field)):
            raise PermissionDenied("Only the leader of the group this link points to can review it.")
        s = DecisionSerializer(data=request.data, context={"link": True})
        s.is_valid(raise_exception=True)
        # The decision and what it sets off (1.50: the partner group's task) are saved together, or not at all.
        with transaction.atomic():
            # 1.53: approve and reject are final. The row is locked so two quick clicks cannot both decide.
            row = type(row).objects.select_for_update(of=("self",)).get(pk=row.pk)
            if row.review in FINAL_DECISIONS:
                who = person(row.reviewed_by) or "the leader"
                when = f" on {timezone.localdate(row.reviewed_at).isoformat()}" if row.reviewed_at else ""
                raise ValidationError(
                    {
                        "decision": f"This link was already {row.get_review_display().lower()} by {who}{when}. "
                        "A decision on a link is final and cannot be changed."
                    }
                )
            return self._review(request, row, s)

    def _review(self, request, row, s):
        before = {
            "Decision": row.get_review_display(),
            "Note": row.review_note or None,
            "Proposed date": audit.display(row.review_date),
        }
        row.review = s.validated_data["decision"]
        row.review_note = s.validated_data["note"]
        row.review_date = s.validated_data["proposed_date"]  # with a rejection only
        row.reviewed_by = request.user
        row.reviewed_at = timezone.now()
        row.save(update_fields=["review", "review_note", "review_date", "reviewed_by", "reviewed_at"])
        after = {
            "Decision": row.get_review_display(),
            "Note": row.review_note or None,
            "Proposed date": audit.display(row.review_date),
        }
        audit.record(
            request.user,
            "review",
            self.entity,
            row.task,
            f"{row}: {row.get_review_display()}",
            changes=audit.diff(before, after),
        )
        created = self.after_review(row, request.user)
        unlinked = unlink_rejected(row.task, request.user) if row.review == Decision.REJECTED else []
        if unlinked:
            row.refresh_from_db()
        data = dict(self.get_serializer(row).data)
        if created is not None:
            data["created_task"] = {"id": created.id, "code": created.code, "work_group_code": created.work_group.code}
        if unlinked and row.rejected_task_ref in unlinked:
            data["unlinked_task"] = row.rejected_task_ref
        return Response(data)

    def after_review(self, row, user):
        """What an approval sets off (the partner rows: their task, created when missing, 1.50)."""


def plan_rows(qs, user) -> list:
    """Rows for the Master Plan and the timelines: dates, stage, links and activities of each task."""
    rows = []
    for t in qs:
        issues = check_task(t)
        rows.append(
            {
                "id": t.id,
                "code": t.code,
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "work_group": t.work_group_id,
                "work_group_code": t.work_group.code,
                "direction": t.direction_id,
                "direction_code": t.direction.code if t.direction else None,
                "direction_title": t.direction.title if t.direction else "",
                "workstream": t.workstream_id,
                "workstream_value": t.workstream.value if t.workstream_id else "",
                "owner_role": t.owner_role.value if t.owner_role_id else "",
                "partner_codes": [p.work_group.code for p in t.partners.all()],
                "planned_start": t.planned_start,
                "planned_finish": t.planned_finish,
                "duration_days": working_days(t.planned_start, t.planned_finish),
                "check_summary": summary(issues),
                "approval": t.approval,
                "approval_by_name": person(t.approval_by),
                "approval_at": t.approval_at,
                # 1.51: partner groups whose leader has not approved the link yet block the inclusion.
                "can_include": "in_master_plan" in roles.allowed_transitions(user, t) and not links_waiting(t),
                "links_waiting": links_waiting(t),
                "can_return": t.status in ("leader_approved", "in_master_plan")
                and "needs_completion" in roles.allowed_transitions(user, t),
                "can_release": t.status == "in_master_plan"
                and "needs_completion" in roles.allowed_transitions(user, t),
                "activities": [
                    {
                        "id": a.id,
                        "code": a.code,
                        "name": a.name,
                        "owner": a.owner_id,
                        "owner_mode": a.owner_mode,
                        "owner_name": a.owner_label(),
                        "start_date": a.start_date,
                        "finish_date": a.finish_date,
                        "duration_days": working_days(a.start_date, a.finish_date),
                        "predecessors": [p.code for p in a.predecessors.all()],
                    }
                    for a in t.activities.all()
                ],
                "waits_for": [p.their_task_ref or f"{p.work_group.code} (task no. missing)" for p in t.partners.all()],
            }
        )
    # 1.50.2: the TMO's additional fields, to search the plan on them.
    return add_extra_fields(rows, user)


def _locked_message(task) -> str:
    """Why a task cannot be changed, in plain words (1.42)."""
    reason = roles.lock_reason(task)
    if reason == "started":
        label = task.progress_status.value if task.progress_status_id else task.get_progress_display()
        return f"{task.code} is locked: its work has started ({label}). Only an administrator can change it."
    if reason == "in_master_plan":
        return (f"{task.code} is locked: it is in the Master Plan. Only the TMO can unlock it and send it "
                "back to the group.")  # fmt: skip
    return "You cannot change this task."


class TaskViewSet(viewsets.ModelViewSet):
    """
    Tasks. Administrators, the TMO and viewers read every register; a team reads its own register in full
    and sees other groups' tasks only where they are linked to its own (short form, see retrieve).
    """

    filterset_class = TaskFilter
    search_fields = ["code", "title", "description"]
    ordering_fields = ["code", "planned_start", "planned_finish", "updated_at", "title"]

    def get_queryset(self):
        return visibility.tasks(self.request.user, task_queryset())

    def retrieve(self, request, *args, **kwargs):
        try:
            return super().retrieve(request, *args, **kwargs)
        except Http404:
            # Not in the user's own register: show the shared part if the task is linked to their group.
            task = get_object_or_404(task_queryset(), pk=kwargs.get("pk"))
            if not visibility.is_shared_with(request.user, task):
                raise
            return Response(SharedTaskSerializer(task, context=self.get_serializer_context()).data)

    @extend_schema(
        parameters=[OpenApiParameter("work_group", int)], responses={200: TaskDirectorySerializer(many=True)}
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def directory(self, request):
        """Code and title of every task (optionally of one work group), to choose 'their task' for a link."""
        qs = Task.objects.select_related("work_group").order_by("code")
        if bad_int_param(request, "work_group"):
            qs = qs.none()
        elif (wg := int_param(request, "work_group")) is not None:
            qs = qs.filter(work_group_id=wg)
        return Response(TaskDirectorySerializer(qs, many=True).data)

    def get_serializer_class(self):
        return TaskListSerializer if self.action == "list" else TaskSerializer

    @extend_schema(parameters=[OpenApiParameter("check", str, enum=["ok", "not_ok"])])
    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        wanted = request.query_params.get("check")
        if wanted in ("ok", "not_ok"):
            keep = wanted == "ok"
            qs = [t for t in qs if is_ok(check_task(t)) == keep]
        page = self.paginate_queryset(qs)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    def create(self, request, *args, **kwargs):
        # Refuse users who cannot add tasks anywhere before looking at their data.
        if not (roles.is_admin(request.user) or roles.is_tmo(request.user) or roles.work_group_ids(request.user)):
            raise PermissionDenied("Only a work group's team, the TMO or an administrator can add tasks.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        wg = serializer.validated_data["work_group"]
        direct = getattr(serializer, "direct_to_plan", False)
        if not (roles.can_create_task(self.request.user, wg.id) or direct):
            if roles.is_tmo(self.request.user):
                raise PermissionDenied("The TMO adds tasks from the Master Plan page, straight into the Master Plan.")
            raise PermissionDenied("You can add tasks only to your own work group's register.")
        task = serializer.save(created_by=self.request.user, updated_by=self.request.user)
        audit.record(
            self.request.user,
            "create",
            "Task",
            task,
            f"{task.code} added directly to the Master Plan by the TMO"
            if direct
            else f"{task.code} added as {task.get_status_display()}",
            changes=audit.created(task_snapshot(task)),
        )
        extras = {f.name: f.value or "(empty)" for f in task.extra_fields.all()}
        if extras:
            audit.record(
                self.request.user,
                "update",
                "Additional fields",
                task,
                f"{task.code} additional fields: " + ", ".join(list(extras)[:4]) + ("…" if len(extras) > 4 else ""),
                changes=audit.created(extras),
            )

    def perform_update(self, serializer):
        if not roles.can_edit_task(self.request.user, serializer.instance):
            raise PermissionDenied(_locked_message(serializer.instance))
        before = task_snapshot(serializer.instance)
        task = serializer.save(updated_by=self.request.user)
        changes = audit.diff(before, task_snapshot(task))
        fields = ", ".join(list(changes)[:4]) + ("…" if len(changes) > 4 else "")
        audit.record(
            self.request.user,
            "update",
            "Task",
            task,
            f"{task.code} edited" + (f": {fields}" if fields else ""),
            changes=changes,
        )

    def perform_destroy(self, instance):
        if not roles.can_delete_task(self.request.user, instance):
            raise PermissionDenied(
                "The group's Focal Point or leader deletes a task while it is Draft or Needs completion."
            )
        code, group = instance.code, instance.work_group.code
        before = task_snapshot(instance)
        # The task's activities and partner rows are deleted with it (on_delete=CASCADE).
        before["Activities deleted"] = instance.activities.count() or None
        reason = " ".join(str(self.request.data.get("reason") or "").split())[:500]
        if reason:
            before["Reason"] = reason
        instance.delete()
        audit.record(
            self.request.user,
            "delete",
            "Task",
            None,
            f"{code} deleted",
            label=code,
            changes=audit.deleted(before),
            work_group=group,
        )

    @extend_schema(request=TransitionSerializer, responses={200: TaskSerializer})
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        """
        Move a task through the lifecycle. The group: Draft / Needs completion → Ready to include (and back
        to Draft to withdraw it). The TMO: Leader Approved → In Master Plan, or back to Needs completion with
        a reason; In Master Plan → Needs completion with a reason. The leader decides through `approval`.
        """
        task = self.get_object()
        s = TransitionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        target, note = s.validated_data["status"], s.validated_data["note"]
        if target not in roles.allowed_transitions(request.user, task):
            if roles.lock_reason(task) and not roles.is_admin(request.user):
                raise PermissionDenied(_locked_message(task))
            raise PermissionDenied("You cannot move this task to that status.")
        with transaction.atomic():
            # Someone else moved the task since this page was loaded (the TMO and the leader at the same
            # time, or two tabs): refuse rather than act on the old status.
            if _locked_status(task) != task.status:
                task.refresh_from_db(fields=["status"])
                raise ValidationError(
                    {"status": f"Someone else changed this task in the meantime: it is now "
                     f"{task.get_status_display()}. Reload the page and try again."}
                )  # fmt: skip
            return self._move(request, task, target, note)

    def _move(self, request, task, target, note):
        S = Task.Status
        fields = ["status", "updated_by", "updated_at"]
        changes = {}
        if target == S.IN_MASTER_PLAN:
            if task.approval != Decision.APPROVED and not roles.is_admin(request.user):
                raise ValidationError({"status": "The work group leader approves the task before the Master Plan."})
            task.status = S.READY  # check it as a Ready task
            if not is_ok(check_task(task)):
                raise ValidationError(
                    {"status": "The task's check is not OK. Fix it before including it in the Master Plan."}
                )
            # 1.51: every partner group's leader approves the link first (an existing task of theirs or not).
            if waiting := links_waiting(task):
                raise ValidationError(
                    {
                        "status": "Waiting for the leader of "
                        + ", ".join(waiting)
                        + " to approve the link with this task. Every partner group's leader approves its link "
                        "before the task goes into the Master Plan."
                    }
                )
        # Sent back to the group by the TMO: the reason is required and shown on the task.
        tmo_return = target == S.NEEDS_COMPLETION and task.status in (S.LEADER_APPROVED, S.IN_MASTER_PLAN)
        if tmo_return:
            if not note:
                raise ValidationError({"note": "Write the reason, so the group knows what to complete."})
            task.tmo_note, task.tmo_by, task.tmo_at = note, request.user, timezone.now()
            fields += ["tmo_note", "tmo_by", "tmo_at"]
            changes["TMO note"] = [None, note]
        if target == S.IN_MASTER_PLAN:
            task.tmo_note, task.tmo_by, task.tmo_at = "", request.user, timezone.now()
            fields += ["tmo_note", "tmo_by", "tmo_at"]
        # Submitted again, or sent back: the leader decides again on the new version.
        if target == S.READY or tmo_return:
            if task.approval != Decision.PENDING:
                changes["Leader's decision"] = [task.get_approval_display(), "Waiting"]
            task.approval, task.approval_note, task.approval_by, task.approval_at = Decision.PENDING, "", None, None
            fields += ["approval", "approval_note", "approval_by", "approval_at"]
        before = Task.objects.get(pk=task.pk).get_status_display()
        task.status = target
        task.updated_by = request.user
        task.save(update_fields=fields)
        audit.record(
            request.user,
            "transition",
            "Task",
            task,
            f"{task.code}: {before} → {task.get_status_display()}" + (f" ({note})" if note else ""),
            changes={"Readiness status": [before, task.get_status_display()], **changes},
        )
        unlink_rejected(task, request.user)  # back with its group: links rejected meanwhile let go
        return Response(TaskSerializer(task, context=self.get_serializer_context()).data)

    # ---- Additional fields (1.50): the TMO's own name and text pairs on a task ----------------------------
    @staticmethod
    def _extra_payload(task) -> dict:
        from .models import TaskExtraField

        names = sorted(set(TaskExtraField.objects.values_list("name", flat=True)), key=str.lower)
        rows = [{"name": f.name, "value": f.value} for f in task.extra_fields.all()]
        return {"fields": rows, "names": names}

    @extend_schema(responses={200: dict})
    @action(detail=False, methods=["get"], url_path="extra-field-names")
    def extra_field_names(self, request):
        """Every additional field name used on any task, to pick from (1.50.3: the TMO's new-task form)."""
        from .models import TaskExtraField

        if not roles.keeps_extra_fields(request.user):
            raise PermissionDenied("Additional fields are private to the TMO and administrators.")
        names = sorted(set(TaskExtraField.objects.values_list("name", flat=True)), key=str.lower)
        return Response({"names": names})

    @extend_schema(request=ExtraFieldsSerializer, responses={200: dict})
    @action(detail=True, methods=["get", "put"], url_path="extra-fields")
    def extra_fields(self, request, pk=None):
        """
        GET: the task's additional fields, with every field name used on any task (to pick from).
        PUT {fields: [{name, value}]}: replace them. Only the TMO and administrators, whatever the task's status.
        """
        from .models import TaskExtraField

        if not roles.keeps_extra_fields(request.user):
            raise PermissionDenied("Additional fields are private to the TMO and administrators.")
        task = self.get_object()
        if request.method == "GET":
            return Response(self._extra_payload(task))
        s = ExtraFieldsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        rows = s.validated_data["fields"]
        before = {f.name: f.value or "(empty)" for f in task.extra_fields.all()}
        after = {r["name"]: r["value"] or "(empty)" for r in rows}
        with transaction.atomic():
            task.extra_fields.all().delete()
            TaskExtraField.objects.bulk_create(
                [TaskExtraField(task=task, order=i, name=r["name"], value=r["value"]) for i, r in enumerate(rows, 1)]
            )
        changes = audit.diff(before, after)
        if changes:
            audit.record(
                request.user,
                "update",
                "Additional fields",
                task,
                f"{task.code} additional fields: " + ", ".join(list(changes)[:4]) + ("…" if len(changes) > 4 else ""),
                changes=changes,
            )
        return Response(self._extra_payload(task))

    @extend_schema(request=TaskSerializer, responses={200: dict})
    @action(detail=False, methods=["post"], url_path="check-draft")
    def check_draft(self, request):
        """Run the automatic check on unsaved form data (the live check in the task form)."""
        instance = None
        task_id = request.data.get("id")
        if task_id:
            if not str(task_id).isdigit():
                raise ValidationError({"id": "Not a task number."})
            instance = get_object_or_404(self.get_queryset(), pk=int(task_id))
        # Blank inputs are what the check reports on, so they are left out of validation.
        data = {k: v for k, v in request.data.items() if v not in ("", None) or k == "partners"}
        context = {**self.get_serializer_context(), "live_check": True}
        s = TaskSerializer(instance=instance, data=data, partial=True, context=context)
        if not s.is_valid():
            issues = [
                {
                    "field": field,
                    "label": field.replace("_", " ").capitalize(),
                    "message": str(msgs[0]),
                    "level": "error",
                }
                for field, msgs in s.errors.items()
                if isinstance(msgs, list) and msgs
            ]
            return Response({"checks": issues, "check_summary": None, "errors": s.errors})
        task, partners = s.build_unsaved()
        if not task.work_group_id:
            return Response({"checks": [], "check_summary": None})
        issues = check_task(task, partners)
        labels = {"planned_start": "Planned start", "planned_finish": "Planned finish"}
        for field, message in getattr(s, "live_problems", {}).items():
            issues.append(Issue(field, labels.get(field, field), str(message), "error"))
        return Response({"checks": [i.as_dict() for i in issues], "check_summary": summary(issues)})

    @extend_schema(parameters=[OpenApiParameter("work_group", int)], responses={200: dict})
    @action(detail=False, methods=["get"])
    def summary(self, request):
        """
        Figures for the Overview and Check pages: the counts of sheet 5 (Check) of the template.
        A team's figures cover its own register only.
        """
        qs = self.get_queryset()
        if bad_int_param(request, "work_group"):
            qs = qs.none()
        elif (wg := int_param(request, "work_group")) is not None:
            qs = qs.filter(work_group_id=wg)
        tasks = list(qs)
        issues = {t.id: check_task(t) for t in tasks}
        by_status = defaultdict(int)
        for t in tasks:
            by_status[t.status] += 1
        ready = [t for t in tasks if t.status in ("ready", "leader_approved", "in_master_plan")]
        dirs = (
            Direction.objects.all()
            if roles.sees_all(request.user)
            else Direction.objects.filter(work_group__in=roles.view_group_ids(request.user))
        )
        if wg:
            dirs = dirs.filter(work_group_id=wg)
        problems = defaultdict(lambda: {"errors": 0, "warnings": 0})
        for lst in issues.values():
            for i in lst:
                problems[i.label]["errors" if i.level == "error" else "warnings"] += 1

        partner_rows = [p for t in tasks for p in t.partners.all()]
        partner_bad = sum(
            1
            for t in tasks
            for p in t.partners.all()
            if partner_issues(partner_data(p), t.work_group_id, is_submitted(t.status))
        )
        acts = [a for t in tasks for a in t.activities.all()]
        acts_bad = sum(
            1 for t in tasks for a in t.activities.all() if activity_issues(a, t.planned_start, t.planned_finish)
        )
        subs = LookupValue.objects.filter(list_key="sub_objective")
        today = timezone.localdate()
        horizon = today + timedelta(days=60)
        soon = []
        for t in tasks:
            for when, what in ((t.planned_start, "Task starts"), (t.planned_finish, "Task finishes")):
                if when and today <= when <= horizon:
                    soon.append(
                        {
                            "task_id": t.id,
                            "code": t.code,
                            "title": t.title,
                            "status": t.status,
                            "what": what,
                            "date": when,
                        }
                    )
            for a in t.activities.all():
                if today <= a.finish_date <= horizon:
                    soon.append(
                        {
                            "task_id": t.id,
                            "code": t.code,
                            "title": t.title,
                            "status": t.status,
                            "what": f"{a.code[-3:]} · {a.name}",
                            "date": a.finish_date,
                        }
                    )
        soon.sort(key=lambda x: x["date"])
        return Response(
            {
                "total": len(tasks),
                "by_status": by_status,
                "with_sub_objective": sum(1 for t in tasks if t.sub_objective_id),
                "ready_ok": sum(1 for t in ready if is_ok(issues[t.id])),
                "ready_not_ok": sum(1 for t in ready if not is_ok(issues[t.id])),
                "needs_completion": by_status.get("needs_completion", 0),
                "readiness_not_set": by_status.get("draft", 0),
                "not_ok": sum(1 for t in tasks if not is_ok(issues[t.id])),
                "without_dates": sum(1 for t in tasks if not (t.planned_start and t.planned_finish)),
                "by_owner_role": [
                    {"id": r.id, "value": r.value, "count": sum(1 for t in tasks if t.owner_role_id == r.id)}
                    for r in LookupValue.objects.filter(list_key="owner_role")
                ],
                "shared_with_partners": sum(1 for t in tasks if t.partners.all()),
                "partner_rows": len(partner_rows),
                "partner_rows_not_complete": partner_bad,
                "with_activities": sum(1 for t in tasks if t.activities.all()),
                "activities": len(acts),
                "activities_not_ok": acts_bad,
                "by_direction": [
                    {
                        "id": d.id,
                        "code": d.code,
                        "title": d.title,
                        "count": sum(1 for t in tasks if t.direction_id == d.id),
                    }
                    for d in dirs
                ],
                "by_workstream": [
                    {
                        "id": w.id,
                        "value": w.value,
                        "definition": w.definition,
                        "count": sum(1 for t in tasks if t.workstream_id == w.id),
                    }
                    for w in LookupValue.objects.filter(list_key="workstream")
                ],
                "sub_objectives": [
                    {"id": x.id, "value": x.value, "count": sum(1 for t in tasks if t.sub_objective_id == x.id)}
                    for x in subs
                ],
                "problems_by_field": sorted(
                    ({"label": k, **v} for k, v in problems.items()), key=lambda x: -(x["errors"] + x["warnings"])
                ),
                "coming_up": soon[:100],  # the Overview pages them
                "links_by_group": self._links_by_group(tasks, wg),
                "drill": self._drill(tasks, issues, ready, wg),
            }
        )

    @staticmethod
    def _links_by_group(tasks, wg):
        """
        For the Links page: per other work group, how many partner rows say what our tasks need from it
        (it enables or supports us), and how many partner rows of its tasks name our group (we enable or
        support it). Drill sets "need_from:<code>" and "deliver_to:<code>" hold the tasks behind each count.
        """
        need: dict[str, int] = defaultdict(int)
        for t in tasks:
            for p in t.partners.all():
                need[p.work_group.code] += 1
        deliver: dict[str, int] = defaultdict(int)
        for code in _asked_of(wg).values_list("task__work_group__code", flat=True):
            deliver[code] += 1
        groups = WorkGroup.objects.filter(is_active=True)
        if wg:
            groups = groups.exclude(pk=wg)
        return [
            {"id": g.id, "code": g.code, "name": g.name, "need": need[g.code], "deliver": deliver[g.code]}
            for g in groups
        ]

    @staticmethod
    def _drill(tasks, issues, ready, wg=None) -> dict:
        """
        The tasks behind every count, so a number on the Overview or Check page opens its list.
        "rows" holds each task once; "sets" maps a count to the ids of its tasks.
        """

        def first_problem(t) -> str:
            errors = [i for i in issues[t.id] if i.level == "error"] or issues[t.id]
            return f"{errors[0].label}: {errors[0].message}" if errors else ""

        def bad_partner(t) -> bool:
            return any(
                partner_issues(partner_data(p), t.work_group_id, is_submitted(t.status)) for p in t.partners.all()
            )

        def ids(items) -> list[int]:
            return [t.id for t in items]

        sets: dict[str, list[int]] = {
            "total": ids(tasks),
            "ready_ok": ids(t for t in ready if is_ok(issues[t.id])),
            "ready_not_ok": ids(t for t in ready if not is_ok(issues[t.id])),
            "needs_completion": ids(t for t in tasks if t.status == "needs_completion"),
            "readiness_not_set": ids(t for t in tasks if t.status == "draft"),
            "not_ok": ids(t for t in tasks if not is_ok(issues[t.id])),
            "without_dates": ids(t for t in tasks if not (t.planned_start and t.planned_finish)),
            "with_sub_objective": ids(t for t in tasks if t.sub_objective_id),
            "shared_with_partners": ids(t for t in tasks if t.partners.all()),
            "partner_rows_not_complete": ids(t for t in tasks if bad_partner(t)),
            "with_activities": ids(t for t in tasks if t.activities.all()),
            "activities_not_ok": ids(
                t
                for t in tasks
                if any(activity_issues(a, t.planned_start, t.planned_finish) for a in t.activities.all())
            ),
        }
        for t in tasks:
            sets.setdefault(f"status:{t.status}", []).append(t.id)
            for key, value in (
                ("owner_role", t.owner_role_id),
                ("direction", t.direction_id),
                ("workstream", t.workstream_id),
                ("sub_objective", t.sub_objective_id),
            ):
                if value:
                    sets.setdefault(f"{key}:{value}", []).append(t.id)
            for label in {i.label for i in issues[t.id]}:
                sets.setdefault(f"field:{label}", []).append(t.id)
            for code in dict.fromkeys(p.work_group.code for p in t.partners.all()):
                sets.setdefault(f"need_from:{code}", []).append(t.id)
        # We enable or support another group: our tasks its partner rows name as "their task".
        mine = {t.id for t in tasks}
        asked = _asked_of(wg).exclude(their_task=None).values_list("task__work_group__code", "their_task_id")
        for code, their in asked:
            if their in mine and their not in sets.get(f"deliver_to:{code}", []):
                sets.setdefault(f"deliver_to:{code}", []).append(their)
        rows = [
            {
                "id": t.id,
                "code": t.code,
                "title": t.title,
                "work_group_code": t.work_group.code,
                "status": t.status,
                "owner_role": t.owner_role.value if t.owner_role_id else "",
                "priority": t.priority,
                "workstream_id": t.workstream_id,
                "workstream": t.workstream.value if t.workstream_id else "",
                "planned_start": t.planned_start,
                "planned_finish": t.planned_finish,
                "duration_days": working_days(t.planned_start, t.planned_finish),
                "check_summary": summary(issues[t.id]),
                "problem": first_problem(t),
                "partner_codes": [p.work_group.code for p in t.partners.all()],
                "activity_count": len(t.activities.all()),
            }
            for t in tasks
        ]
        return {"rows": rows, "sets": sets}

    @extend_schema(
        parameters=[OpenApiParameter("work_group", int), OpenApiParameter("all", bool)], responses={200: dict}
    )
    @extend_schema(responses={200: dict})
    @action(detail=False, methods=["get"])
    def timeline(self, request):
        """
        The register as a Gantt timeline: the tasks of the register list (same filters), with their dates,
        stage and activities. Teams get their own groups' tasks; the TMO, administrators and viewers all.
        """
        qs = self.filter_queryset(task_queryset())
        if not roles.sees_all(request.user):
            qs = qs.filter(work_group_id__in=roles.view_group_ids(request.user))
        return Response(plan_rows(qs, request.user))

    @action(detail=True, methods=["get"])
    def workflow(self, request, pk=None):
        """The task's way through the readiness flow: each step, who took it and when (the status timeline)."""
        return Response(task_workflow(self.get_object()))

    @extend_schema(request=DecisionSerializer, responses={200: TaskSerializer})
    @action(detail=True, methods=["post"])
    def approval(self, request, pk=None):
        """
        The work group leader decides on a task that is Ready to include: approve (→ Leader Approved, for the
        TMO), or reject / ask to clarify (→ Needs completion, back to the Focal Point, with the reason).
        """
        task = self.get_object()
        if task.status != Task.Status.READY:
            raise ValidationError({"decision": _no_longer_waiting(task)})
        if not roles.can_approve_task(request.user, task):
            raise PermissionDenied("Only the work group's leader decides on its tasks.")
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            # Two decisions on the same task at the same moment (the leader and a delegate, or a double
            # click): the row is locked, and the second one finds the task no longer waiting.
            if _locked_status(task) != Task.Status.READY:
                task.refresh_from_db(fields=["status"])
                raise ValidationError({"decision": _no_longer_waiting(task)})
            return self._decide(request, task, s.validated_data)

    def _decide(self, request, task, data):
        before = {
            "Decision": task.get_approval_display(),
            "Note": task.approval_note or None,
            "Readiness status": task.get_status_display(),
        }
        task.approval = data["decision"]
        task.approval_note = data["note"]
        task.approval_by = request.user
        task.approval_at = timezone.now()
        approved = task.approval == Decision.APPROVED
        task.status = Task.Status.LEADER_APPROVED if approved else Task.Status.NEEDS_COMPLETION
        task.updated_by = request.user
        task.save(
            update_fields=[
                "approval",
                "approval_note",
                "approval_by",
                "approval_at",
                "status",
                "updated_by",
                "updated_at",
            ]
        )
        after = {
            "Decision": task.get_approval_display(),
            "Note": task.approval_note or None,
            "Readiness status": task.get_status_display(),
        }
        audit.record(
            request.user,
            "approval",
            "Task",
            task,
            f"{task.code}: {task.get_approval_display()} → {task.get_status_display()}",
            changes=audit.diff(before, after),
        )
        unlink_rejected(task, request.user)
        return Response(TaskSerializer(task, context=self.get_serializer_context()).data)

    @extend_schema(parameters=[OpenApiParameter("work_group", int)], responses={200: dict})
    @action(detail=False, methods=["get"])
    def governance(self, request):
        """
        The leader's desk: the group's Direct tasks to approve, and every link other groups recorded with
        the group (what they need from it, what they deliver to it) to review. Leaders see the groups they
        lead; the TMO, administrators and viewers see all groups (only administrators may decide for them).
        """
        user = request.user
        if not roles.can_view_governance(user):
            raise PermissionDenied("The governance desk is for work group leaders, the TMO and administrators.")
        groups = WorkGroup.objects.filter(is_active=True)
        if not roles.sees_all(user):
            groups = groups.filter(id__in=roles.decide_group_ids(user))
        if bad_int_param(request, "work_group"):
            groups = groups.none()
        elif (wg := int_param(request, "work_group")) is not None:
            groups = groups.filter(id=wg)
        ids = set(groups.values_list("id", flat=True))
        # The leader decides on the group's tasks that are Ready to include, whatever their role.
        tasks = task_queryset().filter(work_group_id__in=ids, status=Task.Status.READY)
        direct = [
            {
                "id": t.id,
                "code": t.code,
                "title": t.title,
                "work_group_code": t.work_group.code,
                "direction_code": t.direction.code if t.direction else "",
                "owner_role": t.owner_role.value if t.owner_role_id else "",
                "check_summary": summary(check_task(t)),
                "status": t.status,
                "planned_start": t.planned_start,
                "planned_finish": t.planned_finish,
                "approval": t.approval,
                "approval_note": t.approval_note,
                "approval_by_name": person(t.approval_by),
                "approval_at": t.approval_at,
                "can_decide": roles.can_approve_task(user, t),
                "can_remove": roles.can_delete_task(user, t),
            }
            for t in tasks
        ]
        links = []
        partners = (
            TaskPartner.objects.filter(work_group_id__in=ids)
            .exclude(task__work_group_id__in=ids)
            .select_related("task__work_group", "task__owner_role", "work_group", "role", "needed_when", "reviewed_by")
            .order_by("task__code", "slot")
        )
        for p in partners:
            links.append(link_row("partner", p, p.task, p.work_group, p.need, user))
        # How long each decision has waited (1.40), and what the groups' own tasks depend on.
        from .approvals import dependencies, escalation_days, link_waiting_since, waiting_days

        days = escalation_days()
        by_task = {t.id: t for t in tasks}
        for row in direct:
            since = by_task[row["id"]].ready_at
            row.update(waiting_since=since, waiting_days=waiting_days(since), escalated=waiting_days(since) > days)
        rows_by_key = {("partner", p.id): p for p in partners}
        for row in links:
            obj = rows_by_key[(row["kind"], row["id"])]
            live = row["review"] == Decision.PENDING and obj.task.status in (
                "ready",
                "leader_approved",
                "in_master_plan",
            )
            since = link_waiting_since(obj, obj.task) if live else None
            wait = waiting_days(since) if since else 0
            row.update(waiting_since=since, waiting_days=wait, escalated=bool(since) and wait > days)
        count = lambda rows, key: sum(1 for x in rows if x[key] == Decision.PENDING)  # noqa: E731
        deps = dependencies(user, ids)
        return Response(
            {
                "groups": [
                    {"id": g.id, "code": g.code, "name": g.name, "leader": person(g.leader)}
                    for g in groups.select_related("leader")
                ],
                "direct": direct,
                "links": links,
                "dependencies": deps,
                "escalation_days": days,
                "pending": {
                    "direct": count(direct, "approval"),
                    "links": count(links, "review"),
                    "dependencies": count(deps, "review"),
                    "escalated": sum(1 for r in [*direct, *links] if r["escalated"]),
                },
            }
        )

    @extend_schema(parameters=[OpenApiParameter("work_group", int)], responses={200: dict})
    @action(detail=False, methods=["get"])
    def approvals(self, request):
        """
        The pending approvals page (1.40): tasks waiting for their leader and links waiting for the other group's
        leader, with how long each has waited (working days) and whether it passed the TMO escalation days.
        The TMO, administrators and viewers see every group; leaders and teams what involves their groups.
        """
        from .approvals import tracker

        if bad_int_param(request, "work_group"):
            raise ValidationError({"work_group": "Pick a work group by its number."})
        return Response(tracker(request.user, int_param(request, "work_group")))

    @extend_schema(
        parameters=[OpenApiParameter("table", str, enum=["leader", "links", "escalated", "all"]),
                    OpenApiParameter("work_group", int), OpenApiParameter("q", str),
                    OpenApiParameter("decides", str), OpenApiParameter("owner", str),
                    OpenApiParameter("priority", str), OpenApiParameter("waiting", str, enum=["escalated", "on_time"]),
                    OpenApiParameter("min_days", int)],
        responses={200: OpenApiTypes.BINARY},
    )  # fmt: skip
    @action(detail=False, methods=["get"], url_path="approvals/export")
    def approvals_export(self, request):
        """The pending approvals page as an Excel file (1.41): one table, or all of them."""
        from .approvals import TABLES, export_workbook, filtered, tracker

        table = request.query_params.get("table", "all")
        if table not in (*TABLES, "all"):
            raise ValidationError({"table": "Choose leader, links, escalated or all."})
        if bad_int_param(request, "work_group"):
            raise ValidationError({"work_group": "Pick a work group by its number."})
        qp = request.query_params
        min_days = qp.get("min_days", "")
        if min_days and not min_days.isdigit():
            raise ValidationError({"min_days": "Give a number of working days."})
        if qp.get("waiting", "") not in ("", "escalated", "on_time"):
            raise ValidationError({"waiting": "Choose escalated or on_time."})
        filters = {k: (qp.get(k) or "").strip()[:100] for k in ("q", "decides", "owner", "priority", "waiting")}
        filters["min_days"] = int(min_days) if min_days else 0
        data = filtered(tracker(request.user, int_param(request, "work_group")), filters)
        content = export_workbook(data, table)
        name = {"all": "approvals", **{k: k for k in TABLES}}[table]
        audit.record(request.user, "export", "Report", summary=f"TMO Escalation exported to Excel ({table})")
        response = HttpResponse(
            content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        stamp = f"{timezone.localtime():%Y%m%d-%H%M}"
        response["Content-Disposition"] = f'attachment; filename="task-register-{name}-{stamp}.xlsx"'
        return response

    @action(detail=False, methods=["get"], url_path="master-plan")
    def master_plan(self, request):
        """
        Tasks the leader approved (for the TMO to decide) or in the Master Plan; with ?all=1 every task at
        any lifecycle stage (for the Gantt timeline grouped by lifecycle). Administrators, the TMO and viewers.
        """
        if not roles.can_view_master_plan(request.user):
            raise PermissionDenied("The Master Plan is available to the TMO, administrators and the committee.")
        qs = task_queryset()
        if request.query_params.get("all") not in ("1", "true", "True"):
            qs = qs.filter(status__in=["leader_approved", "in_master_plan"])
        if bad_int_param(request, "work_group"):
            qs = qs.none()
        elif (wg := int_param(request, "work_group")) is not None:
            qs = qs.filter(work_group_id=wg)
        return Response(plan_rows(qs, request.user))


class TaskChildViewSet(viewsets.ModelViewSet):
    """Shared rules for records that belong to a task (activities)."""

    entity = "Record"

    def perform_create(self, serializer):
        obj = serializer.save()
        self._log("create", obj, "added", audit.created(activity_snapshot(obj)))
        self._rollup(obj.task)

    @staticmethod
    def _rollup(task):
        """A task in the plan takes its progress from its activities (1.43): an administrator's change counts."""
        if task.status == "in_master_plan":
            from .progress import rollup_task

            rollup_task(task)

    def perform_update(self, serializer):
        if not roles.can_edit_task(self.request.user, serializer.instance.task):
            raise PermissionDenied(_locked_message(serializer.instance.task))
        before = activity_snapshot(serializer.instance)
        obj = serializer.save()
        self._log("update", obj, "updated", audit.diff(before, activity_snapshot(obj)))
        self._rollup(obj.task)

    def perform_destroy(self, instance):
        if not roles.can_edit_task(self.request.user, instance.task):
            raise PermissionDenied(_locked_message(instance.task))
        task, code = instance.task, getattr(instance, "code", "")
        before = activity_snapshot(instance)
        instance.delete()
        audit.record(
            self.request.user,
            "delete",
            "Task",
            task,
            f"{task.code}: {self.entity.lower()} {code} removed".replace("  ", " "),
            changes=audit.deleted(before),
        )
        self._rollup(task)

    def _log(self, action, obj, verb, changes=None):
        code = getattr(obj, "code", "")
        audit.record(
            self.request.user,
            action,
            "Task",
            obj.task,
            f"{obj.task.code}: {self.entity.lower()} {code} {verb}".replace("  ", " "),
            changes=changes,
        )


class ActivityViewSet(TaskChildViewSet):
    serializer_class = ActivitySerializer
    filterset_fields = ["task", "task__work_group"]
    entity = "Activity"
    pagination_class = None

    def get_queryset(self):
        return visibility.activities(
            self.request.user,
            Activity.objects.select_related(
                "task__work_group", "task__workstream", "task__direction", "owner__work_group", "progress_status"
            ).prefetch_related(
                "predecessors__task", Prefetch("co_owners", queryset=GroupMember.objects.select_related("work_group"))
            ),
        )


class PartnerViewSet(ReviewMixin, viewsets.ReadOnlyModelViewSet):
    """Partner rows: what each task needs from its partner groups. Edited in the task form."""

    serializer_class = PartnerLinkSerializer
    filterset_class = PartnerFilter
    review_group_field = "work_group_id"
    entity = "Partner row"

    def after_review(self, row, user):
        from .partner_tasks import create_partner_task, needs_task

        if not needs_task(row):
            return None
        created = create_partner_task(row, user)
        if created is not None:
            row.refresh_from_db()
        return created

    def get_queryset(self):
        qs = TaskPartner.objects.select_related(
            "task__work_group", "work_group", "their_task__work_group", "reviewed_by"
        ).order_by("task__code", "slot")
        return visibility.partners(self.request.user, qs)


__all__ = ["ActivityViewSet", "PartnerViewSet", "TaskViewSet"]


class NotificationViewSet(viewsets.ViewSet):
    """
    The action centre: what the signed-in person has to do now (see notifications.py). `POST seen/` records
    that the list was opened, so only items that arrive later are marked new.
    """

    @extend_schema(responses={200: dict})
    def list(self, request):
        return Response(notifications_for(request.user))

    @extend_schema(request=None, responses={204: None})
    @action(detail=False, methods=["post"])
    def seen(self, request):
        mark_seen(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
