"""Work Map (1.56): a group's own work and what the other groups ask of it, in one place."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.core.models import AuditLog
from apps.masterdata.models import GroupCapacity, LookupValue, WorkGroup
from apps.register.models import Task, TaskPartner

URL = "/api/work-map/"


def lk(key, value):
    return LookupValue.objects.get(list_key=key, value=value)


@pytest.fixture
def world(client_for):
    """An ICT task asking HCM for something, with nothing recorded on HCM's side."""
    ict, hcm = WorkGroup.objects.get(code="ICT"), WorkGroup.objects.get(code="HCM")
    ask = Task.objects.create(work_group=ict, title="New service desk", priority="high", planned_start=date(2027, 3, 1),
                              planned_finish=date(2027, 4, 30), owner_role=lk("owner_role", "Direct"))  # fmt: skip
    row = TaskPartner.objects.create(task=ask, work_group=hcm, role=lk("partner_role", "Support"), need="Shift rota",
                                     needed_when=lk("needed", "During execution"))  # fmt: skip
    return {"for": client_for, "ict": ict, "hcm": hcm, "ask": ask, "row": row, "leader": client_for("rakan.alauni")}


def get(client, group):
    r = client.get(f"{URL}?work_group={group.id}")
    assert r.status_code == 200, r.content
    return r.json()


def item(data, key):
    return next((i for i in data["items"] if i["key"] == key), None)


def test_own_work_and_requests_are_shown_together(world):
    data = get(world["leader"], world["hcm"])
    own = {i["code"] for i in data["items"] if i["kind"] == "task"}
    assert own == set(
        Task.objects.filter(work_group=world["hcm"]).exclude(progress="completed").values_list("code", flat=True)
    )
    ask = item(data, f"link-{world['row'].id}")
    assert (ask["stage"], ask["source"], ask["from_group"], ask["priority"]) == ("decide", "request", "ICT", "high")
    assert (ask["start"], ask["finish"], ask["what"]) == ("2027-03-01", "2027-04-30", "Shift rota")
    assert not ask["dates_assumed"] and not ask["own_dates"]
    assert ask["can_decide"] and data["can_plan"]
    # Work only: nothing about people or capacity (1.56).
    assert set(data) == {"group", "can_plan", "items"}
    assert not {"people", "members", "capacity"} & set(ask)


def test_work_needed_before_start_ends_the_day_before(world):
    TaskPartner.objects.filter(pk=world["row"].pk).update(needed_when=lk("needed", "Before start"))
    ask = item(get(world["leader"], world["hcm"]), f"link-{world['row'].id}")
    assert (ask["start"], ask["finish"], ask["dates_assumed"]) == ("2027-02-01", "2027-02-28", True)


def test_an_approved_request_becomes_our_task_and_counts_once(world):
    leader, row = world["leader"], world["row"]
    body = {"id": row.id, "start": "2027-03-07", "finish": "2027-03-25"}
    assert leader.post(f"{URL}dates/", body, format="json").status_code == 200
    ask = item(get(leader, world["hcm"]), f"link-{row.id}")
    assert (ask["start"], ask["finish"], ask["own_dates"]) == ("2027-03-07", "2027-03-25", True)

    made = leader.post(f"/api/partners/{row.id}/review/", {"decision": "approved"}, format="json").json()
    task = Task.objects.get(code=made["created_task"]["code"])
    assert (task.planned_start, task.planned_finish) == (date(2027, 3, 7), date(2027, 3, 25))  # the plan carries over
    data = get(leader, world["hcm"])
    assert item(data, f"link-{row.id}") is None
    ours = item(data, f"task-{task.id}")
    assert (ours["source"], ours["from_group"], ours["stage"]) == ("request", "ICT", "committed")
    assert ours["asked_by"][0]["code"] == world["ask"].code
    # The asking group's own task is not turned into a request by the new task pointing back at it.
    theirs = get(world["for"]("shadi.alghanim"), world["ict"])
    mine = item(theirs, f"task-{world['ask'].id}")
    assert mine["source"] == "own" and mine["asked_by"] == []


def test_a_request_for_a_task_we_already_have_adds_no_work(world):
    ours = Task.objects.filter(work_group=world["hcm"]).first()
    TaskPartner.objects.filter(pk=world["row"].pk).update(their_task=ours, their_task_ref=ours.code)
    data = get(world["leader"], world["hcm"])
    assert item(data, f"link-{world['row'].id}")["covered_by"]["code"] == ours.code
    assert world["ask"].code in {a["code"] for a in item(data, f"task-{ours.id}")["asked_by"]}


