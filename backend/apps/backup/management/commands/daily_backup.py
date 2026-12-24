"""
The nightly backup (1.37): a full copy of the data as a restore point of kind "daily"; the last seven are
kept, one per day. Run by the Render cron job task-register-daily-backup (render.yaml) or any scheduler:

    python manage.py daily_backup

Each copy appears on Backup & restore › Restore points (go back to it in one click) and can be downloaded
from there. It lives in the same database, so it complements the database's own backups (on Render:
point-in-time recovery for the past 7 days), which also cover the loss of the database itself.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.backup import services
from apps.backup.models import DAILY_KEEP, RestorePoint
from apps.core import audit


class Command(BaseCommand):
    help = "Keep a daily restore point of all data (the last seven are kept)."

    def handle(self, *args, **options):
        stamp = timezone.localtime().strftime("%Y-%m-%d")
        point = services.create_restore_point(f"Daily backup {stamp}", None, kind="daily")
        audit.record(None, "export", "Backup", label="Daily backup", actor_name="scheduled job",
                     summary=f"Daily backup kept as restore point {point.pk}")  # fmt: skip
        kept = RestorePoint.objects.filter(kind="daily").count()
        self.stdout.write(self.style.SUCCESS(
            f"Daily backup {stamp}: restore point {point.pk} ({sum(point.counts.values())} records); "
            f"{kept} of the last {DAILY_KEEP} daily backups kept."
        ))  # fmt: skip
