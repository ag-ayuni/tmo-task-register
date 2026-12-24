"""v1.50: tasks created from approved links, tasks the TMO adds straight into the Master Plan, additional fields."""

from datetime import timedelta

import pytest

from apps.core.models import AuditLog
from apps.masterdata.models import Direction, LookupValue, WorkGroup
from apps.register.models import Task, TaskExtraField, TaskPartner
from apps.register.serializers import partner_agreed

pytestmark = pytest.mark.django_db


def _open_link(code="ICT-T041", group="HCM", when="During execution"):
    """A partner row with no task of the partner group yet, waiting for its leader."""
    row = TaskPartner.objects.select_related("task").get(task__code=code, work_group__code=group)
    row.their_task_ref, row.their_task, row.review = "", None, "pending"
    row.needed_when = LookupValue.objects.get(list_key="needed", value=when)
    row.save()
    return row


def _review(client, row, decision="approved", **extra):
    return client.post(f"/api/partners/{row.id}/review/", {"decision": decision, **extra}, format="json")


# ---- 1. approved link → the partner group's Draft task ---------------------------------------------------
def test_approving_a_link_without_their_task_creates_a_linked_draft(client_for):
    row = _open_link(when="During execution")
    source = row.task
    before = Task.objects.filter(work_group__code="HCM").count()

    r = _review(client_for("rakan.alauni"), row)
    assert r.status_code == 200, r.content
    created = r.json()["created_task"]
    assert created["work_group_code"] == "HCM" and created["code"].startswith("HCM-T")
    assert Task.objects.filter(work_group__code="HCM").count() == before + 1

    new = Task.objects.get(code=created["code"])
    assert new.status == "draft" and new.title == source.title and new.priority == source.priority
    assert new.created_from_id == source.id and not new.added_by_tmo
    assert (new.planned_start, new.planned_finish) == (source.planned_start, source.planned_finish)
    assert source.code in new.description and (row.need in new.description if row.need else True)
    assert new.owner_role is not None and new.owner_role.value == row.role.value

    row.refresh_from_db()
    assert row.their_task_id == new.id and row.their_task_ref == new.code and row.review == "approved"
    back = new.partners.get()
    assert back.work_group_id == source.work_group_id and back.their_task_id == source.id
    assert back.review == "approved"
    assert partner_agreed(row) and partner_agreed(back)
    assert r.json()["their_task_ref"] == new.code

    # The partner group sees and completes it; the requesting group sees the link agreed.
    hcm = client_for("hcm.team").get(f"/api/tasks/{new.id}/").json()
    assert hcm["access"]["can_edit"] and hcm["created_from_info"]["code"] == source.code
    assert AuditLog.objects.filter(summary__contains=f"{new.code} added as Draft").exists()


def test_before_start_finishes_the_day_before_the_requesting_task_starts(client_for):
    row = _open_link(when="Before start")
    created = _review(client_for("rakan.alauni"), row).json()["created_task"]
    new = Task.objects.get(code=created["code"])
    assert new.planned_start is None
    assert new.planned_finish == row.task.planned_start - timedelta(days=1)


def test_no_task_is_created_when_their_task_is_named_or_the_answer_is_not_approval(client_for):
    hcm_leader = client_for("rakan.alauni")
    row = _open_link()
    count = Task.objects.count()
    assert "created_task" not in _review(hcm_leader, row, "clarification", note="Which output?").json()
    assert "created_task" not in _review(hcm_leader, row, "rejected", note="Not ours").json()
    assert Task.objects.count() == count
    # 1.53: a rejection is final; the requester changing the link makes it a new request.
    TaskPartner.objects.filter(pk=row.pk).update(review="pending")

    named = TaskPartner.objects.exclude(their_task=None).filter(work_group__code="HCM").first()
    named.review = "pending"
    named.save()
    assert "created_task" not in _review(hcm_leader, named).json()
    assert Task.objects.count() == count

    # Approved on the new request: created once; approving again is refused (final, 1.53), no second task.
    first = _review(hcm_leader, row).json()["created_task"]
    assert _review(hcm_leader, row).status_code == 400
    assert Task.objects.count() == count + 1 and Task.objects.filter(code=first["code"]).exists()


