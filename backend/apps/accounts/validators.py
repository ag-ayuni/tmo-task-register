"""The password rules from the System settings page: the minimum length and (1.31) the mix of characters."""

from django.core.exceptions import ValidationError

from . import policy


class ConfiguredMinimumLengthValidator:
    """Like Django's MinimumLengthValidator, with the length (or no rule) taken from the settings."""

    def validate(self, password, user=None):
        n = policy.min_password_length()
        if n and len(password) < n:
            raise ValidationError(
                f"This password is too short. It must contain at least {n} characters.",
                code="password_too_short",
                params={"min_length": n},
            )

    def get_help_text(self):
        n = policy.min_password_length()
        return f"Your password must contain at least {n} characters." if n else ""


class ConfiguredComplexityValidator:
    """Upper- and lower-case letters, a digit and a special character, while the rule is on (1.31)."""

    def validate(self, password, user=None):
        if not policy.current().password_complexity_enabled:
            return
        missing = [
            label
            for label, ok in (
                ("an upper-case letter", any(c.isupper() for c in password)),
                ("a lower-case letter", any(c.islower() for c in password)),
                ("a number", any(c.isdigit() for c in password)),
                ("a special character such as ! # % or @", any(not c.isalnum() and not c.isspace() for c in password)),
            )
            if not ok
        ]
        if missing:
            raise ValidationError(
                "The password needs "
                + ", ".join(missing[:-1])
                + (" and " if len(missing) > 1 else "")
                + missing[-1]
                + ".",
                code="password_not_complex",
            )

    def get_help_text(self):
        if not policy.current().password_complexity_enabled:
            return ""
        return "Your password must contain upper- and lower-case letters, a number and a special character."
