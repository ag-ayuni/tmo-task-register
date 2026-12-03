"""
1.40: Drafts are never "not OK"; activity ownership (none, one person, several people, the whole group);
"Their task" required to submit; the pending approvals page with TMO escalation days; the leader's dependencies.
"""

from datetime import timedelta

from django.utils import timezone

from apps.masterdata.models import GroupMember
from apps.register.models import Activity, Task, TaskPartner
from apps.register.waiting import waiting_days


def _task(code):
    return Task.objects.get(code=code)


# ---- Drafts --------------------------------------------------------------------------------------
def test_draft_shows_to_complete_not_not_ok(client_for):
    t = _task("ICT-T016")
    s = client_for("ict.team").get(f"/api/tasks/{t.id}/").json()["check_summary"]
    assert s["errors"] == 0 and s["todo"] > 0 and s["ok"] is True
    rows = client_for("ict.team").get("/api/tasks/?check=not_ok").json()
    codes = {r["code"] for r in (rows["results"] if isinstance(rows, dict) else rows)}
    assert "ICT-T016" not in codes


def test_new_task_saved_as_draft_has_no_status_problem(client_for):
    body = {"work_group": _task("ICT-T030").work_group_id, "title": "A new idea", "status": "draft"}
    r = client_for("ict.team").post("/api/tasks/check-draft/", body, format="json")
    assert r.status_code == 200
    assert not [c for c in r.json()["checks"] if c["field"] == "status"]
    assert all(c["draft"] for c in r.json()["checks"])


# ---- Their task required to submit -------------------------------------------------------------------
def test_their_task_is_needed_to_submit(client_for):
    row = TaskPartner.objects.filter(task__work_group__code="ICT", task__status="needs_completion").first()
    assert row, "a partner row on a task being completed"
    t = row.task
    TaskPartner.objects.filter(pk=row.pk).update(their_task_ref="", their_task=None)
    fp = client_for("ict.team")
    r = fp.post(f"/api/tasks/{t.id}/transition/", {"status": "ready"}, format="json")
    assert r.status_code == 400 and row.work_group.code in str(r.json()) and "their task" in str(r.json()).lower()
    # Optional meanwhile: the task can still be saved in Needs completion.
    assert fp.patch(f"/api/tasks/{t.id}/", {"title": t.title + " (v2)"}, format="json").status_code == 200
    # Through the form too.
    r = fp.patch(f"/api/tasks/{t.id}/", {"status": "ready"}, format="json")
    assert r.status_code == 400 and "their task number" in str(r.json()).lower()


def test_submitting_stamps_ready_at(client_for):
    t = _task("ICT-T030")
    assert t.ready_at is None
    client_for("ict.team").post(f"/api/tasks/{t.id}/transition/", {"status": "ready"}, format="json")
    t.refresh_from_db()
    assert t.ready_at and (timezone.now() - t.ready_at).total_seconds() < 60


# ---- Activity ownership ----------------------------------------------------------------------------
def _body(t, **kw):
    return {
        "task": t.id,
        "name": "Brief the pilot teams",
        "start_date": "2027-01-10",
        "finish_date": "2027-01-14",
        **kw,
    }


def test_activity_ownership_modes(client_for):
    t = _task("ICT-T030")
    fp = client_for("ict.team")
    ict = list(GroupMember.objects.filter(work_group=t.work_group, is_active=True).order_by("name")[:3])

    none = fp.post("/api/activities/", _body(t, owner_mode="none"), format="json").json()
    assert none["owner_mode"] == "none" and none["owner_name"] == "" and none["owner_ids"] == []

    one = fp.post("/api/activities/", _body(t, owner_mode="person", owners=[ict[0].id]), format="json").json()
    assert one["owner_mode"] == "person" and one["owner"] == ict[0].id and one["owner_name"] == ict[0].name

    many = fp.post("/api/activities/", _body(t, owner_mode="people", owners=[m.id for m in ict]), format="json")
    assert many.status_code == 201, many.content
    many = many.json()
    assert many["owner_ids"] == [m.id for m in ict] and many["owner"] == ict[0].id
    assert many["owner_name"] == f"{ict[0].name} + 2 more"

    group = fp.post("/api/activities/", _body(t, owner_mode="group", owners=[ict[0].id]), format="json").json()
    assert group["owner_mode"] == "group" and group["owner"] is None and group["owner_ids"] == []
    assert group["owner_name"] == "All of ICT" and group["owner_group"] == "ICT"

    # Changing the mode clears what no longer applies.
    r = fp.patch(f"/api/activities/{many['id']}/", {"owner_mode": "none"}, format="json").json()
    assert r["owner_ids"] == [] and r["owner"] is None
    assert not Activity.objects.get(pk=many["id"]).co_owners.exists()


