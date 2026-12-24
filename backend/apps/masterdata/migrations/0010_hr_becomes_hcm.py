"""
1.42: the Human Capital Management work group's code changes from HR to HCM, everywhere it is stored:
the work group, its task IDs (HR-T012 -> HCM-T012) and direction IDs (HR-D01 -> HCM-D01), the task numbers
other groups recorded for it (their task), and its roles (HR Team Leader -> HCM Team Leader, and so on).
Trial accounts hr.team / hr.member become hcm.team / hcm.member. Nothing happens if there is no HR group,
or if an HCM group already exists. The audit trail keeps what it recorded at the time.
"""

import re

from django.db import migrations

OLD, NEW = "HR", "HCM"
SUFFIXES = (" Team Leader", " Team Focal Point", " Team Member")


def recode(value: str) -> str:
    return re.sub(rf"^{OLD}-", f"{NEW}-", value or "")


def forwards(apps, schema_editor):
    WorkGroup = apps.get_model("masterdata", "WorkGroup")
    Direction = apps.get_model("masterdata", "Direction")
    Task = apps.get_model("register", "Task")
    TaskPartner = apps.get_model("register", "TaskPartner")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("auth", "User")

    wg = WorkGroup.objects.filter(code=OLD).first()
    if wg is None or WorkGroup.objects.filter(code=NEW).exists():
        return
    wg.code = NEW
    wg.save(update_fields=["code"])
    for model in (Task, Direction):
        for obj in model.objects.filter(code__startswith=f"{OLD}-"):
            obj.code = recode(obj.code)
            obj.save(update_fields=["code"])
    for row in TaskPartner.objects.filter(their_task_ref__startswith=f"{OLD}-"):
        row.their_task_ref = recode(row.their_task_ref)
        row.save(update_fields=["their_task_ref"])
    for suffix in SUFFIXES:
        old = Group.objects.filter(name=f"{OLD}{suffix}").first()
        if old and not Group.objects.filter(name=f"{NEW}{suffix}").exists():
            old.name = f"{NEW}{suffix}"
            old.save(update_fields=["name"])
    for name in ("team", "member"):
        user = User.objects.filter(username=f"hr.{name}").first()
        if user and not User.objects.filter(username=f"hcm.{name}").exists():
            user.username = f"hcm.{name}"
            user.save(update_fields=["username"])


class Migration(migrations.Migration):
    dependencies = [
        ("masterdata", "0009_focal_point_label"),
        ("register", "0018_plan_progress"),
        ("accounts", "0012_tmo_escalation_days"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
