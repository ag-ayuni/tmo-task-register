"""1.44: the standard Activity / Task statuses, and every activity, task and progress change pointed at one."""

from django.db import migrations

# value, phase, needs a reason, core meaning, definition
STATUSES = [
    ("Not started", "not_started", False, "status_not_started", "The work has not started yet."),
    ("In progress", "in_progress", False, "status_in_progress", "The work is under way and on track."),
    ("At risk", "in_progress", True, "", "Under way, but the planned finish may be missed unless something changes."),
    ("Delayed", "in_progress", True, "", "Under way and behind its plan: the planned finish will be missed."),
    ("On hold", "in_progress", True, "", "Started, then paused on purpose (a decision, a priority, a budget)."),
    ("Blocked", "in_progress", True, "", "Started, but cannot go on until something outside the group is resolved."),
    ("Completed", "completed", False, "status_completed", "The work is finished."),
]


def forwards(apps, schema_editor):
    LookupValue = apps.get_model("masterdata", "LookupValue")
    by_phase = {}
    for order, (value, phase, reason, semantic, definition) in enumerate(STATUSES, start=1):
        obj, _ = LookupValue.objects.get_or_create(
            list_key="progress_status", value=value,
            defaults={"phase": phase, "needs_reason": reason, "semantic": semantic, "definition": definition,
                      "sort_order": order * 10},
        )  # fmt: skip
        if semantic:
            by_phase[phase] = obj
    for model in ("Task", "Activity", "ProgressUpdate", "ProgressUpdateActivity"):
        M = apps.get_model("register", model)
        for phase, status in by_phase.items():
            M.objects.filter(progress=phase, progress_status__isnull=True).update(progress_status=status)


class Migration(migrations.Migration):
    dependencies = [("register", "0020_progress_status")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
