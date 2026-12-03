"""Starting the register afresh for the launch (1.33): reset the task data, create the first administrator."""

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.backup.models import RestorePoint
from apps.core.models import AuditLog
from apps.masterdata import initial
from apps.masterdata.models import GroupMember, LookupValue, WorkGroup
from apps.register.models import Activity, Task, TaskPartner

from .conftest import PASSWORD

URL = "/api/register/reset/"


def test_only_administrators_see_or_use_it(client_for):
    assert client_for("tmo.officer").get(URL).status_code == 403
    assert client_for("ict.team").post(URL, {"confirm": "RESET TASKS", "password": PASSWORD}).status_code == 403
    r = client_for("admin").get(URL)
    assert r.status_code == 200 and r.json()["counts"]["tasks"] == Task.objects.count() > 0
    assert APIClient().get(URL).status_code in (401, 403)


def test_the_phrase_and_the_password_are_both_needed(client_for):
    admin = client_for("admin")
    before = Task.objects.count()
    r = admin.post(URL, {"confirm": "reset", "password": PASSWORD}, format="json")
    assert r.status_code == 400 and "RESET TASKS" in r.json()["confirm"][0]
    r = admin.post(URL, {"confirm": "RESET TASKS", "password": "wrong"}, format="json")
    assert r.status_code == 400 and "password" in r.json()
    assert Task.objects.count() == before and not RestorePoint.objects.exists()


def test_reset_deletes_tasks_only_keeps_a_restore_point_and_numbers_start_again(client_for):
    kept = (WorkGroup.objects.count(), GroupMember.objects.count(), LookupValue.objects.count(),
            get_user_model().objects.count())  # fmt: skip
    tasks = Task.objects.count()
    r = client_for("admin").post(URL, {"confirm": "reset tasks", "password": PASSWORD}, format="json")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["removed"]["tasks"] == tasks and body["counts"] == {
        "tasks": 0, "activities": 0, "partners": 0,
    }  # fmt: skip
    for model in (Task, Activity, TaskPartner):
        assert not model.objects.exists()
    assert kept == (WorkGroup.objects.count(), GroupMember.objects.count(), LookupValue.objects.count(),
                    get_user_model().objects.count())  # fmt: skip
    point = RestorePoint.objects.get(pk=body["restore_point"])
    assert point.counts["register.task"] == tasks
    entry = AuditLog.objects.get(entity="Task", entity_label="All tasks")
    assert "reset" in entry.summary and entry.actor_name == "admin"
    # The first new task of a group is T001 again, and the pages show an empty register.
    wg = WorkGroup.objects.get(code="ICT")
    assert Task.objects.create(work_group=wg, title="First real task").code == "ICT-T001"
    admin = client_for("admin")
    for url in ("/api/tasks/", "/api/tasks/master-plan/", "/api/tmo-desk/"):
        assert admin.get(url).status_code == 200


def test_the_command_line_reset(seeded):
    call_command("reset_tasks", "--yes")
    assert not Task.objects.exists() and RestorePoint.objects.count() == 1
    call_command("reset_tasks", "--yes")  # nothing left: no second restore point
    assert RestorePoint.objects.count() == 1


@pytest.mark.django_db
def test_initial_data_alone_gives_a_usable_empty_register(monkeypatch):
    call_command("setup_roles", verbosity=0)
    initial.load(users=False)
    assert not Task.objects.exists()
    for key in ("workstream", "owner_role", "partner_role", "needed"):
        assert LookupValue.objects.filter(list_key=key).exists(), key
    assert LookupValue.objects.get(list_key="owner_role", value="Direct").semantic == "direct"
    # Loading again adds nothing, and a list edited in Configuration is not refilled.
    LookupValue.objects.filter(list_key="workstream", value="Offshoring").delete()
    assert initial.load(users=False).list_values == 0
    assert not LookupValue.objects.filter(list_key="workstream", value="Offshoring").exists()


@pytest.mark.django_db
def test_first_administrator_from_settings(monkeypatch):
    call_command("setup_roles", verbosity=0)
    User = get_user_model()
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_USER_PASSWORD", raising=False)
    call_command("create_admin")
    assert not User.objects.filter(username="admin").exists()

    monkeypatch.setenv("ADMIN_USERNAME", "it.admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "Launch#Admin2027x")
    call_command("create_admin")
    user = User.objects.get(username="it.admin")
    assert user.is_superuser and user.groups.filter(name="Admin").exists() and user.check_password("Launch#Admin2027x")
    c = APIClient()
    assert c.post("/api/auth/login/", {"username": "it.admin", "password": "Launch#Admin2027x"}).status_code == 200
