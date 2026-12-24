"""
API access (1.45): other systems connect to the Task Register's REST API with an API client.

An administrator creates a client (System › API access): a name, the user account it acts as (its rights
are that account's rights; never an administrator), read only or read and write, how long it is valid,
and optionally the IP addresses allowed to use it. The system generates a client ID and a client secret
(shown once). The other system exchanges them for an access token valid for one hour:

    POST /api/integrations/token/   {"client_id": "...", "client_secret": "..."}
    -> {"access_token": "...", "token_type": "Bearer", "expires_in": 3600}

and sends it on each call: `Authorization: Bearer <access_token>`. Secrets and tokens are stored only as
SHA-256 hashes; a client can be revoked, or its secret replaced, at any time.
"""

from __future__ import annotations

import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class ApiClient(models.Model):
    class Access(models.TextChoices):
        READ = "read", "Read only"
        READ_WRITE = "read_write", "Read and write"

    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=300, blank=True)
    client_id = models.CharField(max_length=40, unique=True, editable=False)
    secret_hash = models.CharField(max_length=64, editable=False)
    secret_hint = models.CharField(max_length=8, blank=True, editable=False)  # last characters, to recognise it
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="api_clients")
    access = models.CharField(max_length=12, choices=Access.choices, default=Access.READ)
    allowed_ips = models.CharField(max_length=500, blank=True, help_text="Comma-separated; empty = any address")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+", editable=False
    )
    secret_changed_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")  # fmt: skip
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_used_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.client_id})"

    def save(self, *args, **kwargs):
        if not self.client_id:
            self.client_id = "trc_" + secrets.token_hex(12)
        super().save(*args, **kwargs)

    @staticmethod
    def new_secret() -> str:
        return secrets.token_urlsafe(32)

    def set_secret(self, secret: str) -> None:
        self.secret_hash, self.secret_hint = digest(secret), secret[-4:]

    def check_secret(self, secret: str) -> bool:
        return secrets.compare_digest(self.secret_hash, digest(secret or ""))

    @property
    def state(self) -> str:
        if self.revoked_at:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "active"

    def ip_allowed(self, ip: str | None) -> bool:
        allowed = [x.strip() for x in self.allowed_ips.split(",") if x.strip()]
        return not allowed or (ip or "") in allowed


class ApiToken(models.Model):
    """A short-lived access token issued to a client (only its hash is kept)."""

    LIFETIME_SECONDS = 3600

    client = models.ForeignKey(ApiClient, on_delete=models.CASCADE, related_name="tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["expires_at"])]

    def __str__(self) -> str:
        return f"token of {self.client.name} until {self.expires_at:%Y-%m-%d %H:%M}"

    @property
    def is_valid(self) -> bool:
        return self.expires_at > timezone.now() and self.client.state == "active"
