"""`Authorization: Bearer <access token>` for API clients (1.45)."""

from __future__ import annotations

from django.utils import timezone
from rest_framework import authentication, exceptions
from rest_framework.permissions import SAFE_METHODS

from apps.core.security import client_ip

from .models import ApiToken, digest

# What an API client can never reach, whatever account it acts as: signing in and out, passwords and
# security settings, and the API access page itself.
BLOCKED_PREFIXES = ("/api/auth/", "/api/integrations/clients")


class BearerTokenAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).split()
        if not header or header[0].lower() != self.keyword.lower().encode():
            return None
        if len(header) != 2:
            raise exceptions.AuthenticationFailed("Send the header as: Authorization: Bearer <access token>.")
        try:
            raw = header[1].decode()
        except UnicodeError as exc:
            raise exceptions.AuthenticationFailed("Invalid access token.") from exc
        token = ApiToken.objects.select_related("client__user").filter(token_hash=digest(raw)).first()
        if token is None or not token.is_valid:
            raise exceptions.AuthenticationFailed("The access token is invalid or has expired: ask for a new one.")
        client, ip = token.client, client_ip(request)
        if not client.ip_allowed(ip):
            raise exceptions.AuthenticationFailed("This API client cannot be used from this address.")
        if not client.user.is_active:
            raise exceptions.AuthenticationFailed("The account this API client acts as is disabled.")
        if request.path.startswith(BLOCKED_PREFIXES):
            raise exceptions.PermissionDenied("API clients cannot use this part of the API.")
        if client.access != client.Access.READ_WRITE and request.method not in SAFE_METHODS:
            raise exceptions.PermissionDenied("This API client is read only.")
        now = timezone.now()
        if not client.last_used_at or (now - client.last_used_at).total_seconds() > 60:
            type(client).objects.filter(pk=client.pk).update(last_used_at=now, last_used_ip=ip or None)
        return client.user, token

    def authenticate_header(self, request):
        # A refused Bearer token answers 401 with WWW-Authenticate; a browser without a session keeps its 403.
        header = authentication.get_authorization_header(request).split()
        return self.keyword if header and header[0].lower() == self.keyword.lower().encode() else None
