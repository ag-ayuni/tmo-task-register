"""The automatic check follows sheet 5 (Check) of the Simplified Task Register v1.7."""

from datetime import date

from apps.masterdata.models import LookupValue, WorkGroup
from apps.register.models import Task
from apps.register.services.checks import PartnerData, check_task, is_ok, summary
from apps.register.services.workdays import working_days


def get(code):
    return Task.objects.get(code=code)


def lk(list_key, value):
    return LookupValue.objects.get(list_key=list_key, value=value)


def test_draft_task_lists_missing_required_fields_as_to_complete(seeded):
    """1.40: a Draft lists what is missing as to complete; it is never "not OK" and Draft needs no fixing."""
    issues = check_task(get("ICT-T016"))
    labels = {i.label for i in issues}
    assert {"Main workstream", "Owner role"} <= labels
    assert "Readiness status" not in labels
    assert all(i.draft and i.level == "warning" for i in issues)
    assert is_ok(issues)
    s = summary(issues)
    assert s["errors"] == 0 and s["todo"] == len(issues) and s["ok"] is True


def test_the_same_gaps_are_errors_once_submitted(seeded):
    task = get("ICT-T016")
    task.status = "needs_completion"
    issues = check_task(task)
    assert {"Main workstream", "Owner role"} <= {i.label for i in issues if i.level == "error"}
    assert not is_ok(issues) and not any(i.draft for i in issues)


def test_sample_data_matches_the_prototype(seeded):
    not_ok = sorted(t.code for t in Task.objects.all() if not is_ok(check_task(t)))
    # ICT-T016 is a Draft (to complete, not "not OK"); ICT-T046 no longer needs a contribution row (1.40).
    assert not_ok == ["ICT-T005", "ICT-T010"]


def test_planned_dates_are_needed_before_ready(seeded):
    task = get("ICT-T005")  # needs completion, no finish: a warning only
    assert [i.level for i in check_task(task) if i.field == "planned_finish"] == ["warning"]
    task.status = "ready"
    assert [i.level for i in check_task(task) if i.field == "planned_finish"] == ["error"]


def test_partner_row_needs_what_when_and_their_task(seeded):
    task = get("ICT-T030")
    hr = WorkGroup.objects.get(code="HCM")
    row = PartnerData(1, hr.id, "HCM", lk("partner_role", "Support").id, "", None, "")
    task.status = "needs_completion"
    messages = [i.message for i in check_task(task, [row])]
    # Before "Ready to include" their task is still to come (a warning, not a problem).
    assert messages == [
        "Partner HCM: Partner details missing: fill in what we need and when",
        'Partner HCM: their task is needed before "Ready to include"',
    ]
    task.status = "ready"
    messages = [i.message for i in check_task(task, [row]) if i.field.startswith("partner")]
    assert messages == ["Partner HCM: Partner details missing: fill in what we need and when, and their task"]

    row = PartnerData(1, hr.id, "HCM", None, "Staffing rules", lk("needed", "Before start").id, "FIN-T004")
    messages = [i.message for i in check_task(task, [row])]
    assert any("Role 1 is empty" in m for m in messages)
    assert any("Their task must be a task number of HCM, written like HCM-T012" in m for m in messages)


def test_up_to_twenty_partner_rows(seeded):
    task = get("ICT-T046")
    pm = WorkGroup.objects.get(code="PM")
    rows = [PartnerData(n, pm.id, "PM", None, "x", None, "PM-T009") for n in range(1, 22)]
    assert any("up to 20 partner groups" in i.message for i in check_task(task, rows))


def test_no_task_type_needs_a_contribution(seeded):
    task = get("ICT-T030")
    assert task.owner_role.value == "Direct"
    assert not [i for i in check_task(task) if i.field == "contribution"]


def test_activity_rules(seeded):
    task = get("ICT-T030")
    a2 = task.activities.get(order=2)
    a2.start_date = date(2026, 12, 10)  # before its predecessor A01 finishes
    a2.save()
    messages = [i.message for i in check_task(task)]
    assert any("ICT-T030-A02: Start is not after the finish of predecessor ICT-T030-A01" in m for m in messages)


def test_working_days_skip_friday_and_saturday():
    assert working_days(date(2026, 12, 1), date(2027, 1, 31)) == 44  # the template's example
    assert working_days(date(2026, 12, 4), date(2026, 12, 5)) == 0  # a Friday and a Saturday
    assert working_days(date(2027, 1, 31), date(2026, 12, 1)) is None


def test_live_check_reports_blank_fields_instead_of_ok(client_for):
    client = client_for("ict.team")
    response = client.post(
        "/api/tasks/check-draft/",
        {"work_group": WorkGroup.objects.get(code="ICT").id, "title": "", "workstream": "", "partners": []},
        format="json",
    )
    assert response.status_code == 200
    fields = {issue["field"] for issue in response.json()["checks"]}
    assert {"title", "direction", "workstream", "owner_role"} <= fields


def test_live_check_includes_partner_rows_as_typed(client_for):
    ict, hr = WorkGroup.objects.get(code="ICT"), WorkGroup.objects.get(code="HCM")
    response = client_for("ict.team").post(
        "/api/tasks/check-draft/",
        {
            "work_group": ict.id,
            "title": "A task",
            "partners": [{"work_group": hr.id, "role": lk("partner_role", "Support").id, "their_task_ref": "hr-t5"}],
        },
        format="json",
    )
    messages = [i["message"] for i in response.json()["checks"] if i["field"] == "partner_1"]
    assert any("What we need is empty" in m for m in messages)
    assert any("Their task must be a task number of HCM" in m for m in messages)
