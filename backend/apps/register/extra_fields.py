"""The TMO's additional fields (1.50) added to the rows of the Master Plan and the Execution tracker (1.50.2).

Only the TMO and administrators get them (1.52) (they search on them); for everyone else the rows carry none.
"""

from __future__ import annotations

from collections import defaultdict

from apps.accounts import roles

from .models import TaskExtraField


def can_see(user) -> bool:
    return roles.keeps_extra_fields(user)


def add_to_rows(rows: list[dict], user) -> list[dict]:
    """Give each row its additional fields ([{name, value}], in order) when the user may see them. One query."""
    if not rows or not can_see(user):
        return rows
    by_task: dict[int, list[dict]] = defaultdict(list)
    fields = TaskExtraField.objects.filter(task_id__in=[r["id"] for r in rows]).order_by("task_id", "order")
    for f in fields.values("task_id", "name", "value"):
        by_task[f["task_id"]].append({"name": f["name"], "value": f["value"]})
    for r in rows:
        r["extra_fields"] = by_task.get(r["id"], [])
    return rows