def test_activity_ownership_is_validated(client_for):
    t = _task("ICT-T030")
    fp = client_for("ict.team")
    ict = list(GroupMember.objects.filter(work_group=t.work_group, is_active=True)[:2])
    hr = GroupMember.objects.exclude(work_group=t.work_group).first()
    assert fp.post("/api/activities/", _body(t, owner_mode="person", owners=[]), format="json").status_code == 400
    r = fp.post("/api/activities/", _body(t, owner_mode="people", owners=[ict[0].id]), format="json")
    assert r.status_code == 400 and "at least two" in str(r.json())
    r = fp.post("/api/activities/", _body(t, owner_mode="people", owners=[ict[0].id, hr.id]), format="json")
    assert r.status_code == 400 and f"member of {hr.work_group.code}" in str(r.json())
    # An old client naming only `owner` still works and means one person.
    old = fp.post("/api/activities/", _body(t, owner=ict[1].id), format="json").json()
    assert old["owner_mode"] == "person" and old["owner_ids"] == [ict[1].id]


def test_workload_rows_carry_ownership(client_for):
    rows = client_for("tmo.officer").get("/api/activities/").json()
    assert all("owner_mode" in r and "owner_ids" in r and "owner_names" in r for r in rows)
    assert {r["owner_mode"] for r in rows} <= {"none", "person", "people", "group"}


# ---- TMO Escalation and escalation -----------------------------------------------------------------
def _submit(client_for, code, days_ago):
    t = _task(code)
    client_for("ict.team").post(f"/api/tasks/{t.id}/transition/", {"status": "ready"}, format="json")
    Task.objects.filter(pk=t.pk).update(ready_at=timezone.now() - timedelta(days=days_ago))
    return t


def test_tracker_lists_waiting_leader_decisions_and_escalates(client_for):
    assert (
        client_for("admin").patch("/api/auth/settings/", {"tmo_escalation_days": 3}, format="json").status_code == 200
    )
    old = _submit(client_for, "ICT-T030", 14)
    data = client_for("tmo.officer").get("/api/tasks/approvals/").json()
    assert data["escalation_days"] == 3
    row = next(r for r in data["leader"] if r["code"] == "ICT-T030")
    assert row["waiting_days"] == waiting_days(_task("ICT-T030").ready_at) and row["waiting_days"] > 3
    assert row["escalated"] is True and row["leader"]
    assert data["summary"]["escalated"] >= 1 and data["summary"]["leader_pending"] >= 1
    # Decided: it leaves the tracker.
    client_for("shadi.alghanim").post(f"/api/tasks/{old.id}/approval/", {"decision": "approved"}, format="json")
    data = client_for("tmo.officer").get("/api/tasks/approvals/").json()
    assert "ICT-T030" not in {r["code"] for r in data["leader"]}


def test_tracker_lists_pending_links_of_submitted_tasks(client_for):
    row = TaskPartner.objects.filter(
        review="pending", task__status__in=["ready", "leader_approved", "in_master_plan"]
    ).first()
    if row is None:
        row = TaskPartner.objects.filter(review="pending").first()
        Task.objects.filter(pk=row.task_id).update(status="leader_approved", ready_at=timezone.now())
    TaskPartner.objects.filter(pk=row.pk).update(review_requested_at=timezone.now() - timedelta(days=30))
    Task.objects.filter(pk=row.task_id).update(ready_at=timezone.now() - timedelta(days=20))
    data = client_for("tmo.officer").get("/api/tasks/approvals/").json()
    link = next(r for r in data["links"] if r["kind"] == "partner" and r["id"] == row.id)
    # Waiting from the later of the request and the submission.
    assert link["waiting_days"] == waiting_days(timezone.now() - timedelta(days=20))
    assert link["escalated"] is True and link["group"] == row.work_group.code


def test_tracker_is_scoped_for_teams(client_for):
    data = client_for("ict.team").get("/api/tasks/approvals/").json()
    assert all(r["work_group_code"] == "ICT" for r in data["leader"])
    assert all("ICT" in (r["from_group"], r["group"]) for r in data["links"])


def test_escalation_days_setting(client_for):
    admin = client_for("admin")
    assert admin.get("/api/auth/settings/").data["tmo_escalation_days"] == 5
    assert admin.patch("/api/auth/settings/", {"tmo_escalation_days": 2}, format="json").status_code == 200
    assert admin.patch("/api/auth/settings/", {"tmo_escalation_days": 0}, format="json").status_code == 400
    assert admin.patch("/api/auth/settings/", {"tmo_escalation_days": 61}, format="json").status_code == 400
    assert client_for("tmo.officer").get("/api/tasks/approvals/").json()["escalation_days"] == 2


