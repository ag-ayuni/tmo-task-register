"""1.35: System settings › Sample data: load the sample register, remove it and keep real tasks."""

from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.backup.models import RestorePoint
from apps.masterdata.models import WorkGroup
from apps.register.models import Activity, Task, TaskPartner

URL = "/api/register/sample/"


def test_administrators_only(client_for):
    assert client_for("tmo.officer").get(URL).status_code == 403
    assert client_for("ict.team").post(URL, {"action": "remove"}).status_code == 403


def test_seeded_tasks_are_the_sample(client_for):
    body = client_for("admin").get(URL).json()
    assert body["sample_tasks"] == Task.objects.count() > 0 and body["real_tasks"] == 0
    assert body["can_remove"] and not body["can_load"]


def test_load_is_refused_when_the_register_has_tasks(client_for):
    r = client_for("admin").post(URL, {"action": "load"}, format="json")
    assert r.status_code == 400 and "empty register" in r.json()["detail"]


def test_remove_keeps_real_tasks_then_load_again(client_for):
    admin = client_for("admin")
    real = Task.objects.create(work_group=WorkGroup.objects.get(code="ICT"), title="A real ICT task")
    sample_count = Task.objects.filter(is_sample=True).count()
    users_before = get_user_model().objects.count()

    r = admin.post(URL, {"action": "remove"}, format="json")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["removed"] == sample_count and body["sample_tasks"] == 0 and body["real_tasks"] == 1
    assert list(Task.objects.values_list("pk", flat=True)) == [real.pk]
    assert not Activity.objects.filter(task__is_sample=True).exists()
    assert not TaskPartner.objects.exclude(task=real).exists()
    assert RestorePoint.objects.filter(pk=body["restore_point"]).exists()

    # Loading needs an empty register: the real task is still there.
    assert admin.post(URL, {"action": "load"}, format="json").status_code == 400
    real.delete()
    r = admin.post(URL, {"action": "load"}, format="json")
    assert r.status_code == 200 and r.json()["sample_tasks"] >= 50 and r.json()["real_tasks"] == 0
    assert get_user_model().objects.count() == users_before  # no trial accounts created or changed
    for url in ("/api/tasks/", "/api/tasks/master-plan/", "/api/tmo-desk/"):
        assert admin.get(url).status_code == 200


def test_a_real_task_created_after_the_sample_is_not_sample(client_for):
    task = Task.objects.create(work_group=WorkGroup.objects.get(code="HCM"), title="Real")
    assert task.is_sample is False
    call_command("seed_demo", "--no-users")  # already present: nothing is marked
    task.refresh_from_db()
    assert task.is_sample is False