def test_reject_with_the_date_we_can_do_it_and_ask_again_with_new_dates(world):
    leader, row, ask = world["leader"], world["row"], world["ask"]
    url = f"/api/partners/{row.id}/review/"
    past = (timezone.localdate() - timedelta(days=1)).isoformat()
    body = {"decision": "rejected", "note": "No capacity in March", "proposed_date": past}
    assert leader.post(url, body, format="json").status_code == 400
    r = leader.post(url, body | {"proposed_date": "2027-05-02"}, format="json")
    assert r.status_code == 200 and r.json()["review_date"] == "2027-05-02"
    declined = item(get(leader, world["hcm"]), f"link-{row.id}")
    assert (declined["stage"], declined["proposed_date"]) == ("declined", "2027-05-02")

    team = world["for"]("ict.team")
    detail = team.get(f"/api/tasks/{ask.id}/").json()
    assert "from 2027-05-02" in str(detail)
    note = [i["note"] for i in team.get("/api/notifications/").json()["items"] if i["kind"] == "link_rejected"
            and i["task"]["id"] == ask.id]  # fmt: skip
    assert note == ["No capacity in March. They can do it from 02-May-2027."]
    # Another change leaves the final decision; new dates are a new request.
    assert team.patch(f"/api/tasks/{ask.id}/", {"title": "New service desk v2"}, format="json").status_code == 200
    row = TaskPartner.objects.get(task=ask)
    assert row.review == "rejected"
    dates = {"planned_start": "2027-05-02", "planned_finish": "2027-06-30"}
    assert team.patch(f"/api/tasks/{ask.id}/", dates, format="json").status_code == 200
    row.refresh_from_db()
    assert (row.review, row.review_note, row.review_date) == ("pending", "", None)


def test_a_rejection_without_a_date_stays_final_when_dates_change(world):
    leader, row = world["leader"], world["row"]
    leader.post(f"/api/partners/{row.id}/review/", {"decision": "rejected", "note": "Not ours"}, format="json")
    world["for"]("ict.team").patch(f"/api/tasks/{world['ask'].id}/", {"planned_start": "2027-03-07"}, format="json")
    row.refresh_from_db()
    assert row.review == "rejected"


def test_our_dates_stay_when_the_asking_group_saves_its_task(world):
    row, ask = world["row"], world["ask"]
    TaskPartner.objects.filter(pk=row.pk).update(plan_start=date(2027, 3, 7), plan_finish=date(2027, 3, 25))
    partners = [{"work_group": world["hcm"].id, "role": row.role_id, "need": "Shift rota and names",
                 "needed_when": row.needed_when_id, "their_task_ref": ""}]  # fmt: skip
    r = world["for"]("ict.team").patch(f"/api/tasks/{ask.id}/", {"partners": partners}, format="json")
    assert r.status_code == 200, r.content
    assert "plan_start" not in str(r.json())  # the partner group's planning is its own
    assert TaskPartner.objects.get(task=ask).plan_start == date(2027, 3, 7)


def test_who_sees_and_who_plans(world):
    hcm, row = world["hcm"], world["row"]
    dates = {"id": row.id, "start": "2027-03-07", "finish": "2027-03-25"}
    # Another group: neither the page nor the dates.
    other = world["for"]("ict.team")
    assert other.get(f"{URL}?work_group={hcm.id}").status_code == 404
    assert other.post(f"{URL}dates/", dates, format="json").status_code == 404
    # The Focal Point plans; does not decide.
    focal = world["for"]("hcm.team")
    data = get(focal, hcm)
    assert data["can_plan"] and not item(data, f"link-{row.id}")["can_decide"]
    assert focal.post(f"{URL}dates/", dates, format="json").status_code == 200
    log = AuditLog.objects.filter(entity="Work Map").get()
    assert log.work_group == "HCM" and log.changes["Our start"] == [None, "2027-03-07"]
    # The TMO and viewers read every group; members read theirs.
    for name in ("tmo.officer", "committee.viewer", "hcm.member"):
        c = world["for"](name)
        assert not get(c, hcm)["can_plan"]
        assert c.post(f"{URL}dates/", dates, format="json").status_code == 404
    assert focal.get(URL).status_code == 400
    assert focal.get(f"{URL}?work_group=99999").status_code == 404


def test_our_dates_are_checked_and_can_be_given_back(world):
    leader, row = world["leader"], world["row"]
    for bad in ({"start": "2027-03-01", "finish": None}, {"start": "2027-03-09", "finish": "2027-03-01"}, {}):
        assert leader.post(f"{URL}dates/", {"id": row.id} | bad, format="json").status_code == 400
    TaskPartner.objects.filter(pk=row.pk).update(plan_start=date(2027, 3, 7), plan_finish=date(2027, 3, 25))
    empty = {"id": row.id, "start": None, "finish": None}
    assert leader.post(f"{URL}dates/", empty, format="json").status_code == 200
    ask = item(get(leader, world["hcm"]), f"link-{row.id}")
    assert (ask["start"], ask["own_dates"]) == ("2027-03-01", False)


def test_a_backup_taken_on_1_55_still_restores(world):
    """It holds the capacity table of that version, no longer used."""
    import json

    from apps.backup.services import build_backup, inspect_backup

    GroupCapacity.objects.create(work_group=world["hcm"], people="4")
    found = inspect_backup(json.dumps(build_backup()).encode())
    assert found.counts["masterdata.groupcapacity"] == 1
