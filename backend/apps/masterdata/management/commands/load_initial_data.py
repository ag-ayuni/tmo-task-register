"""
Load the organisation's initial data: 13 work groups with missions and weights, their leadership
directions, sub-objectives and members, and a sign-in account for every member.

    python manage.py load_initial_data             # add what is missing; existing records are kept
    python manage.py load_initial_data --update    # also overwrite names and texts with the file's
    python manage.py load_initial_data --no-users  # without sign-in accounts

New accounts get the initial password (INITIAL_USER_PASSWORD, or DEMO_USER_PASSWORD when that is empty)
and must choose their own strong password at the first sign-in. Without it they cannot sign in until an
initial password is set (or an administrator resets their password on User access).
"""

from django.core.management.base import BaseCommand

from apps.accounts.initial_passwords import initial_password
from apps.masterdata import initial


class Command(BaseCommand):
    help = "Load the initial work groups, directions, sub-objectives, members and their accounts."

    def add_arguments(self, parser):
        parser.add_argument("--update", action="store_true", help="Overwrite names and texts with the file's.")
        parser.add_argument("--no-users", action="store_true", help="Do not create sign-in accounts.")

    def handle(self, *args, **options):
        password = initial_password() or None
        result = initial.load(update=options["update"], users=not options["no_users"], password=password)
        for line in result.lines():
            self.stdout.write(line)
        if result.users_created and not password:
            self.stdout.write(
                self.style.WARNING(
                    "New accounts have no password yet. Set INITIAL_USER_PASSWORD (any value; it is changed at "
                    "the first sign-in), or reset their passwords on User access."
                )
            )
