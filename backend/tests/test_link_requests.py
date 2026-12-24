"""v1.58: a rejected link lets go of "their task", and a partner group's leader is asked once, not at every save."""

import pytest

from apps.backup import services as backup
from apps.core.models import AuditLog
from apps.masterdata.models import LookupValue
from apps.register.models import Task, TaskPartner

pytestmark = pytest.mark.django_db
KEYS = ("work_group", "role", "need", "needed_when", "their_task_ref")


@pytest.fixture
def link(client_for):
    """A Draft task of ICT that names an existing task of HCM and waits for the HCM leader."""
    row = TaskPartner.objects.select_related("task", "work_group").get(task__code="ICT-T041", work_group__code="HCM")
    theirs = Task.objects.filter(work_group=row.work_group).first()
    row.their_task, row.their_task_ref, row.review = theirs, theirs.code, "pending"
    row.review_note, row.reviewed_by, row.reviewed_at = "", None, None
    row.role = LookupValue.objects.filter(list_key="partner_role").first()
    row.save()
    Task.objects.filter(pk=row.task_id).update(status="draft", approval="pending", progress="not_started")
    row.refresh_from_db()
    return row


def _save(client, row, change=None, **data):
    """What the form does: send every partner row of the task back, with `change` on the HCM row."""
    rows = [{k: p[k] for k in KEYS} for p in client.get(f"/api/tasks/{row.task_id}/").json()["partners"]]
    for p in rows:
        if p["work_group"] == row.work_group_id:
            p.update(change or {})
    return client.patch(f"/api/tasks/{row.task_id}/", {"partners": rows, **data}, format="json")


def _review(client, row, decision, **extra):
    return client.post(f"/api/partners/{row.id}/review/", {"decision": decision, **extra}, format="json")


def _requests(client):
    items = client.get("/api/notifications/").json()["items"]
    return {(i["key"], i["at"]) for i in items if i["kind"] == "review_link"}


# ---- a rejection unlinks the task ------------------------------------------------------------------------
@pytest.mark.parametrize("status", ["draft", "needs_completion"])
def test_rejecting_takes_the_task_off_the_row(client_for, link, status):
    Task.objects.filter(pk=link.task_id).update(status=status)
    ref = link.their_task_ref
    r = _review(client_for("rakan.alauni"), link, "rejected", note="Not ours")
    assert r.status_code == 200 and r.json()["unlinked_task"] == ref
    link.refresh_from_db()
    assert (link.their_task_ref, link.their_task, link.rejected_task_ref) == ("", None, ref)
    assert (link.review, link.review_note) == ("rejected", "Not ours")
    row = next(p for p in client_for("ict.team").get(f"/api/tasks/{link.task_id}/").json()["partners"]
               if p["id"] == link.id)  # fmt: skip
    assert row["their_task_ref"] == "" and row["their_task_info"] is None and row["rejected_task_ref"] == ref
    assert Task.objects.filter(code=ref).exists()  # the task itself is not touched
    assert AuditLog.objects.filter(summary__contains=f"{ref} unlinked").exists()


def test_a_submitted_task_lets_go_when_it_comes_back(client_for, link):
    Task.objects.filter(pk=link.task_id).update(status="ready")
    ref = link.their_task_ref
    r = _review(client_for("rakan.alauni"), link, "rejected")
    assert r.status_code == 200 and "unlinked_task" not in r.json()
    link.refresh_from_db()
    assert link.their_task_ref == ref
    r = client_for("ict.team").post(f"/api/tasks/{link.task_id}/transition/", {"status": "draft"}, format="json")
    assert r.status_code == 200, r.content
    assert next(p for p in r.json()["partners"] if p["id"] == link.id)["their_task_ref"] == ""
    link.refresh_from_db()
    assert (link.their_task_ref, link.rejected_task_ref, link.review) == ("", ref, "rejected")


def test_the_leader_sending_the_task_back_unlinks_too(client_for, link):
    Task.objects.filter(pk=link.task_id).update(status="ready")
    _review(client_for("rakan.alauni"), link, "rejected")
    r = client_for("shadi.alghanim").post(
        f"/api/tasks/{link.task_id}/approval/", {"decision": "rejected", "note": "See HCM"}, format="json"
    )
    assert r.status_code == 200, r.content
    link.refresh_from_db()
    assert link.their_task is None and link.rejected_task_ref


def test_after_a_rejection_only_a_changed_request_asks_again(client_for, link):
    team, ref = client_for("ict.team"), link.their_task_ref
    _review(client_for("rakan.alauni"), link, "rejected", note="Not ours")
    assert _save(team, link, title="Another title for the task").status_code == 200
    link.refresh_from_db()
    assert (link.review, link.their_task_ref, link.rejected_task_ref) == ("rejected", "", ref)
    # The same task again, nothing else changed (or a form opened before the rejection): refused, and said why.
    r = _save(team, link, {"their_task_ref": ref})
    assert r.status_code == 400 and ref in str(r.json()["partners"])
    other = Task.objects.filter(work_group=link.work_group).exclude(code=ref).first()
    assert _save(team, link, {"their_task_ref": other.code}).status_code == 200
    link.refresh_from_db()
    assert (link.review, link.their_task_ref, link.rejected_task_ref) == ("pending", other.code, "")
    assert link.review_note == "" and link.reviewed_by is None


