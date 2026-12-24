"""TMO review (the TMO Action Center until 1.28) and the management board reports."""

from django.utils import timezone

from apps.register.models import Task


def test_tmo_desk_lists_leader_approved_tasks_and_recent_decisions(client_for):
    tmo = client_for("tmo.officer")
    t = Task.objects.filter(status="ready").first() or Task.objects.first()
    Task.objects.filter(pk=t.pk).update(status="leader_approved", approval="approved", approval_at=timezone.now())
    body = tmo.get("/api/tmo-desk/").json()
    waiting = {r["code"] for r in body["waiting"]}
    assert waiting == set(Task.objects.filter(status="leader_approved").values_list("code", flat=True))
    assert all("waiting_days" in r and "can_include" in r for r in body["waiting"])

    row = next(r for r in body["waiting"] if r["can_return"])
    tmo.post(f"/api/tasks/{row['id']}/transition/", {"status": "needs_completion", "note": "Dates"}, format="json")
    body = tmo.get("/api/tmo-desk/").json()
    assert row["code"] not in {r["code"] for r in body["waiting"]}
    back = next(d for d in body["decided"] if d["code"] == row["code"])
    assert back["outcome"] == "returned" and back["note"] == "Dates" and back["by"]


def test_tmo_desk_is_for_the_tmo_and_administrators(client_for):
    assert client_for("admin").get("/api/tmo-desk/").status_code == 200
    for user in ("shadi.alghanim", "ict.team", "committee.viewer"):
        assert client_for(user).get("/api/tmo-desk/").status_code == 403
