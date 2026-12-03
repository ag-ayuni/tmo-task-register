"""
Start the register afresh (1.33): delete every task with its activities and partner rows,
for the official launch after a trial. Administrators only, from System settings or the command line
(`python manage.py reset_tasks`).

What stays: work groups, directions, sub-objectives, the dropdown lists, group members, user accounts and
roles, delegations, System settings, the audit trail and the restore points.

Safety: a restore point of all current data is taken first (Backup & restore can bring everything back);
the administrator types RESET TASKS and their password; the reset is one transaction and is recorded in
the audit trail and the security log. Task numbers (HCM-T001 ...) and record ids start again from 1.
"""

from __future__ import annotations

from django.core.management.color import no_style
from django.db import connection, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backup.views import IsAdministrator
from apps.core import audit
from apps.core.security import log_event

from .models import Activity, ProgressUpdate, ProgressUpdateActivity, Task, TaskPartner

CONFIRM_PHRASE = "RESET TASKS"


def counts() -> dict[str, int]:
    return {
        "tasks": Task.objects.count(),
        "activities": Activity.objects.count(),
        "partners": TaskPartner.objects.count(),
    }


def _restart_numbering() -> None:
    """Record ids start from 1 again (on Postgres; SQLite reuses them by itself)."""
    tables = [
        Task,
        Activity,
        TaskPartner,
        ProgressUpdate,
        ProgressUpdateActivity,
        Activity.predecessors.through,
        Activity.co_owners.through,
    ]
    with connection.cursor() as cursor:
        for sql in connection.ops.sequence_reset_sql(no_style(), tables):
            cursor.execute(sql)


def reset_tasks(user=None, restore_point: bool = True) -> dict:
    """Delete all task data; returns what was removed and the restore point kept before it."""
    from apps.backup import services as backup

    removed = counts()
    point = None
    if restore_point and removed["tasks"]:
        point = backup.create_restore_point("Before resetting the task data", user)
    with transaction.atomic():
        # Rows that point at other tasks first, then the tasks (activities and their links follow them).
        Activity.predecessors.through.objects.all().delete()
        Activity.objects.all().delete()
        TaskPartner.objects.all().delete()
        Task.objects.all().delete()
        _restart_numbering()
        audit.record(
            user,
            "delete",
            "Task",
            summary=f"Task data reset for a fresh start: {removed['tasks']} tasks, {removed['activities']} "
            f"activities and {removed['partners']} partner rows deleted",
            label="All tasks",
            actor_name="command line",
        )
    return {"removed": removed, "restore_point": point.id if point else None}


class ResetSerializer(serializers.Serializer):
    confirm = serializers.CharField(max_length=40, allow_blank=True, default="")
    password = serializers.CharField(max_length=256, allow_blank=True, default="", trim_whitespace=False)


class TaskResetView(APIView):
    """GET: how much task data there is. POST {confirm, password}: delete it all (after a restore point)."""

    permission_classes = [IsAdministrator]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response({"counts": counts(), "confirm_phrase": CONFIRM_PHRASE})

    @extend_schema(request=ResetSerializer, responses={200: dict})
    def post(self, request):
        form = ResetSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        if form.validated_data["confirm"].strip().upper() != CONFIRM_PHRASE:
            return Response(
                {"confirm": [f"Type {CONFIRM_PHRASE} to confirm that every task will be deleted."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # OWASP A07: a destructive action asks for the password again.
        user = request.user
        if not user.check_password(form.validated_data["password"]):
            log_event("task_reset_refused", request, reason="password")
            return Response(
                {"password": ["Your password is not right. Enter the password you sign in with."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        result = reset_tasks(user)
        log_event("task_reset", request, tasks=result["removed"]["tasks"])
        return Response({**result, "counts": counts()})
