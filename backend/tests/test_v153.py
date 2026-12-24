"""1.53: a leader's decision on a link is final; the messages after an action stay on screen as set."""

from apps.core import audit
from apps.register.models import Task, TaskPartner


def _hcm_link():
    row = TaskPartner.objects.get(task__code="ICT-T030", work_group__code="HCM")
    TaskPartner.objects.filter(pk=row.pk).update(review="pending", review_note="", reviewed_by=None, reviewed_at=None)
    row.refresh_from_db()
    return row


def test_an_approved_link_cannot_be_rejected_or_approved_again(client_for):
    row = _hcm_link()
    leader = client_for("rakan.alauni")
    url = f"/api/partners/{row.id}/review/"
    assert leader.post(url, {"decision": "approved"}, format="json").status_code == 200
    again = leader.post(url, {"decision": "rejected", "note": "Changed my mind"}, format="json")
    assert again.status_code == 400 and "final" in str(again.json())
    assert leader.post(url, {"decision": "approved"}, format="json").status_code == 400
    row.refresh_from_db()
    assert row.review == "approved" and row.review_note == ""
    # Not even an administrator changes it.
    assert client_for("admin").post(url, {"decision": "rejected"}, format="json").status_code == 400


def test_a_rejected_link_cannot_be_approved(client_for):
    row = _hcm_link()
    leader = client_for("rakan.alauni")
    url = f"/api/partners/{row.id}/review/"
    assert leader.post(url, {"decision": "rejected", "note": "Not ours"}, format="json").status_code == 200
    r = leader.post(url, {"decision": "approved"}, format="json")
    assert r.status_code == 400 and "already rejected" in str(r.json())
    row.refresh_from_db()
    assert row.review == "rejected"


def test_messages_stay_three_seconds_by_default_and_the_admin_changes_it(client_for):
    member = client_for("ict.team")
    assert member.get("/api/auth/me/").json()["message_seconds"] == 3
    admin = client_for("admin")
    assert admin.get("/api/auth/settings/").json()["message_seconds"] == 3
    assert admin.patch("/api/auth/settings/", {"message_seconds": 1}, format="json").status_code == 400
    assert admin.patch("/api/auth/settings/", {"message_seconds": 16}, format="json").status_code == 400
    assert admin.patch("/api/auth/settings/", {"message_seconds": 5}, format="json").status_code == 200
    assert member.get("/api/auth/me/").json()["message_seconds"] == 5
    assert member.patch("/api/auth/settings/", {"message_seconds": 8}, format="json").status_code == 403


def test_the_history_holds_the_tasks_own_steps_only(client_for):
    """1.53.1: an activity added is not "Created", and a decision on progress is not the leader's decision."""
    team = client_for("ict.team")
    task = Task.objects.filter(work_group__code="ICT", status="draft").first()
    day = "2027-02-01"
    Task.objects.filter(pk=task.pk).update(planned_start=day, planned_finish="2027-03-31")
    kinds = lambda: [e["kind"] for e in team.get(f"/api/tasks/{task.id}/workflow/").json()["events"]]  # noqa: E731
    before = kinds()
    r = team.post("/api/activities/", {"task": task.id, "name": "One more step", "start_date": day,
                                       "finish_date": day}, format="json")  # fmt: skip
    assert r.status_code == 201, r.content
    assert kinds() == before

    for word in ("approved", "rejected"):
        audit.record(None, "approval", "Task", task, f"{task.code}: progress change {word} by the TMO", changes={})
    assert kinds() == before
