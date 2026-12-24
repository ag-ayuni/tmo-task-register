from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

# Users are Django's built-in users. Roles (including the per-work-group team roles) are Django groups;
# see apps/accounts/roles.py.


# The project stage shown beside the page titles (1.34); System settings › Project stage.
STAGES = [
    ("development", "Under development"),
    ("testing", "Under testing"),
    ("uat", "UAT"),
    ("go_live", "Go live"),
    ("hypercare", "Hypercare"),
]


class SecuritySettings(models.Model):
    """
    System settings an administrator changes on the System settings page. One row (pk=1); every policy has
    its own on/off switch. Read through apps/accounts/policy.py (cached for a few seconds).

    Outgoing email   the SMTP server for sign-in codes and notices. Off: the server's environment
                     (EMAIL_HOST …) is used, if set. The password is stored encrypted.
    Email code       after the password, a code is emailed and must be entered (multi-factor).
    Authenticator    after the password (and the email code, when on), the 6-digit code of an authenticator
                     app (Microsoft or Google Authenticator) must be entered; set up at the first sign-in.
    Password expiry  a password must be changed after so many days.
    Password length  the minimum length of a new password.
    Complexity       a new password needs upper- and lower-case letters, a digit and a special character.
    Lockout          after so many failed sign-ins the account (or the address they came from) is locked
                     for a while, or until an administrator unlocks it on User access.
    Sign-out         after so many minutes without activity, and at the latest so many hours after
                     signing in.
    Django admin     the Django admin site at /admin/ (1.38.2): off by default, so no admin sign-in page is
                     public; DJANGO_ADMIN_ENABLED on the server can fix it on or off.
    """

    class SmtpSecurity(models.TextChoices):
        STARTTLS = "starttls", "STARTTLS (port 587)"
        SSL = "ssl", "SSL/TLS (port 465)"
        NONE = "none", "None"

    # Outgoing email
    email_enabled = models.BooleanField(default=False)
    smtp_host = models.CharField(max_length=200, blank=True)
    smtp_port = models.PositiveIntegerField(default=587)
    smtp_security = models.CharField(max_length=10, choices=SmtpSecurity.choices, default=SmtpSecurity.STARTTLS)
    smtp_user = models.CharField(max_length=200, blank=True)
    smtp_password_enc = models.TextField(blank=True)
    from_email = models.CharField(max_length=200, blank=True)
    # Email code at sign-in
    mfa_email_enabled = models.BooleanField(default=False)
    mfa_code_minutes = models.PositiveSmallIntegerField(default=10)
    totp_enabled = models.BooleanField(default=False)
    # Passwords
    password_expiry_enabled = models.BooleanField(default=False)
    password_expiry_days = models.PositiveSmallIntegerField(default=90)
    password_length_enabled = models.BooleanField(default=True)
    password_min_length = models.PositiveSmallIntegerField(default=12)
    password_complexity_enabled = models.BooleanField(default=True)
    lockout_enabled = models.BooleanField(default=True)
    lockout_attempts = models.PositiveSmallIntegerField(default=5)
    # 0 = until an administrator unlocks the account (User access → Unlock).
    lockout_minutes = models.PositiveIntegerField(default=1440)
    lockout_scope = models.CharField(
        max_length=10,
        choices=[("account", "The account, from anywhere"), ("address", "The account from that address")],
        default="account",
    )
    # Project stage (1.34): the mark beside the page titles, for everyone.
    app_stage = models.CharField(max_length=20, choices=STAGES, default="development")
    # Automatic sign-out
    idle_timeout_enabled = models.BooleanField(default=True)
    idle_timeout_minutes = models.PositiveIntegerField(default=60)
    session_limit_enabled = models.BooleanField(default=True)
    session_limit_hours = models.PositiveIntegerField(default=10)
    # The Django admin site (1.38.2): off = /admin/ answers 404 (Qualys QID 150622).
    django_admin_enabled = models.BooleanField(default=False)
    # TMO Escalation (1.40): a leader decision or a link review waiting longer than this many
    # working days (Friday and Saturday off) moves to the TMO's escalation zone.
    tmo_escalation_days = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1), MaxValueValidator(60)]
    )
    # Messages after an action (1.53): how many seconds each confirmation or error stays on screen.
    message_seconds = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(2), MaxValueValidator(15)]
    )
    # 1.50.4's switch for the progress of tasks added by the TMO, no longer used since 1.51.0 (their progress
    # always waits for the TMO, like every task). The column stays one release so a rollback keeps working.
    tmo_added_progress_review = models.BooleanField(default=False)

    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "system settings"
        verbose_name_plural = "system settings"

    def __str__(self) -> str:
        return "System settings"

    @classmethod
    def current(cls) -> "SecuritySettings":
        obj, _created = cls.objects.get_or_create(
            pk=1,
            defaults={
                "idle_timeout_minutes": 60,
                "session_limit_hours": 10,
            },
        )
        return obj


