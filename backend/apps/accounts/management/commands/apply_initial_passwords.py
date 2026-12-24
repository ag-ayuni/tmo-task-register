"""
Give every account that has not signed in yet the initial password from the settings (1.36), on every
start: INITIAL_USER_PASSWORD, or DEMO_USER_PASSWORD when that is empty. The person must choose their own
strong password at the first sign-in. See apps/accounts/initial_passwords.py.
"""

from django.core.management.base import BaseCommand

from apps.accounts import initial_passwords


class Command(BaseCommand):
    help = "Set the initial password on accounts that have not signed in yet (changed at the first sign-in)."

    def handle(self, *args, **options):
        if not initial_passwords.initial_password():
            self.stdout.write("INITIAL_USER_PASSWORD and DEMO_USER_PASSWORD are empty: no initial passwords set.")
            return
        n = initial_passwords.apply()
        if n:
            self.stdout.write(self.style.SUCCESS(
                f"Initial password set on {n} accounts that have not signed in yet; each must choose a new "
                "password at the first sign-in."
            ))  # fmt: skip
        else:
            self.stdout.write("Initial passwords: nothing to change.")
