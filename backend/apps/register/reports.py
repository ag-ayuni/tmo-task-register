"""
TMO review (1.27):

* GET /api/tmo-desk/ — every task its work group leader approved, waiting for the TMO to include it in the
  Master Plan or send it back, and the TMO's decisions of the last 30 days. TMO Officers and administrators.

The management board reports (board summary, dependencies) were removed in 1.43 with their page.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import roles

from .models import Task
from .serializers import person
from .views import plan_rows, task_queryset

S = Task.Status
STAGES = [S.DRAFT, S.NEEDS_COMPLETION, S.READY, S.LEADER_APPROVED, S.IN_MASTER_PLAN]
DECIDED_DAYS = 30


def _days_since(when) -> int | None:
    if not when:
        return None
    return max(0, (timezone.localdate() - timezone.localtime(when).date()).days)


class TmoDeskView(APIView):
    @extend_schema(parameters=[OpenApiParameter("work_group", int)], responses={200: dict})
    def get(self, request):
        user = request.user
        if not (roles.is_tmo(user) or roles.is_admin(user)):
            raise PermissionDenied("TMO review is for TMO Officers and administrators.")
        qs = task_queryset().filter(status=S.LEADER_APPROVED)
        wg = request.query_params.get("work_group")
        if wg and str(wg).isdigit():
            qs = qs.filter(work_group_id=wg)
        rows = plan_rows(qs.select_related("approval_by"), user)
        for r in rows:
            r["waiting_days"] = _days_since(r["approval_at"])
        # Longest waiting first.
        rows.sort(key=lambda r: (-(r["waiting_days"] or 0), r["code"]))

        since = timezone.now() - timedelta(days=DECIDED_DAYS)
        decided_qs = Task.objects.select_related("work_group", "tmo_by").filter(tmo_at__gte=since)
        if wg and str(wg).isdigit():
            decided_qs = decided_qs.filter(work_group_id=wg)
        decided = [
            {
                "id": t.id,
                "code": t.code,
                "title": t.title,
                "work_group_code": t.work_group.code,
                # A reason is written only when the TMO sends a task back.
                "outcome": "returned" if t.tmo_note else "included",
                "note": t.tmo_note,
                "by": person(t.tmo_by),
                "at": t.tmo_at,
                "status": t.status,
            }
            for t in decided_qs.order_by("-tmo_at")[:50]
        ]
        return Response({"waiting": rows, "decided": decided, "decided_days": DECIDED_DAYS})