class AccountSecurity(models.Model):
    """Per account: when the password was last set, and whether it must be changed at the next sign-in."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="security")
    password_changed_at = models.DateTimeField(default=timezone.now)
    must_change_password = models.BooleanField(default=False)
    # The authenticator app (1.30): its key, encrypted like the SMTP password; when it was set up; and the
    # last 30-second step accepted, so one code cannot be used twice.
    totp_secret_enc = models.TextField(blank=True)
    totp_confirmed_at = models.DateTimeField(null=True, blank=True)
    totp_last_step = models.BigIntegerField(default=0)
    # The administrator password from the server settings (ADMIN_PASSWORD) last applied to this account, as
    # a keyed one-way hash (1.34.4): a new value in .env is applied at the next start, the same value is not
    # applied again, so a password the person chose in the application is kept across restarts.
    env_password_digest = models.CharField(max_length=64, blank=True)

    def __str__(self) -> str:
        return f"{self.user} password set {self.password_changed_at:%Y-%m-%d}"

    @classmethod
    def of(cls, user) -> "AccountSecurity":
        # An account seen for the first time starts counting now, so switching expiry on never locks
        # everybody out at once.
        obj, _ = cls.objects.get_or_create(user=user)
        return obj


class LeaderDelegation(models.Model):
    """
    A work group leader away for a while names a delegate, who decides on the group's tasks and links in
    the leader's place from `starts_on` to `ends_on` (both included, Riyadh dates). The delegate approves
    and rejects only: editing the register stays with the group. The leader keeps their own rights.
    Cancelling ends it at once; past and cancelled delegations stay as a record.
    """

    work_group = models.ForeignKey("masterdata.WorkGroup", on_delete=models.CASCADE, related_name="delegations")
    leader = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="delegations_given")
    delegate = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="delegations_received"
    )
    starts_on = models.DateField()
    ends_on = models.DateField()
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-starts_on", "-id"]
        indexes = [models.Index(fields=["delegate", "starts_on", "ends_on"])]

    def __str__(self) -> str:
        return f"{self.delegate} for {self.leader} ({self.work_group}) {self.starts_on}–{self.ends_on}"

    @property
    def state(self) -> str:
        today = timezone.localdate()
        if self.cancelled_at:
            return "cancelled"
        if self.ends_on < today:
            return "ended"
        if self.starts_on > today:
            return "upcoming"
        return "active"

    @classmethod
    def active(cls):
        today = timezone.localdate()
        return cls.objects.filter(cancelled_at__isnull=True, starts_on__lte=today, ends_on__gte=today)


class UserActivity(models.Model):
    """
    One row per person per day they used the application (1.34): when they were last active that day and how
    many times they signed in. Written at most every few minutes per person (apps/accounts/activity.py);
    the Usage & adoption page reads it for daily active users and the 7- and 30-day adoption rates.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activity")
    day = models.DateField(db_index=True)
    last_seen = models.DateTimeField()
    sign_ins = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "day"], name="one_activity_row_per_user_day")]
        ordering = ["-day"]

    def __str__(self) -> str:
        return f"{self.user_id} {self.day}"
