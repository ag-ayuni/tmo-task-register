"""
Restore points: full copies of the data kept in the database, to go back to from Backup & restore.

* Before every restore, reset or removal of sample data (kind "manual"): the last KEEP are kept.
* Every night from the scheduled job (kind "daily", manage.py daily_backup, 1.37): the last DAILY_KEEP are
  kept, so there is one for each of the past seven days. Each kind is trimmed on its own, so the nightly
  copies never push out a copy taken before a reset.
"""

from django.db import models

KEEP = 5
DAILY_KEEP = 7


class RestorePoint(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=150, blank=True)
    reason = models.CharField(max_length=300)
    kind = models.CharField(max_length=10, choices=[("manual", "Before a change"), ("daily", "Daily backup")],
                            default="manual", db_index=True)  # fmt: skip
    counts = models.JSONField(default=dict)
    document = models.TextField(help_text="The backup document (JSON), as the backup download would hold it.")

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} – {self.reason}"