def test_the_same_task_can_be_asked_for_with_another_need(client_for, link):
    ref = link.their_task_ref
    _review(client_for("rakan.alauni"), link, "rejected")
    r = _save(client_for("ict.team"), link, {"their_task_ref": ref, "need": "Only the approved job titles"})
    assert r.status_code == 200, r.content
    link.refresh_from_db()
    assert (link.review, link.their_task_ref, link.rejected_task_ref) == ("pending", ref, "")


def test_new_dates_after_a_rejection_with_a_date_ask_about_the_same_task(client_for, link):
    Task.objects.filter(pk=link.task_id).update(planned_start="2027-02-07", planned_finish="2027-03-04")
    link.task.activities.all().delete()
    ref = link.their_task_ref
    _review(client_for("rakan.alauni"), link, "rejected", proposed_date="2027-05-02")
    r = _save(client_for("ict.team"), link, planned_start="2027-05-02", planned_finish="2027-06-10")
    assert r.status_code == 200, r.content
    link.refresh_from_db()
    assert (link.review, link.their_task_ref, link.rejected_task_ref) == ("pending", ref, "")
    assert link.their_task.code == ref


# ---- one request, not one at every save ------------------------------------------------------------------
def test_saving_again_is_not_a_new_request(client_for, link):
    leader, team = client_for("rakan.alauni"), client_for("ict.team")
    before = _requests(leader)
    assert before
    leader.post("/api/notifications/seen/")
    for title in ("First title of the task", "Second title of the task"):
        assert _save(team, link, title=title).status_code == 200
    assert _save(team, link, {"need": "The approved list of positions"}).status_code == 200
    assert _requests(leader) == before  # the same request, not marked new again
    assert not any(i["new"] for i in leader.get("/api/notifications/").json()["items"] if i["kind"] == "review_link")
    assert TaskPartner.objects.filter(pk=link.pk, need="The approved list of positions").exists()


def test_an_approved_link_is_not_asked_again(client_for, link):
    leader, team = client_for("rakan.alauni"), client_for("ict.team")
    assert _review(leader, link, "approved").status_code == 200
    other_when = LookupValue.objects.filter(list_key="needed").exclude(pk=link.needed_when_id).first()
    change = {"need": "The approved list of positions", "needed_when": other_when.id}
    assert _save(team, link, change, title="Another title for the task").status_code == 200
    link.refresh_from_db()
    assert link.review == "approved" and link.reviewed_by and link.need == change["need"]
    # Another task of theirs is another request.
    other = Task.objects.filter(work_group=link.work_group).exclude(pk=link.their_task_id).first()
    assert _save(team, link, {"their_task_ref": other.code}).status_code == 200
    link.refresh_from_db()
    assert link.review == "pending" and link.reviewed_by is None


def test_a_form_opened_before_the_approval_does_not_create_the_task_twice(client_for, link):
    link.their_task, link.their_task_ref = None, ""
    link.save()
    made = _review(client_for("rakan.alauni"), link, "approved").json()["created_task"]
    count = Task.objects.count()
    assert _save(client_for("ict.team"), link, {"their_task_ref": ""}).status_code == 200
    link.refresh_from_db()
    assert (link.review, link.their_task_ref) == ("approved", made["code"]) and Task.objects.count() == count


def test_removed_partners_go_and_the_order_is_kept(client_for, link):
    team = client_for("ict.team")
    rows = [{k: p[k] for k in KEYS} for p in team.get(f"/api/tasks/{link.task_id}/").json()["partners"]]
    others = [p for p in rows if p["work_group"] != link.work_group_id]
    mine = [p for p in rows if p["work_group"] == link.work_group_id]
    r = team.patch(f"/api/tasks/{link.task_id}/", {"partners": others + mine}, format="json")
    assert [p["work_group"] for p in r.json()["partners"]] == [p["work_group"] for p in others + mine]
    r = team.patch(f"/api/tasks/{link.task_id}/", {"partners": mine}, format="json")
    assert [p["id"] for p in r.json()["partners"]] == [link.id]


# ---- links rejected before the upgrade -------------------------------------------------------------------
def test_an_older_backup_unlinks_its_rejected_links(link):
    TaskPartner.objects.filter(pk=link.pk).update(review="rejected")
    data = backup.upgrade_to_v16(backup.build_backup()["data"])
    f = next(i["fields"] for i in data if i["model"] == "register.taskpartner" and i["pk"] == link.pk)
    assert f["their_task_ref"] == "" and f["their_task"] is None and f["rejected_task_ref"] == link.their_task_ref


def test_the_upgrade_unlinks_rejected_links_and_can_be_undone(link):
    import importlib

    from django.apps import apps

    m = importlib.import_module("apps.register.migrations.0025_unlink_rejected")
    ref, theirs = link.their_task_ref, link.their_task_id
    TaskPartner.objects.filter(pk=link.pk).update(review="rejected")
    m.forwards(apps, None)
    link.refresh_from_db()
    assert (link.their_task_ref, link.their_task_id, link.rejected_task_ref) == ("", None, ref)
    m.backwards(apps, None)
    link.refresh_from_db()
    assert (link.their_task_ref, link.their_task_id) == (ref, theirs)
