from django.db import migrations
from django.db.models import F


def forwards(apps, schema_editor):
    """
    1.58: a rejected link lets go of the partner group's task it named, when the task is still with its group
    (Draft or Needs completion). The number is kept in rejected_task_ref, so this can be undone.
    """
    TaskPartner = apps.get_model("register", "TaskPartner")
    TaskPartner.objects.filter(review="rejected", task__status__in=["draft", "needs_completion"]).exclude(
        their_task_ref=""
    ).update(rejected_task_ref=F("their_task_ref"), their_task_ref="", their_task=None)


def backwards(apps, schema_editor):
    TaskPartner = apps.get_model("register", "TaskPartner")
    Task = apps.get_model("register", "Task")
    for row in TaskPartner.objects.exclude(rejected_task_ref="").filter(their_task_ref=""):
        row.their_task_ref = row.rejected_task_ref
        row.their_task = Task.objects.filter(code=row.rejected_task_ref).first()
        row.save(update_fields=["their_task_ref", "their_task"])


class Migration(migrations.Migration):
    dependencies = [("register", "0024_rejected_task_ref")]
    operations = [migrations.RunPython(forwards, backwards)]
