"""1.37: the nightly backup keeps the last seven, separately from the copies kept before a change."""

from django.core.management import call_command

from apps.backup import services
from apps.backup.models import RestorePoint


def test_seven_daily_backups_are_kept_and_manual_points_are_not_pushed_out(client_for):
    services.create_restore_point("Before resetting the task data")
    for _ in range(9):
        call_command("daily_backup")
    daily = list(RestorePoint.objects.filter(kind="daily"))
    assert len(daily) == 7 and all(p.reason.startswith("Daily backup ") for p in daily)
    assert RestorePoint.objects.filter(kind="manual", reason="Before resetting the task data").exists()
    newest = daily[0]
    assert newest.counts["register.task"] > 0
    rows = client_for("admin").get("/api/backup/restore-points/").json()
    assert any(r["kind"] == "daily" for r in rows) and any(r["kind"] == "manual" for r in rows)
    # A daily copy can be restored like any restore point.
    r = client_for("admin").post(f"/api/backup/restore-points/{newest.pk}/restore/", {"confirm": "RESTORE"},
                                 format="json")  # fmt: skip
    assert r.status_code == 200, r.content[:200]
