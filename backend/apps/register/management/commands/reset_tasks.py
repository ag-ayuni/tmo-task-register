"""
Delete every task with its activities and partner rows (the official launch after a trial).
Everything else stays: work groups, lists, members, users, settings, the audit trail.

    python manage.py reset_tasks            # asks to type RESET TASKS
    python manage.py reset_tasks --yes      # no question (scripts)

A restore point of all current data is taken first (Backup & restore in the app can bring it back),
unless --no-restore-point is given.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.register import reset


class Command(BaseCommand):
    help = "Delete all task data for a fresh start (keeps groups, lists, members, users and settings)."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")
        parser.add_argument("--no-restore-point", action="store_true", help="Do not keep a restore point first.")

    def handle(self, *args, **options):
        before = reset.counts()
        if not before["tasks"]:
            self.stdout.write("There are no tasks: nothing to reset.")
            return
        self.stdout.write(
            f"This deletes {before['tasks']} tasks, {before['activities']} activities and {before['partners']} "
            "partner rows."
        )
        if not options["yes"]:
            answer = input(f"Type {reset.CONFIRM_PHRASE} to continue: ")
            if answer.strip().upper() != reset.CONFIRM_PHRASE:
                raise CommandError("Not confirmed; nothing was deleted.")
        result = reset.reset_tasks(None, restore_point=not options["no_restore_point"])
        if result["restore_point"]:
            self.stdout.write(f"Restore point {result['restore_point']} keeps the data from before the reset.")
        self.stdout.write(self.style.SUCCESS("Task data reset: the register is empty."))
