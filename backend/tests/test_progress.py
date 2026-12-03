"""1.41: progress of tasks in the Master Plan: the Focal Point asks, the TMO approves, then it shows."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.models import AuditLog
from apps.register.models import ProgressUpdate, Task


@pytest.fixture
def planned(seeded):
    t = Task.objects.filter(work_group__code="ICT", status="in_master_plan").order_by("code").first()
    assert t, "an ICT task in the Master Plan"
    return t


def _ask(client, task, **body):
    return client.post(f"/api/progress/{task.id}/request/", body, format="json")


def test_tasks_in_the_plan_start_not_started(client_for, planned):
    data = client_for("ict.team").get("/api/progress/").json()
    row = next(r for r in data["tasks"] if r["id"] == planned.id)
    assert row["progress"] == "not_started" and row["progress_percent"] == 0 and row["can_request"] is True
    assert all(r["work_group_code"] == "ICT" for r in data["tasks"])
    assert data["can_decide"] is False
    every = client_for("tmo.officer").get("/api/progress/").json()
    assert every["can_decide"] is True
    assert every["summary"]["total"] == Task.objects.filter(status="in_master_plan").count()


def test_focal_point_asks_and_tmo_approves(client_for, planned):
    fp, tmo = client_for("ict.team"), client_for("tmo.officer")
    start = timezone.localdate() - timedelta(days=3)
    r = _ask(fp, planned, progress="in_progress", progress_percent=30, actual_start=str(start), note="Kick-off done")
    assert r.status_code == 201, r.content
    req = r.json()
    planned.refresh_from_db()
    assert planned.progress == "not_started"  # not in the plan until the TMO approves
    row = next(x for x in tmo.get("/api/progress/").json()["tasks"] if x["id"] == planned.id)
    assert row["pending"]["progress"] == "in_progress" and row["pending"]["requested_by"]
    assert row["pending"]["can_withdraw"] is False  # only the person who asked (or an administrator)
    mine = next(x for x in fp.get("/api/progress/").json()["tasks"] if x["id"] == planned.id)
    assert mine["pending"]["can_withdraw"] is True
    r = tmo.post(f"/api/progress/requests/{req['id']}/decide/", {"decision": "approved"}, format="json")
    assert r.status_code == 200 and r.json()["decision"] == "approved"
    planned.refresh_from_db()
    assert (planned.progress, planned.progress_percent, planned.actual_start) == ("in_progress", 30, start)
    assert planned.progress_note == "Kick-off done" and planned.progress_at
    assert AuditLog.objects.filter(entity="Task", entity_id=str(planned.id), summary__contains="approved").exists()


def test_tmo_rejects_with_a_reason(client_for, planned):
    fp, tmo = client_for("ict.team"), client_for("tmo.officer")
    req = _ask(fp, planned, progress="in_progress", progress_percent=10, actual_start=str(timezone.localdate())).json()
    url = f"/api/progress/requests/{req['id']}/decide/"
    assert tmo.post(url, {"decision": "rejected"}, format="json").status_code == 400  # a reason is needed
    r = tmo.post(url, {"decision": "rejected", "note": "Work has not started yet"}, format="json")
    assert r.status_code == 200
    planned.refresh_from_db()
    assert planned.progress == "not_started"
    last = next(x for x in fp.get("/api/progress/").json()["tasks"] if x["id"] == planned.id)["last_decision"]
    assert last["decision"] == "rejected" and last["decision_note"] == "Work has not started yet"
    # Decided once: a second decision is refused.
    assert tmo.post(url, {"decision": "approved"}, format="json").status_code == 400


def test_completed_needs_dates_and_means_100(client_for, planned):
    fp = client_for("ict.team")
    today = timezone.localdate()
    r = _ask(fp, planned, progress="completed", progress_percent=60, actual_start=str(today - timedelta(days=9)))
    assert r.status_code == 400 and "actual_finish" in r.json()
    r = _ask(fp, planned, progress="completed", progress_percent=60, actual_start=str(today),
             actual_finish=str(today - timedelta(days=1)))  # fmt: skip
    assert r.status_code == 400 and "before the actual start" in str(r.json())
    r = _ask(fp, planned, progress="in_progress", progress_percent=40, actual_start=str(today + timedelta(days=2)))
    assert r.status_code == 400 and "future" in str(r.json())
    r = _ask(fp, planned, progress="completed", progress_percent=60, actual_start=str(today - timedelta(days=9)),
             actual_finish=str(today))  # fmt: skip
    assert r.status_code == 201 and r.json()["progress_percent"] == 100


def test_a_new_request_replaces_the_waiting_one(client_for, planned):
    fp = client_for("ict.team")
    first = _ask(
        fp, planned, progress="in_progress", progress_percent=10, actual_start=str(timezone.localdate())
    ).json()
    second = _ask(fp, planned, progress="in_progress", progress_percent=20, actual_start=str(timezone.localdate()))
    assert second.status_code == 201
    assert ProgressUpdate.objects.get(pk=first["id"]).decision == "withdrawn"
    assert ProgressUpdate.objects.filter(task=planned, decision="pending").count() == 1
    assert fp.post(f"/api/progress/requests/{second.json()['id']}/withdraw/").status_code == 200
    assert not ProgressUpdate.objects.filter(task=planned, decision="pending").exists()
    assert len(fp.get(f"/api/progress/{planned.id}/history/").json()) == 2


def test_who_may_ask_and_decide(client_for, planned):
    body = {"progress": "in_progress", "progress_percent": 10, "actual_start": str(timezone.localdate())}
    assert _ask(client_for("hcm.team"), planned, **body).status_code in (403, 404)  # another group
    assert _ask(client_for("tmo.officer"), planned, **body).status_code == 403  # the TMO decides, does not ask
    req = _ask(client_for("ict.team"), planned, **body).json()
    r = client_for("ict.team").post(
        f"/api/progress/requests/{req['id']}/decide/", {"decision": "approved"}, format="json"
    )
    assert r.status_code == 403
    draft = Task.objects.filter(work_group__code="ICT").exclude(status="in_master_plan").first()
    assert _ask(client_for("ict.team"), draft, **body).status_code == 400  # not in the plan


# ---- 1.43: progress by activity ------------------------------------------------------------------------
@pytest.fixture
def with_acts(seeded):
    t = Task.objects.get(code="ICT-T003")
    assert t.status == "in_master_plan" and t.activities.count() >= 2
    return t


def test_activities_drive_the_task_and_the_tmo_approves(client_for, with_acts):
    from apps.register.models import Activity
    from apps.register.progress import weight

    fp, tmo = client_for("ict.team"), client_for("tmo.officer")
    acts = list(with_acts.activities.order_by("order"))
    a1, a2 = acts[0], acts[1]
    start = timezone.localdate() - timedelta(days=10)
    body = {"note": "Design done, build started", "activities": [
        {"activity": a1.id, "progress": "completed", "progress_percent": 100, "actual_start": str(start),
         "actual_finish": str(start + timedelta(days=5))},
        {"activity": a2.id, "progress": "in_progress", "progress_percent": 40, "actual_start": str(start)},
    ]}  # fmt: skip
    # Task-level values are ignored for a task with activities: it is worked out from them.
    r = fp.post(f"/api/progress/{with_acts.id}/request/", {**body, "progress": "completed", "progress_percent": 100},
                format="json")  # fmt: skip
    assert r.status_code == 201, r.content
    req = r.json()
    weights = {a.id: weight(a) for a in acts}
    expected = round((100 * weights[a1.id] + 40 * weights[a2.id]) / sum(weights.values()))
    assert req["progress"] == "in_progress" and req["progress_percent"] == expected
    assert req["actual_start"] == str(start) and len(req["activities"]) == 2
    assert req["activities"][0]["before"]["progress"] == "not_started"
    a1.refresh_from_db()
    assert a1.progress == "not_started"  # nothing shows before the TMO approves
    # The activity API does not take progress directly.
    admin = client_for("admin")
    admin.patch(f"/api/activities/{a1.id}/", {"progress": "completed", "progress_percent": 100}, format="json")
    a1.refresh_from_db()
    assert a1.progress == "not_started"
    r = tmo.post(f"/api/progress/requests/{req['id']}/decide/", {"decision": "approved"}, format="json")
    assert r.status_code == 200, r.content
    a1.refresh_from_db()
    with_acts.refresh_from_db()
    assert (a1.progress, a1.progress_percent) == ("completed", 100)
    assert Activity.objects.get(pk=a2.pk).progress_percent == 40
    assert (with_acts.progress, with_acts.progress_percent) == ("in_progress", expected)
    row = next(x for x in fp.get("/api/progress/").json()["tasks"] if x["id"] == with_acts.id)
    assert row["progress_percent"] == expected and row["pending"] is None
    hist = fp.get(f"/api/progress/{with_acts.id}/history/").json()
    assert hist[0]["decision"] == "approved" and len(hist[0]["activities"]) == 2


def test_all_activities_completed_completes_the_task(client_for, with_acts):
    fp, tmo = client_for("ict.team"), client_for("tmo.officer")
    start = timezone.localdate() - timedelta(days=20)
    rows = [{"activity": a.id, "progress": "completed", "progress_percent": 100, "actual_start": str(start),
             "actual_finish": str(start + timedelta(days=i + 1))}
            for i, a in enumerate(with_acts.activities.order_by("order"))]  # fmt: skip
    r = client_for("ict.team").post(f"/api/progress/{with_acts.id}/request/", {"activities": rows}, format="json")
    assert r.status_code == 201 and r.json()["progress"] == "completed" and r.json()["progress_percent"] == 100
    tmo.post(f"/api/progress/requests/{r.json()['id']}/decide/", {"decision": "approved"}, format="json")
    with_acts.refresh_from_db()
    assert with_acts.progress == "completed" and with_acts.actual_finish == start + timedelta(days=len(rows))
    assert fp is not None


def test_activity_rows_are_checked(client_for, with_acts):
    fp = client_for("ict.team")
    a = with_acts.activities.first()
    other = Task.objects.get(code="ICT-T006").activities.first()
    url = f"/api/progress/{with_acts.id}/request/"
    r = fp.post(url, {"activities": [{"activity": a.id, "progress": "in_progress", "progress_percent": 20}]},
                format="json")  # fmt: skip
    assert r.status_code == 400 and "actual_start" in str(r.content)
    r = fp.post(url, {"activities": [{"activity": other.id, "progress": "not_started", "progress_percent": 0}]},
                format="json")  # fmt: skip
    assert r.status_code == 400 and "activity of this task" in str(r.content)
    r = fp.post(url, {"activities": []}, format="json")
    assert r.status_code == 400 and "Nothing changes" in str(r.content)


# ---- 1.44: configurable Activity / Task statuses ---------------------------------------------------------
def _status(value):
    from apps.masterdata.models import LookupValue

    return LookupValue.objects.get(list_key="progress_status", value=value)


def test_standard_statuses_exist_with_their_phases(client_for):
    rows = client_for("tmo.officer").get("/api/lookups/?list_key=progress_status").json()
    by = {r["value"]: r for r in rows}
    assert {"Not started", "In progress", "At risk", "Delayed", "On hold", "Blocked", "Completed"} <= set(by)
    assert by["Blocked"]["phase"] == "in_progress" and by["Blocked"]["needs_reason"] is True
    assert by["Completed"]["is_core"] is True and by["Delayed"]["is_core"] is False


def test_a_status_that_needs_a_reason_needs_a_note_and_the_task_shows_the_most_serious(client_for, with_acts):
    fp, tmo = client_for("ict.team"), client_for("tmo.officer")
    acts = list(with_acts.activities.order_by("order"))
    start = str(timezone.localdate() - timedelta(days=5))
    body = {"activities": [
        {"activity": acts[0].id, "status": _status("In progress").id, "progress_percent": 30, "actual_start": start},
        {"activity": acts[1].id, "status": _status("Blocked").id, "progress_percent": 10, "actual_start": start},
    ]}  # fmt: skip
    url = f"/api/progress/{with_acts.id}/request/"
    r = fp.post(url, body, format="json")
    assert r.status_code == 400 and "Blocked" in str(r.json()["note"])
    r = fp.post(url, {**body, "note": "Waiting for the vendor's licence"}, format="json")
    assert r.status_code == 201, r.content
    assert r.json()["status_label"] == "Blocked" and r.json()["progress"] == "in_progress"
    tmo.post(f"/api/progress/requests/{r.json()['id']}/decide/", {"decision": "approved"}, format="json")
    with_acts.refresh_from_db()
    assert with_acts.progress_status.value == "Blocked"
    a = client_for("ict.team").get(f"/api/activities/?task={with_acts.id}").json()[1]
    assert a["status_label"] == "Blocked"


def test_statuses_are_configurable_with_rules(client_for):
    admin = client_for("admin")
    r = admin.post("/api/lookups/", {"list_key": "progress_status", "value": "Waiting for approval",
                                     "phase": "in_progress", "needs_reason": True}, format="json")  # fmt: skip
    assert r.status_code == 201, r.content
    assert admin.post("/api/lookups/", {"list_key": "progress_status", "value": "No phase"},
                      format="json").status_code == 400  # fmt: skip
    core = _status("Completed")
    assert admin.patch(f"/api/lookups/{core.id}/", {"phase": "in_progress"}, format="json").status_code == 400
    assert admin.delete(f"/api/lookups/{core.id}/").status_code == 409
    assert admin.patch(f"/api/lookups/{core.id}/", {"value": "Done"}, format="json").status_code == 200


def test_unknown_status_and_far_dates_are_refused(client_for, with_acts):
    fp = client_for("ict.team")
    a = with_acts.activities.first()
    url = f"/api/progress/{with_acts.id}/request/"
    r = fp.post(url, {"activities": [{"activity": a.id, "status": 999999, "progress_percent": 5}]}, format="json")
    assert r.status_code == 400 and str(a.id) in r.json()["activity_errors"]
    old = str(a.start_date - timedelta(days=400))
    r = fp.post(url, {"activities": [{"activity": a.id, "status": _status("In progress").id, "progress_percent": 5,
                                      "actual_start": old}]}, format="json")  # fmt: skip
    assert r.status_code == 400 and "more than a year" in str(r.content)


# ---- 1.49: planned against actual, weighted by duration ---------------------------------------------------
@pytest.mark.django_db
def test_weights_follow_duration_not_count():
    from datetime import date

    from apps.register.progress import rollup, weight

    class A:
        def __init__(self, s, f):
            self.start_date, self.finish_date = s, f

    short, long = A(date(2026, 1, 4), date(2026, 1, 5)), A(date(2026, 1, 4), date(2026, 2, 26))  # 2 vs 40 working days
    assert weight(short) == 2 and weight(long) == 40
    v = lambda pct: {"progress": "in_progress", "progress_status": None, "progress_percent": pct,  # noqa: E731
                     "actual_start": date(2026, 1, 4), "actual_finish": None}  # fmt: skip
    # The short one finished-ish (90%), the long one barely started (10%): by count 50%, by duration ~14%.
    assert rollup([(v(90), weight(short)), (v(10), weight(long))], known={})["progress_percent"] == 14


def test_planned_percent_and_schedule():
    from datetime import date

    from apps.register.progress import planned_percent_of, schedule

    s, f = date(2026, 3, 1), date(2026, 3, 31)
    assert planned_percent_of(s, f, date(2026, 2, 1)) == 0
    assert planned_percent_of(s, f, date(2026, 4, 2)) == 100
    assert 40 <= planned_percent_of(s, f, date(2026, 3, 15)) <= 55
    assert planned_percent_of(None, f, date(2026, 3, 15)) is None
    assert schedule(50, 52, "in_progress") == "green"
    assert schedule(40, 52, "in_progress") == "amber"
    assert schedule(20, 52, "in_progress") == "red"
    assert schedule(100, 100, "completed") == "green"
    assert schedule(10, None, "in_progress") == ""


def test_board_shows_planned_against_actual_weighted(client_for, with_acts):
    data = client_for("tmo.officer").get("/api/progress/").json()
    row = next(r for r in data["tasks"] if r["id"] == with_acts.id)
    assert {"planned_percent", "variance", "schedule", "weight"} <= set(row)
    assert row["weight"] >= 1
    s = data["summary"]
    assert s["on_track"] + s["watch"] + s["behind"] <= s["total"]
    total = sum(r["weight"] for r in data["tasks"])
    expected = round(sum(r["progress_percent"] * r["weight"] for r in data["tasks"]) / total, 1)
    assert s["average_percent"] == expected
