"""1.42: a task in the Master Plan is locked until the TMO sends it back; a started task only Admin changes."""

import pytest

from apps.register.models import Task


@pytest.fixture
def planned(seeded):
    t = Task.objects.filter(work_group__code="ICT", status="in_master_plan").order_by("code").first()
    assert t
    return t


def _move(client, task, status, note="Please revise the dates"):
    return client.post(f"/api/tasks/{task.id}/transition/", {"status": status, "note": note}, format="json")


def test_in_master_plan_is_locked_for_the_group_and_the_leader(client_for, planned):
    for user in ("ict.team", "shadi.alghanim"):
        c = client_for(user)
        access = c.get(f"/api/tasks/{planned.id}/").json()["access"]
        assert access["can_edit"] is False and access["transitions"] == [] and access["locked"] == "in_master_plan"
        r = c.patch(f"/api/tasks/{planned.id}/", {"title": "Changed while in the plan"}, format="json")
        assert r.status_code in (403, 400)
        r = _move(c, planned, "needs_completion")
        assert r.status_code == 403 and "Only the TMO can unlock" in r.json()["detail"]


def test_only_the_tmo_unlocks_and_sends_back(client_for, planned):
    r = _move(client_for("tmo.officer"), planned, "needs_completion")
    assert r.status_code == 200, r.content
    planned.refresh_from_db()
    assert planned.status == "needs_completion"
    assert client_for("ict.team").get(f"/api/tasks/{planned.id}/").json()["access"]["can_edit"] is True


def test_a_started_task_is_locked_for_everyone_but_admin(client_for, planned):
    Task.objects.filter(pk=planned.pk).update(progress="in_progress", progress_percent=20)
    tmo = client_for("tmo.officer")
    access = tmo.get(f"/api/tasks/{planned.id}/").json()["access"]
    assert access["locked"] == "started" and "needs_completion" not in access["transitions"]
    r = _move(tmo, planned, "needs_completion")
    assert r.status_code == 403 and "Only an administrator" in r.json()["detail"]
    # Even back in Needs completion (by Admin), the group cannot edit a started task.
    admin = client_for("admin")
    assert admin.get(f"/api/tasks/{planned.id}/").json()["access"]["can_edit"] is True
    assert _move(admin, planned, "needs_completion").status_code == 200
    assert client_for("ict.team").get(f"/api/tasks/{planned.id}/").json()["access"]["can_edit"] is False
    r = client_for("ict.team").patch(f"/api/tasks/{planned.id}/", {"title": "Changed after start"}, format="json")
    assert r.status_code == 403 and "work has started" in r.json()["detail"]


def test_a_started_task_cannot_go_back_to_not_started_without_admin(client_for, planned):
    Task.objects.filter(pk=planned.pk).update(progress="in_progress", progress_percent=20)
    r = client_for("ict.team").post(
        f"/api/progress/{planned.id}/request/", {"progress": "not_started", "progress_percent": 0}, format="json"
    )
    assert r.status_code == 400 and "only an administrator" in str(r.content)
