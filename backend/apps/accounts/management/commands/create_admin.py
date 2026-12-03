"""
The administrator account from the server settings, run on every start (also on hosts without a shell,
such as Render's free plan).

    ADMIN_USERNAME=admin        (default admin)
    ADMIN_PASSWORD=...          any password; if empty, DEMO_USER_PASSWORD is used
    [ADMIN_EMAIL=...]

* The account is created if it is missing.
* A new value of the password in the settings is applied at the next start: the password is set, and the
  account is unlocked, active, superuser and has the Administrator role. The same value is not applied
  again (a keyed one-way hash of it is kept), so a password chosen later in the application is kept
  across restarts.
* Any password is accepted here, even a short one such as 123. If it does not meet the password rules
  (System settings), the person must choose a strong password at the next sign-in before doing anything
  else.
* ADMIN_RESET=true (or --reset) applies the password at every start, even the same value again.
After signing in, the password can be emptied in the settings; the account keeps the one chosen in the app.
"""

import os
from io import StringIO

from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.accounts import lockout, policy
from apps.accounts.initial_passwords import digest
from apps.accounts.models import AccountSecurity
from apps.accounts.roles import ADMIN

TRUE = ("1", "true", "yes", "on")


class Command(BaseCommand):
    help = "Create or update the administrator from ADMIN_USERNAME / ADMIN_PASSWORD (or DEMO_USER_PASSWORD)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Apply the password even if it was applied before.")
        parser.add_argument("--ensure-role", action="store_true", help="Kept for compatibility (always done).")

    def handle(self, *args, **options):
        username = (os.environ.get("ADMIN_USERNAME") or "admin").strip()
        password, source = os.environ.get("ADMIN_PASSWORD", ""), "ADMIN_PASSWORD"
        if not password:
            password, source = os.environ.get("DEMO_USER_PASSWORD", ""), "DEMO_USER_PASSWORD"
        if not password:
            self.stdout.write("ADMIN_PASSWORD is not set: the administrator account is left as it is.")
            return
        force = options["reset"] or os.environ.get("ADMIN_RESET", "").strip().lower() in TRUE
        User = get_user_model()
        user = User.objects.filter(username=username).first()
        stamp = digest(username, password)
        if user is not None and not force:
            sec = AccountSecurity.of(user)
            if sec.env_password_digest == stamp:
                self.stdout.write(f"Administrator {username}: {source} already applied, unchanged.")
                return

        call_command("setup_roles", stdout=StringIO())
        created = user is None
        if created:
            user = User(username=username, email=os.environ.get("ADMIN_EMAIL", ""), first_name="System",
                        last_name="Administrator")  # fmt: skip
        user.is_active = user.is_staff = user.is_superuser = True
        try:
            password_validation.validate_password(password, user)
            weak = ""
        except ValidationError as exc:
            weak = " ".join(exc.messages)
        user.set_password(password)
        user.save()
        user.groups.add(Group.objects.get(name=ADMIN))
        # A password that does not meet the rules works once: a strong one is asked at the next sign-in.
        policy.password_set(user, must_change=bool(weak))
        AccountSecurity.objects.filter(user=user).update(env_password_digest=stamp)
        lockout.unlock(username)

        what = "created" if created else "password set"
        self.stdout.write(self.style.SUCCESS(
            f"Administrator {username}: {what} from {source}; the account is unlocked and active."
        ))  # fmt: skip
        if weak:
            self.stdout.write(self.style.WARNING(
                f"The password does not meet the password rules ({weak}). It works for the next sign-in, "
                "where a strong password must be chosen."
            ))  # fmt: skip
