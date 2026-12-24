"""
1.39: the approve / reject decisions end to end (leader, TMO, links) with the audit trail, decisions that
arrive on a page that is out of date, and the data behind the Workload by owner page and the Overview's
Tasks by workstream.
"""

from apps.core.models import AuditLog
from apps.register import views
from apps.register.models import Task, TaskPartner


def _task(code):
    return Task.objects.get(code=code)


def _post(client, url, body):
    return client.post(url, body, format="json")


def test_full_lifecycle_of_approvals_and_rejections(client_for):
    t = _task("ICT-T030")
    fp, leader, tmo = client_for("ict.team"), client_for("shadi.alghanim"), client_for("tmo.officer")
    move, decide = f"/api/tasks/{t.id}/transition/", f"/api/tasks/{t.id}/approval/"

    assert _post(fp, move, {"status": "ready"}).json()["status"] == "ready"
    r = _post(leader, decide, {"decision": "rejected", "note": "Add the HR partner"})
    assert r.json()["status"] == "needs_completion" and r.json()["approval"] == "rejected"
    assert _post(fp, move, {"status": "ready"}).json()["approval"] == "pending"
    r = _post(leader, decide, {"decision": "approved", "note": "Fine"})
    assert r.json()["status"] == "leader_approved" and r.json()["approval_note"] == "Fine"
    r = _post(tmo, move, {"status": "needs_completion", "note": "Dates overlap the freeze"})
    assert r.json()["status"] == "needs_completion" and r.json()["approval"] == "pending"
    _post(fp, move, {"status": "ready"})
    _post(leader, decide, {"decision": "approved"})
    TaskPartner.objects.filter(task__code="ICT-T030").update(review="approved")  # 1.51: every link approved first
    r = _post(tmo, move, {"status": "in_master_plan"})
    assert r.status_code == 200 and r.json()["status"] == "in_master_plan"

    # Every step is in the audit trail, in order, with who decided.
    kinds = list(
        AuditLog.objects.filter(entity="Task", entity_id=str(t.id), action__in=["approval", "transition"])
        .order_by("id")
        .values_list("action", flat=True)
    )
    assert kinds == ["transition", "approval", "transition", "approval", "transition", "transition", "approval",
                     "transition"]  # fmt: skip


def test_a_second_decision_on_the_same_task_is_refused_clearly(client_for):
    t = _task("ICT-T030")
    _post(client_for("ict.team"), f"/api/tasks/{t.id}/transition/", {"status": "ready"})
    leader = client_for("shadi.alghanim")
    assert _post(leader, f"/api/tasks/{t.id}/approval/", {"decision": "approved"}).status_code == 200
    # A double click, or the delegate deciding a moment later on an old page.
    r = _post(leader, f"/api/tasks/{t.id}/approval/", {"decision": "rejected", "note": "x"})
    assert r.status_code == 400 and "Leader Approved" in str(r.json())
    assert _task("ICT-T030").status == "leader_approved" and _task("ICT-T030").approval == "approved"


def test_decision_racing_another_change_is_refused(client_for, monkeypatch):
    """The row lock finds the task moved by someone else between loading it and deciding."""
    t = _task("ICT-T030")
    _post(client_for("ict.team"), f"/api/tasks/{t.id}/transition/", {"status": "ready"})
    monkeypatch.setattr(views, "_locked_status", lambda task: "draft")
    r = _post(client_for("shadi.alghanim"), f"/api/tasks/{t.id}/approval/", {"decision": "approved"})
    assert r.status_code == 400
    r = _post(client_for("ict.team"), f"/api/tasks/{t.id}/transition/", {"status": "draft"})
    assert r.status_code == 400 and "Someone else changed this task" in str(r.json())
    monkeypatch.undo()
    assert _task("ICT-T030").status == "ready" and _task("ICT-T030").approval == "pending"


def test_tmo_cannot_include_before_the_leader_and_needs_a_reason_to_send_back(client_for):
    t = _task("ICT-T030")
    _post(client_for("ict.team"), f"/api/tasks/{t.id}/transition/", {"status": "ready"})
    tmo = client_for("tmo.officer")
    assert _post(tmo, f"/api/tasks/{t.id}/transition/", {"status": "in_master_plan"}).status_code == 403
    _post(client_for("shadi.alghanim"), f"/api/tasks/{t.id}/approval/", {"decision": "approved"})
    r = _post(tmo, f"/api/tasks/{t.id}/transition/", {"status": "needs_completion", "note": "   "})
    assert r.status_code == 400


def test_link_review_is_final_once_approved(client_for):
    # 1.53: approve and reject are final (before: approve, then reject, then approve again).
    row = TaskPartner.objects.get(task__code="ICT-T041", work_group__code="HCM")
    TaskPartner.objects.filter(pk=row.pk).update(review="pending")  # a fresh request (seed may hold a decision)
    hr = client_for("rakan.alauni")
    url = f"/api/partners/{row.id}/review/"
    assert _post(hr, url, {"decision": "approved"}).json()["review"] == "approved"
    r = _post(hr, url, {"decision": "rejected", "note": "Not our scope"})
    assert r.status_code == 400 and "final" in str(r.json())
    row.refresh_from_db()
    assert row.review == "approved" and row.review_note == ""
    assert AuditLog.objects.filter(action="review").count() >= 1


def test_activities_carry_what_the_workload_page_needs(client_for):
    rows = client_for("tmo.officer").get("/api/activities/").json()
    assert rows
    a = rows[0]
    for key in ("owner", "owner_name", "owner_group", "owner_type", "owner_job_title", "task_priority",
                "task_workstream", "task_direction", "task_status", "work_group_code", "duration_days"):  # fmt: skip
        assert key in a, key
    assert {r["task_priority"] for r in rows} <= {"critical", "high", "medium", "low"}
    assert any(r["owner_type"] for r in rows if r["owner"])


def test_activities_list_stays_flat_in_queries(client_for, django_assert_max_num_queries):
    tmo = client_for("tmo.officer")
    with django_assert_max_num_queries(15):
        assert tmo.get("/api/activities/").status_code == 200


def test_summary_rows_have_workstream_and_priority(client_for):
    s = client_for("tmo.officer").get("/api/tasks/summary/").json()
    row = s["drill"]["rows"][0]
    assert "workstream" in row and "workstream_id" in row and row["priority"] in ("critical", "high", "medium", "low")
    named = [r for r in s["drill"]["rows"] if r["workstream_id"]]
    assert named and all(r["workstream"] for r in named)
