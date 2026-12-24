"""1.38: a task's priority (Critical, High, Medium, Low): saved with the task, listed, filtered, exported."""

from io import BytesIO

from openpyxl import load_workbook

from apps.register.models import Task

from .test_register_api import base_task


def test_priority_defaults_to_medium_and_is_saved(client_for):
    c = client_for("ict.team")
    body = base_task()
    r = c.post("/api/tasks/", body, format="json")
    assert r.status_code == 201 and r.json()["priority"] == "medium"
    task_id = r.json()["id"]
    r = c.patch(f"/api/tasks/{task_id}/", {"priority": "critical"}, format="json")
    assert r.status_code == 200 and Task.objects.get(pk=task_id).priority == "critical"
    r = c.patch(f"/api/tasks/{task_id}/", {"priority": "urgent"}, format="json")
    assert r.status_code == 400 and "priority" in r.json()


def test_priority_in_lists_filters_master_plan_and_excel(client_for):
    admin = client_for("admin")
    Task.objects.filter(code__startswith="ICT").update(priority="high")
    rows = admin.get("/api/tasks/?priority=high").json()
    rows = rows["results"] if isinstance(rows, dict) else rows
    assert rows and all(r["priority"] == "high" for r in rows)
    plan = admin.get("/api/tasks/master-plan/?all=1").json()
    assert plan and all(r["priority"] in {"critical", "high", "medium", "low"} for r in plan)
    wb = load_workbook(BytesIO(admin.get("/api/backup/export-excel/").content))
    ws = wb["Task Register"]
    headers = [c.value for c in ws[1]]
    assert "Priority" in headers
    col = headers.index("Priority")
    assert {row[col].value for row in ws.iter_rows(min_row=2)} >= {"High"}


def test_the_sample_has_every_priority(seeded):
    assert set(Task.objects.values_list("priority", flat=True)) == {"critical", "high", "medium", "low"}