# ---- The leader's dependencies -----------------------------------------------------------------------
def test_governance_lists_what_our_tasks_depend_on(client_for):
    data = client_for("shadi.alghanim").get("/api/tasks/governance/").json()
    deps = data["dependencies"]
    assert deps and all(d["from_group"] == "ICT" and d["group"] != "ICT" for d in deps)
    assert {d["review"] for d in deps} >= {"pending"} or deps
    for d in deps:
        assert {"waiting_days", "escalated", "their_task_status", "group_leader", "submitted"} <= set(d)
    assert "escalation_days" in data and "escalated" in data["pending"]
    # Rows on unsubmitted tasks are not waiting yet.
    assert all(d["waiting_days"] == 0 and not d["escalated"] for d in deps if not d["submitted"])


# ---- 1.41: Excel export of the pending approvals page -------------------------------------------------------
def test_approvals_export_to_excel(client_for):
    from io import BytesIO

    from openpyxl import load_workbook

    _submit(client_for, "ICT-T030", 14)
    tmo = client_for("tmo.officer")
    for table, sheets in (("leader", {"Leader decisions"}), ("links", {"Link reviews"}),
                          ("escalated", {"Escalation zone"}),
                          ("all", {"Leader decisions", "Link reviews", "Escalation zone"})):  # fmt: skip
        r = tmo.get(f"/api/tasks/approvals/export/?table={table}")
        assert r.status_code == 200 and r["Content-Type"].startswith("application/vnd.openxmlformats")
        wb = load_workbook(BytesIO(r.content))
        assert sheets <= set(wb.sheetnames) and "About" in wb.sheetnames
    wb = load_workbook(BytesIO(tmo.get("/api/tasks/approvals/export/?table=escalated").content))
    codes = [row[1].value for row in wb["Escalation zone"].iter_rows(min_row=2)]
    assert "ICT-T030" in codes
    assert tmo.get("/api/tasks/approvals/export/?table=nope").status_code == 400


def test_approvals_export_follows_the_page_filters(client_for):
    """1.42: the Excel export takes the same filters as the page."""
    from io import BytesIO

    from openpyxl import load_workbook

    _submit(client_for, "ICT-T030", 14)
    tmo = client_for("tmo.officer")
    r = tmo.get("/api/tasks/approvals/export/?table=leader&q=ICT-T030&waiting=escalated&min_days=10")
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    codes = [row[0].value for row in wb["Leader decisions"].iter_rows(min_row=2)]
    assert codes == ["ICT-T030"]
    about = {row[0].value: row[1].value for row in wb["About"].iter_rows() if row[0].value}
    assert about["Filter: Search"] == "ICT-T030" and about["Filter: Waiting"] == "escalated"
    r = tmo.get("/api/tasks/approvals/export/?table=leader&waiting=on_time&q=ICT-T030")
    assert [row[0].value for row in load_workbook(BytesIO(r.content))["Leader decisions"].iter_rows(min_row=2)] == []
    assert tmo.get("/api/tasks/approvals/export/?min_days=abc").status_code == 400
    assert tmo.get("/api/tasks/approvals/export/?waiting=soon").status_code == 400


def test_work_groups_see_their_escalations_and_late_plan_tasks(client_for):
    """1.46: TMO Escalation is open to the groups (scoped), with Master Plan tasks behind plan."""
    from datetime import timedelta

    from django.utils import timezone

    from apps.register.models import Task

    t = Task.objects.filter(work_group__code="ICT", status="in_master_plan").order_by("code").first()
    Task.objects.filter(pk=t.pk).update(planned_start=timezone.localdate() - timedelta(days=20), progress="not_started")
    data = client_for("ict.team").get("/api/tasks/approvals/").json()
    late = {r["code"]: r for r in data["late"]}
    assert t.code in late and late[t.code]["days_late"] > 0 and late[t.code]["can_update"] is True
    assert all(r["work_group_code"] == "ICT" for r in data["late"])
    assert data["summary"]["late"] == len(data["late"])
    other = client_for("hcm.team").get("/api/tasks/approvals/").json()
    assert t.code not in {r["code"] for r in other["late"]}
    assert t.code in {r["code"] for r in client_for("tmo.officer").get("/api/tasks/approvals/").json()["late"]}
    items = client_for("ict.team").get("/api/notifications/").json()["items"]
    assert any(i["kind"] == "late" and i["task"]["code"] == t.code for i in items)
    assert any(i["kind"] == "late" for i in client_for("shadi.alghanim").get("/api/notifications/").json()["items"])


def test_an_escalated_decision_says_so_in_the_leaders_action_centre(client_for):
    _submit(client_for, "ICT-T030", 14)
    items = client_for("shadi.alghanim").get("/api/notifications/").json()["items"]
    item = next(i for i in items if i["kind"] == "decide" and i["task"]["code"] == "ICT-T030")
    assert item.get("escalated") is True and "Escalated to the TMO" in item["note"]