def test_a_task_can_be_submitted_with_their_task_left_for_the_approval(client_for):
    team = client_for("ict.team")
    task = Task.objects.filter(work_group__code="ICT", status__in=["draft", "needs_completion"]).first()
    body = team.get(f"/api/tasks/{task.id}/").json()
    hcm = WorkGroup.objects.get(code="HCM")
    partners = [p for p in body["partners"] if p["work_group"] != hcm.id][:1]
    partners = [{k: p[k] for k in ("work_group", "role", "need", "needed_when", "their_task_ref")} for p in partners]
    partners.append(
        {
            "work_group": hcm.id,
            "role": LookupValue.objects.get(list_key="partner_role", value="Support").id,
            "need": "Job descriptions",
            "needed_when": LookupValue.objects.get(list_key="needed", value="Before start").id,
            "their_task_ref": "",
        }
    )
    assert team.patch(f"/api/tasks/{task.id}/", {"partners": partners}, format="json").status_code == 200
    checks = team.get(f"/api/tasks/{task.id}/").json()["checks"]
    assert not any("Their task" in c["message"] for c in checks)
    r = team.post(f"/api/tasks/{task.id}/transition/", {"status": "ready"}, format="json")
    assert r.status_code == 200 or "Their task" not in str(r.content), r.content


# ---- 2. the TMO adds a task straight into the Master Plan ------------------------------------------------
def _complete_task(group="ICT", **extra):
    wg = WorkGroup.objects.get(code=group)
    return {
        "work_group": wg.id,
        "title": "Data centre move readiness review",
        "description": "Added by the TMO after the steering committee.",
        "priority": "high",
        "direction": Direction.objects.filter(work_group=wg).first().id,
        "workstream": LookupValue.objects.filter(list_key="workstream").first().id,
        "owner_role": LookupValue.objects.get(list_key="owner_role", semantic="direct").id,
        "planned_start": "2027-02-01",
        "planned_finish": "2027-03-31",
        "partners": [],
        "status": "in_master_plan",
        **extra,
    }


