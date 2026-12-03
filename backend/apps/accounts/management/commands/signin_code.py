"""
Turn the second sign-in step on or off from the server, e.g. when outgoing email stops working, or the
administrators lost their authenticator, and nobody can sign in to change it on the System settings page:

    python manage.py signin_code off            # the email code
    python manage.py signin_code off --app      # the authenticator app
    python manage.py signin_code status
    python manage.py signin_code off --app --reset-app admin   # also forget admin's authenticator (lost phone)

Since 1.49.1 a person who set up an authenticator app is asked for its code even with the switch off, so a
lost phone needs --reset-app USER (or a reset on User access).
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.accounts import totp
from apps.accounts.models import SecuritySettings


class Command(BaseCommand):
    help = "Turn the email code (or, with --app, the authenticator app) at sign-in on or off."

    def add_arguments(self, parser):
        parser.add_argument("state", choices=["on", "off", "status"])
        parser.add_argument("--app", action="store_true", help="the authenticator app instead of the email code")
        parser.add_argument("--reset-app", metavar="USER", help="forget this user's authenticator app (lost phone)")

    def handle(self, *args, state, app=False, reset_app=None, **opts):
        if reset_app:
            user = get_user_model().objects.filter(username=reset_app).first()
            if user is None:
                raise CommandError(f"No user {reset_app}.")
            had = totp.reset_app(user)
            self.stdout.write(f"Authenticator app of {reset_app}: {'reset' if had else 'none was set up'}")
        s = SecuritySettings.current()
        field = "totp_enabled" if app else "mfa_email_enabled"
        if state != "status":
            setattr(s, field, state == "on")
            s.save(update_fields=[field, "updated_at"])
        self.stdout.write(f"Email code at sign-in: {'on' if s.mfa_email_enabled else 'off'}")
        self.stdout.write(f"Authenticator app at sign-in: {'on' if s.totp_enabled else 'off'}")
