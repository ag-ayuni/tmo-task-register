"""
Sample data (1.35, System settings › Sample data, administrators): load the sample register for a trial or
a demonstration, and remove it again while keeping real tasks.

GET  /api/register/sample/                 how many sample and real tasks there are, and what is possible
POST /api/register/sample/ {"action": "load"}     load the 55 sample tasks (into an empty register only:
                                                  their numbers, such as ICT-T001, are fixed)
POST /api/register/sample/ {"action": "remove"}   delete the sample tasks with their activities, partner
                                                  rows; real tasks stay

Loading adds the sample's dropdown values and any missing work-group data; it does not create or change
user accounts (the trial users come only from SEED_DEMO=true at start). Removing takes a restore point
first. Both are recorded in the audit trail and the security log.
"""

from __future__ import annotations

from io import StringIO

from django.core.management import call_command
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backup.views import IsAdministrator
from apps.core import audit
from apps.core.security import log_event

from .models import Activity, Task
from .reset import _restart_numbering


def info() -> dict:
    sample = Task.objects.filter(is_sample=True).count()
    real = Task.objects.filter(is_sample=False).count()
    return {
        "sample_tasks": sample,
        "sample_activities": Activity.objects.filter(task__is_sample=True).count(),
        "real_tasks": real,
        "can_load": sample + real == 0,
        "can_remove": sample > 0,
    }


def load(user=None) -> dict:
    if Task.objects.exists():
        raise ValueError("The sample can be loaded into an empty register only.")
    call_command("seed_demo", "--no-users", stdout=StringIO())
    n = Task.objects.filter(is_sample=True).count()
    audit.record(user, "create", "Task", label="Sample data", summary=f"Sample register loaded: {n} tasks",
                 actor_name="command line")  # fmt: skip
    return info()


def remove(user=None, restore_point: bool = True) -> dict:
    from apps.backup import services as backup

    n = Task.objects.filter(is_sample=True).count()
    point = backup.create_restore_point("Before removing the sample data", user) if restore_point and n else None
    with transaction.atomic():
        sample = Task.objects.filter(is_sample=True)
        Activity.predecessors.through.objects.filter(from_activity__task__in=sample).delete()
        Activity.predecessors.through.objects.filter(to_activity__task__in=sample).delete()
        sample.delete()  # activities and partner rows go with their task
        if not Task.objects.exists():
            _restart_numbering()
        audit.record(user, "delete", "Task", label="Sample data",
                     summary=f"Sample data removed: {n} sample tasks deleted; real tasks kept",
                     actor_name="command line")  # fmt: skip
    return {**info(), "removed": n, "restore_point": point.id if point else None}


class SampleActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["load", "remove"])


class SampleDataView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response(info())

    @extend_schema(request=SampleActionSerializer, responses={200: dict})
    def post(self, request):
        form = SampleActionSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        if form.validated_data["action"] == "load":
            if Task.objects.exists():
                return Response(
                    {"detail": "The sample can be loaded into an empty register only, because its task numbers "
                               "(such as ICT-T001) are fixed. Remove the tasks first (Reset task data)."},
                    status=status.HTTP_400_BAD_REQUEST,
                )  # fmt: skip
            result = load(request.user)
            log_event("sample_loaded", request, tasks=result["sample_tasks"])
            return Response(result)
        result = remove(request.user)
        log_event("sample_removed", request, tasks=result["removed"])
        return Response(result)
