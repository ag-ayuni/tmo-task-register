"""
Task.is_sample (1.35): the tasks of the sample register, so System settings › Sample data can remove them
and keep real tasks. Tasks loaded before 1.35 are marked by their number and title both matching the
sample files (a real task that reuses a number such as ICT-T001 has its own title and stays real).
"""

import json
from pathlib import Path

from django.db import migrations, models

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def sample_keys() -> set[tuple[str, str]]:
    keys = set()
    first = json.loads((FIXTURES / "demo_data.json").read_text(encoding="utf-8"))
    keys |= {(t["id"], t["task"]) for t in first["data"]["tasks"]}
    more = json.loads((FIXTURES / "demo_more.json").read_text(encoding="utf-8"))
    keys |= {(t["code"], t["title"]) for t in more["tasks"]}
    return keys


def mark(apps, schema_editor):
    Task = apps.get_model("register", "Task")
    keys = sample_keys()
    ids = [pk for pk, code, title in Task.objects.values_list("pk", "code", "title") if (code, title) in keys]
    Task.objects.filter(pk__in=ids).update(is_sample=True)


class Migration(migrations.Migration):
    dependencies = [
        ("register", "0013_notification_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="task",
            name="is_sample",
            field=models.BooleanField(db_index=True, default=False, editable=False),
        ),
        migrations.RunPython(mark, migrations.RunPython.noop),
    ]
