"""The task form saves the task row and its partners together (contributions were removed in 1.41)."""

from apps.masterdata.models import Direction, LookupValue, WorkGroup
from apps.register.models import TaskPartner


def lk(list_key, value):
    return LookupValue.objects.get(list_key=list_key, value=value).id


def wg(code):
    return WorkGroup.objects.get(code=code).id


def base_task():
    return {
        "work_group": wg("ICT"),
        "title": "Consolidate the service desks",
        "direction": Direction.objects.get(code="ICT-D01").id,
        "workstream": lk("workstream", "Implementation"),
        "owner_role": lk("owner_role", "Support"),
        "planned_start": "2027-01-10",
        "planned_finish": "2027-06-24",
        "status": "needs_completion",
        "partners": [
            {
                "work_group": wg("HCM"),
                "role": lk("partner_role", "Support"),
                "need": "Approved staffing rules",
                "needed_when": lk("needed", "Before start"),
                "their_task_ref": "hcm-t012",
            }
        ],
    }


def test_create_task_with_partner(client_for):
    r = client_for("ict.team").post("/api/tasks/", base_task(), format="json")
    assert r.status_code == 201, r.content
    data = r.json()
    assert data["code"] == "ICT-T047"
    assert data["duration_days"] == 120
    [p] = data["partners"]
    assert p["their_task_ref"] == "HCM-T012" and p["their_task_info"]["code"] == "HCM-T012" and p["issues"] == []
    assert p["agreed"] is False  # HCM-T012 does not point back to ICT-T047
    assert "contributions" not in data
    assert data["check_summary"]["ok"] is True


def test_contributions_are_gone(client_for):
    """1.41: links are partner rows only; contributions sent by an old client are ignored."""
    c = client_for("ict.team")
    body = {**base_task(), "contributions": [{"to_group": wg("FIN"), "benefit": "x"}]}
    r = c.post("/api/tasks/", body, format="json")
    assert r.status_code == 201 and "contributions" not in r.json()
    assert c.get("/api/contributions/").status_code == 404


def test_partner_rules_are_validated(client_for):
    c = client_for("ict.team")
    body = base_task()
    # Up to twenty partners: every other work group (12 in the sample data) can be a partner of one task.
    others = WorkGroup.objects.exclude(code="ICT").values_list("code", flat=True)
    body["partners"] = [{"work_group": wg(g), "role": lk("partner_role", "Enable")} for g in others]
    r = c.post("/api/tasks/", body, format="json")
    assert r.status_code == 201, r.content
    assert [p["slot"] for p in r.json()["partners"]] == list(range(1, len(others) + 1))
    body = base_task()
    body["partners"] = [{"work_group": wg("HCM")}, {"work_group": wg("HCM")}]
    assert c.post("/api/tasks/", body, format="json").status_code == 400  # named twice
    body["partners"] = [{"work_group": wg("ICT")}]
    assert c.post("/api/tasks/", body, format="json").status_code == 400  # own group


def test_agreed_when_both_registers_point_to_each_other(client_for):
    p = TaskPartner.objects.get(task__code="ICT-T030", work_group__code="HCM")
    row = next(x for x in client_for("admin").get("/api/partners/?page_size=50").json()["results"] if x["id"] == p.id)
    assert row["agreed"] is True  # HCM-T012 points back to ICT-T030


def test_summary_counts_match_the_check_sheet(client_for):
    data = client_for("tmo.officer").get("/api/tasks/summary/").json()
    assert data["total"] == 20
    assert data["partner_rows"] == TaskPartner.objects.count() == 19
    # 1.50: the one row was incomplete only for its missing "their task", optional now.
    assert data["partner_rows_not_complete"] == 0
    assert "contributions" not in data
    assert data["ready_not_ok"] == 0 and data["readiness_not_set"] == 1  # ICT-T010 only missed their task (1.50)
    assert {r["value"]: r["count"] for r in data["by_owner_role"]} == {"Direct": 12, "Enable": 5, "Support": 2}


def test_master_plan_lists_waits_for_from_partner_rows(client_for):
    rows = client_for("tmo.officer").get("/api/tasks/master-plan/").json()
    t003 = next(r for r in rows if r["code"] == "ICT-T003")
    assert t003["waits_for"] == ["FIN-T007", "SCM-T003"]
    assert t003["duration_days"] == 170


def test_summary_lists_the_tasks_behind_each_count(client_for):
    data = client_for("tmo.officer").get("/api/tasks/summary/").json()
    drill = data["drill"]
    rows = {r["id"]: r for r in drill["rows"]}
    assert len(rows) == data["total"]
    assert len(drill["sets"]["not_ok"]) == data["not_ok"]
    assert sorted(rows[i]["code"] for i in drill["sets"]["not_ok"]) == ["ICT-T005"]
    assert len(drill["sets"]["ready_ok"]) == data["ready_ok"]
    assert all(rows[i]["problem"] for i in drill["sets"]["not_ok"])
    team = client_for("hcm.team").get("/api/tasks/summary/").json()["drill"]
    assert {r["work_group_code"] for r in team["rows"]} == {"HCM"}


def test_summary_counts_links_per_group(client_for):
    """The Links page charts: what our tasks need from each group, and what its tasks need from us."""
    from apps.masterdata.models import WorkGroup

    data = client_for("tmo.officer").get("/api/tasks/summary/").json()
    by = {g["code"]: g for g in data["links_by_group"]}
    assert sum(g["need"] for g in by.values()) == TaskPartner.objects.count()
    # With every group in view, "deliver" counts each group's own partner rows (the other side of "need").
    assert (
        sum(g["deliver"] for g in by.values()) == TaskPartner.objects.filter(task__work_group__is_active=True).count()
    )
    hr = by["HCM"]
    assert len(data["drill"]["sets"].get("need_from:HCM", [])) == len(
        set(TaskPartner.objects.filter(work_group__code="HCM").values_list("task", flat=True))
    )
    assert hr["need"] >= 1
    ict = WorkGroup.objects.get(code="ICT")
    scoped = client_for("tmo.officer").get(f"/api/tasks/summary/?work_group={ict.id}").json()
    assert "ICT" not in {g["code"] for g in scoped["links_by_group"]}


def test_master_plan_all_stages_for_the_gantt(client_for):
    """?all=1 lists every task at any stage, with its direction and workstream, for the grouped Gantt."""
    c = client_for("tmo.officer")
    plan = c.get("/api/tasks/master-plan/").json()
    every = c.get("/api/tasks/master-plan/?all=1").json()
    assert {r["status"] for r in plan} <= {"ready", "in_master_plan"}
    assert len(every) == 20 and len(every) > len(plan)
    assert {"draft", "in_master_plan"} <= {r["status"] for r in every}
    row = next(r for r in every if r["workstream"])
    assert row["workstream_value"] and "direction_title" in row