def test_the_tmo_adds_a_task_straight_into_the_master_plan(client_for):
    tmo = client_for("tmo.officer")
    r = tmo.post("/api/tasks/", _complete_task(), format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["status"] == "in_master_plan" and body["added_by_tmo"] and body["code"].startswith("ICT-T")
    task = Task.objects.get(pk=body["id"])
    assert task.approval == "approved" and task.approval_by.username == "tmo.officer" and task.tmo_at
    assert body["id"] in [t["id"] for t in tmo.get("/api/tasks/master-plan/").json()]
    assert AuditLog.objects.filter(summary=f"{task.code} added directly to the Master Plan by the TMO").exists()
    flow = tmo.get(f"/api/tasks/{task.id}/workflow/").json()["events"]
    assert [e["kind"] for e in flow] == ["added_by_tmo"] and flow[0]["role"] == "TMO"

    # The TMO keeps editing it until work starts; the group cannot (it is in the plan).
    assert body["access"]["can_edit"]
    renamed = tmo.patch(f"/api/tasks/{task.id}/", {"title": "Data centre move: readiness"}, format="json")
    assert renamed.status_code == 200
    assert client_for("ict.team").patch(f"/api/tasks/{task.id}/", {"title": "x y z"}, format="json").status_code == 403
    task.progress = "in_progress"
    task.save(update_fields=["progress"])
    assert tmo.patch(f"/api/tasks/{task.id}/", {"title": "Changed again"}, format="json").status_code == 403


def test_the_tmo_cannot_add_an_incomplete_task_or_a_draft(client_for):
    tmo = client_for("tmo.officer")
    count = Task.objects.count()
    r = tmo.post("/api/tasks/", _complete_task(direction=None, planned_finish=None), format="json")
    assert r.status_code == 400 and "Complete the task" in str(r.json()), r.content
    assert Task.objects.count() == count
    assert tmo.post("/api/tasks/", _complete_task(status="draft"), format="json").status_code == 403
    assert Task.objects.count() == count


def test_groups_still_go_through_the_cycle(client_for):
    team = client_for("ict.team")
    r = team.post("/api/tasks/", _complete_task(), format="json")
    assert r.status_code in (400, 403)
    assert not Task.objects.filter(title="Data centre move readiness review").exists()


def test_a_tmo_task_with_a_partner_gets_the_partner_task_on_approval(client_for):
    hcm = WorkGroup.objects.get(code="HCM")
    partner = {
        "work_group": hcm.id,
        "role": LookupValue.objects.get(list_key="partner_role", value="Enable").id,
        "need": "Staffing plan",
        "needed_when": LookupValue.objects.get(list_key="needed", value="During execution").id,
        "their_task_ref": "",
    }
    r = client_for("tmo.officer").post("/api/tasks/", _complete_task(partners=[partner]), format="json")
    assert r.status_code == 201, r.content
    row = TaskPartner.objects.get(task_id=r.json()["id"])
    assert row.review == "pending"
    created = _review(client_for("rakan.alauni"), row).json()["created_task"]
    new = Task.objects.get(code=created["code"])
    assert new.owner_role.semantic == "enable" and new.planned_finish.isoformat() == "2027-03-31"


# ---- 3. additional fields -------------------------------------------------------------------------------
def test_the_tmo_keeps_additional_fields_on_any_task(client_for):
    tmo = client_for("tmo.officer")
    task = Task.objects.filter(status="in_master_plan").first()
    url = f"/api/tasks/{task.id}/extra-fields/"
    assert tmo.get(url).json() == {"fields": [], "names": []}
    fields = [{"name": "Contract  ref", "value": " PO-4471 "}, {"name": "Board item", "value": ""}]
    r = tmo.put(url, {"fields": fields}, format="json")
    assert r.status_code == 200, r.content
    assert r.json()["fields"] == [{"name": "Contract ref", "value": "PO-4471"}, {"name": "Board item", "value": ""}]
    other = Task.objects.exclude(pk=task.pk).first()
    names = tmo.get(f"/api/tasks/{other.id}/extra-fields/").json()["names"]
    assert names == ["Board item", "Contract ref"]
    assert AuditLog.objects.filter(entity="Additional fields").exists()

    twice = [{"name": "A", "value": "1"}, {"name": "a", "value": "2"}]
    assert tmo.put(url, {"fields": twice}, format="json").status_code == 400
    assert tmo.put(url, {"fields": [{"name": " ", "value": "1"}]}, format="json").status_code == 400
    # 1.50.1: up to 10 fields per task.
    ten = [{"name": f"Field {n}", "value": str(n)} for n in range(1, 11)]
    assert tmo.put(url, {"fields": [*ten, {"name": "Field 11", "value": "11"}]}, format="json").status_code == 400
    assert TaskExtraField.objects.filter(task=task).count() == 2

    assert tmo.get(f"/api/tasks/{task.id}/").json()["access"]["can_extra_fields"]
    assert len(tmo.put(url, {"fields": ten}, format="json").json()["fields"]) == 10
    assert tmo.put(url, {"fields": []}, format="json").json()["fields"] == []


@pytest.mark.parametrize("username", ["ict.team", "shadi.alghanim", "committee.viewer"])
def test_others_do_not_see_additional_fields(client_for, username):
    task = Task.objects.filter(work_group__code="ICT").first()
    TaskExtraField.objects.create(task=task, name="Budget line", value="CAPEX-12")
    c = client_for(username)
    assert c.get(f"/api/tasks/{task.id}/extra-fields/").status_code in (403, 404)
    assert c.put(f"/api/tasks/{task.id}/extra-fields/", {"fields": []}, format="json").status_code in (403, 404)
    detail = c.get(f"/api/tasks/{task.id}/")
    if detail.status_code == 200:
        assert not detail.json()["access"].get("can_extra_fields")
        assert "CAPEX-12" not in detail.content.decode()
    assert TaskExtraField.objects.filter(task=task).count() == 1


def test_backup_keeps_the_new_data(client_for):
    from apps.backup import services

    task = Task.objects.filter(status="in_master_plan").first()
    TaskExtraField.objects.create(task=task, name="Board item", value="BI-7")
    Task.objects.filter(pk=task.pk).update(added_by_tmo=True)
    doc = services.build_backup()
    assert doc["schema_version"] == 16
    labels = {item["model"] for item in doc["data"]}
    assert "register.taskextrafield" in labels
    row = next(i for i in doc["data"] if i["model"] == "register.task" and i["pk"] == task.pk)
    assert row["fields"]["added_by_tmo"] is True


# ---- 4. search the plan and the tracker on additional fields (1.50.2) ------------------------------------
def test_plan_and_tracker_rows_carry_additional_fields_for_the_tmo_only(client_for):
    task = Task.objects.filter(status="in_master_plan").first()
    TaskExtraField.objects.create(task=task, order=1, name="Board item", value="BI-7")
    TaskExtraField.objects.create(task=task, order=2, name="Contract ref", value="PO-4471")

    def row_of(rows):
        return next(r for r in rows if r["id"] == task.id)

    for username in ("tmo.officer",):
        c = client_for(username)
        expected = [{"name": "Board item", "value": "BI-7"}, {"name": "Contract ref", "value": "PO-4471"}]
        assert row_of(c.get("/api/tasks/master-plan/").json())["extra_fields"] == expected
        assert row_of(c.get("/api/tasks/timeline/").json())["extra_fields"] == expected
        assert row_of(c.get("/api/progress/").json()["tasks"])["extra_fields"] == expected
        others = [r for r in c.get("/api/progress/").json()["tasks"] if r["id"] != task.id]
        assert all(r["extra_fields"] == [] for r in others)

    viewer = client_for("committee.viewer").get("/api/tasks/master-plan/")
    assert viewer.status_code == 200 and "extra_fields" not in row_of(viewer.json())
    team = client_for("ict.team").get("/api/progress/").json()["tasks"]
    assert all("extra_fields" not in r for r in team) and "BI-7" not in str(team)


# ---- 5. additional fields given with the task the TMO adds (1.50.3) -------------------------------------
def test_the_tmo_gives_additional_fields_with_a_new_plan_task(client_for):
    tmo = client_for("tmo.officer")
    fields = [{"name": "Board item", "value": " BI-9 "}, {"name": "Contract  ref", "value": ""}]
    r = tmo.post("/api/tasks/", _complete_task(extra_fields=fields), format="json")
    assert r.status_code == 201, r.content
    assert "extra_fields" not in r.json()  # written only; read on the tab
    task = Task.objects.get(pk=r.json()["id"])
    assert list(task.extra_fields.values_list("order", "name", "value")) == [
        (1, "Board item", "BI-9"),
        (2, "Contract ref", ""),
    ]
    assert AuditLog.objects.filter(entity="Additional fields", summary__startswith=f"{task.code} additional").exists()
    assert tmo.get("/api/tasks/extra-field-names/").json() == {"names": ["Board item", "Contract ref"]}

    # The live check takes them without complaint; duplicates and more than 10 are refused, nothing saved.
    check = tmo.post("/api/tasks/check-draft/", _complete_task(extra_fields=fields), format="json")
    assert check.status_code == 200, check.content
    count = Task.objects.count()
    twice = [{"name": "A", "value": "1"}, {"name": "a", "value": "2"}]
    assert tmo.post("/api/tasks/", _complete_task(extra_fields=twice), format="json").status_code == 400
    eleven = [{"name": f"F{n}", "value": ""} for n in range(11)]
    assert tmo.post("/api/tasks/", _complete_task(extra_fields=eleven), format="json").status_code == 400
    # An incomplete task is refused with its fields: nothing is left behind.
    bad = tmo.post("/api/tasks/", _complete_task(direction=None, extra_fields=fields), format="json")
    assert bad.status_code == 400 and Task.objects.count() == count
    assert TaskExtraField.objects.filter(task__title="Data centre move readiness review").count() == 2


def test_others_cannot_give_additional_fields(client_for):
    team = client_for("ict.team")
    body = {**_complete_task(status="draft"), "extra_fields": [{"name": "X", "value": "1"}]}
    r = team.post("/api/tasks/", body, format="json")
    assert r.status_code == 400 and "private to the TMO and administrators" in str(r.json())
    assert team.get("/api/tasks/extra-field-names/").status_code == 403


# ---- 6. progress of tasks the TMO added: waits for the TMO like every task (1.51; 1.50.4's switch removed) ----
def _ask_progress(client, task, **body):
    return client.post(f"/api/progress/{task.id}/request/", body, format="json")


def test_progress_of_a_tmo_added_task_waits_for_the_tmo(client_for):
    from django.utils import timezone

    from apps.register.models import ProgressUpdate

    r = client_for("tmo.officer").post("/api/tasks/", _complete_task(), format="json")
    task = Task.objects.get(pk=r.json()["id"])
    fp = client_for("ict.team")
    today = str(timezone.localdate())
    r = _ask_progress(fp, task, progress="in_progress", progress_percent=25, actual_start=today, note="Started")
    assert r.status_code == 201, r.content
    assert r.json()["decision"] == "pending" and "applied" not in r.json()
    task.refresh_from_db()
    assert task.progress_percent == 0
    u = ProgressUpdate.objects.get(task=task, decision="pending")
    assert client_for("tmo.officer").post(f"/api/progress/requests/{u.id}/decide/", {"decision": "approved"},
                                          format="json").status_code == 200  # fmt: skip
    task.refresh_from_db()
    assert (task.progress, task.progress_percent) == ("in_progress", 25)
    assert "progress_direct" not in fp.get(f"/api/tasks/{task.id}/").json()["access"]


def test_the_progress_switch_is_gone_from_system_settings(client_for):
    admin = client_for("admin")
    assert "tmo_added_progress_review" not in admin.get("/api/auth/settings/").json()


# ---- 7. additional fields: the TMO role and administrators (1.52: the admin sees everything) ------------
def test_additional_fields_are_the_tmos_and_the_administrators(client_for):
    task = Task.objects.filter(status="in_master_plan").first()
    tmo = client_for("tmo.officer")
    assert tmo.put(f"/api/tasks/{task.id}/extra-fields/", {"fields": [{"name": "Board item", "value": "BI-9"}]},
                   format="json").status_code == 200  # fmt: skip
    admin = client_for("admin")
    assert admin.get(f"/api/tasks/{task.id}/extra-fields/").json()["fields"][0]["value"] == "BI-9"
    assert admin.get(f"/api/tasks/{task.id}/").json()["access"]["can_extra_fields"]
    assert admin.get("/api/tasks/extra-field-names/").status_code == 200
    row = next(r for r in admin.get("/api/tasks/master-plan/").json() if r["id"] == task.id)
    assert row["extra_fields"][0]["name"] == "Board item"
    trail = admin.get("/api/audit/?page_size=100").json()["results"]
    assert any(e["entity"] == "Additional fields" for e in trail)
    two = [{"name": "Board item", "value": "BI-9"}, {"name": "Budget line", "value": "OPEX-12"}]
    assert admin.put(f"/api/tasks/{task.id}/extra-fields/", {"fields": two}, format="json").status_code == 200
    made = admin.post("/api/tasks/", _complete_task(title="x y z w", extra_fields=[{"name": "A", "value": "1"}]),
                      format="json")  # fmt: skip
    assert made.status_code == 201, made.content
    # Everyone else: nothing, not even a leader.
    for name in ("shadi.alghanim", "ict.team", "committee.viewer"):
        other = client_for(name)
        assert other.get(f"/api/tasks/{task.id}/extra-fields/").status_code in (403, 404)
        assert other.get("/api/tasks/extra-field-names/").status_code == 403
        trail = other.get("/api/audit/?page_size=100")
        if trail.status_code == 200:
            assert not any(e["entity"] == "Additional fields" for e in trail.json()["results"])


# ---- 8. every link needs its leader's approval, with "Their task" picked or empty (1.51) -------------------
def test_a_link_to_an_existing_task_needs_the_leaders_approval_too(client_for):
    team = client_for("ict.team")
    hcm, fin = WorkGroup.objects.get(code="HCM"), WorkGroup.objects.get(code="FIN")
    existing = Task.objects.filter(work_group=hcm).first()
    role = LookupValue.objects.get(list_key="partner_role", value="Support").id
    when = LookupValue.objects.get(list_key="needed", value="Before start").id
    partners = [
        {"work_group": hcm.id, "role": role, "need": "Job grades", "needed_when": when,
         "their_task_ref": existing.code},
        {"work_group": fin.id, "role": role, "need": "Budget line", "needed_when": when, "their_task_ref": ""},
    ]  # fmt: skip
    r = team.post("/api/tasks/", _complete_task(status="draft", partners=partners), format="json")
    assert r.status_code == 201, r.content
    task = Task.objects.get(pk=r.json()["id"])
    # Both requests go to the leaders at the first save, whether "Their task" was picked or not.
    rows = {p.work_group.code: p for p in task.partners.all()}
    assert rows["HCM"].review == rows["FIN"].review == "pending"
    hcm_desk = client_for("rakan.alauni").get("/api/tasks/governance/").json()["links"]
    mine = [x for x in hcm_desk if x["task_code"] == task.code]
    assert mine and mine[0]["review"] == "pending" and mine[0]["can_review"]
    # Not agreed before the approval, even when their task points back.
    TaskPartner.objects.update_or_create(
        task=existing,
        work_group=task.work_group,
        defaults={"slot": 19, "their_task_ref": task.code, "their_task": task, "review": "approved"},
    )
    assert not partner_agreed(rows["HCM"])

    # The leader and then the TMO: the TMO cannot include it while a link waits.
    Task.objects.filter(pk=task.pk).update(status="leader_approved", approval="approved")
    tmo = client_for("tmo.officer")
    r = tmo.post(f"/api/tasks/{task.id}/transition/", {"status": "in_master_plan"}, format="json")
    assert r.status_code == 400 and "HCM, FIN" in str(r.json()), r.content
    desk = tmo.get("/api/tmo-desk/").json()
    items = desk if isinstance(desk, list) else [x for v in desk.values() if isinstance(v, list) for x in v]
    found = [x for x in items if isinstance(x, dict) and x.get("id") == task.id]
    assert found and found[0]["links_waiting"] == ["HCM", "FIN"]

    assert client_for("rakan.alauni").post(f"/api/partners/{rows['HCM'].id}/review/", {"decision": "approved"},
                                           format="json").status_code == 200  # fmt: skip
    rows["HCM"].refresh_from_db()
    assert partner_agreed(rows["HCM"])
    r = tmo.post(f"/api/tasks/{task.id}/transition/", {"status": "in_master_plan"}, format="json")
    assert r.status_code == 400 and "FIN" in str(r.json()) and "HCM" not in str(r.json()["status"])

    from django.contrib.auth import get_user_model

    fin_leader = get_user_model().objects.get(username="hussam.eldien.salah")
    from rest_framework.test import APIClient

    c = APIClient()
    c.force_authenticate(fin_leader)
    assert c.post(f"/api/partners/{rows['FIN'].id}/review/", {"decision": "approved"}, format="json").status_code == 200
    r = tmo.post(f"/api/tasks/{task.id}/transition/", {"status": "in_master_plan"}, format="json")
    assert r.status_code == 200, r.content
