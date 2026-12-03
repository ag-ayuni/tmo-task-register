"""API access (1.45): the token endpoint for other systems, and the clients page for administrators."""

from __future__ import annotations

import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import roles
from apps.core import audit
from apps.core.permissions import IsAdministrator
from apps.core.security import client_ip

from .models import ApiClient, ApiToken, digest

MAX_DAYS = 365


def _person(u) -> str:
    return (u.get_full_name() or u.username) if u else ""


def client_row(c: ApiClient) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "description": c.description,
        "client_id": c.client_id,
        "secret_hint": c.secret_hint,
        "user": c.user_id,
        "user_name": _person(c.user),
        "username": c.user.username,
        "access": c.access,
        "allowed_ips": c.allowed_ips,
        "expires_at": c.expires_at,
        "created_at": c.created_at,
        "created_by": _person(c.created_by),
        "secret_changed_at": c.secret_changed_at,
        "revoked_at": c.revoked_at,
        "revoked_by": _person(c.revoked_by),
        "last_used_at": c.last_used_at,
        "last_used_ip": c.last_used_ip,
        "state": c.state,
    }


class ClientSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    description = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    user = serializers.IntegerField()
    access = serializers.ChoiceField(choices=ApiClient.Access.choices)
    expires_on = serializers.DateField()
    allowed_ips = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate_name(self, value):
        value = " ".join(value.split())
        if ApiClient.objects.filter(name__iexact=value).exists():
            raise ValidationError("An API client with this name already exists.")
        return value

    def validate_user(self, value):
        user = get_user_model().objects.filter(pk=value, is_active=True).first()
        if user is None:
            raise ValidationError("Choose an active user account.")
        if roles.is_admin(user) or user.is_superuser:
            raise ValidationError("An API client cannot act as an administrator: choose an account with only the "
                                  "rights the other system needs.")  # fmt: skip
        return user

    def validate_expires_on(self, value):
        today = timezone.localdate()
        if value <= today:
            raise ValidationError("Choose a date after today.")
        if (value - today).days > MAX_DAYS:
            raise ValidationError(f"An API client is valid for at most {MAX_DAYS} days.")
        return value

    def validate_allowed_ips(self, value):
        from ipaddress import ip_address

        parts = [p.strip() for p in value.split(",") if p.strip()]
        for p in parts:
            try:
                ip_address(p)
            except ValueError as exc:
                raise ValidationError(f"{p} is not an IP address.") from exc
        return ", ".join(parts)


def _end_of(day):
    return timezone.make_aware(timezone.datetime.combine(day, timezone.datetime.max.time().replace(microsecond=0)))


def _session_only(request):
    """The page is for administrators signed in to the app, never for an API client."""
    if isinstance(request.auth, ApiToken):
        raise PermissionDenied("API clients cannot manage API access.")


class ClientListView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(responses={200: dict}, summary="API clients (administrators)")
    def get(self, request):
        _session_only(request)
        qs = ApiClient.objects.select_related("user", "created_by", "revoked_by")
        users = get_user_model().objects.filter(is_active=True, is_superuser=False).order_by("first_name", "username")
        candidates = [{"id": u.id, "name": _person(u), "username": u.username} for u in users if not roles.is_admin(u)]
        return Response({"clients": [client_row(c) for c in qs], "users": candidates,
                         "token_lifetime_seconds": ApiToken.LIFETIME_SECONDS, "max_days": MAX_DAYS})  # fmt: skip

    @extend_schema(request=ClientSerializer, responses={201: dict}, summary="Create an API client")
    def post(self, request):
        _session_only(request)
        s = ClientSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        secret = ApiClient.new_secret()
        c = ApiClient(
            name=d["name"], description=d["description"], user=d["user"], access=d["access"],
            allowed_ips=d["allowed_ips"], expires_at=_end_of(d["expires_on"]), created_by=request.user,
        )  # fmt: skip
        c.set_secret(secret)
        c.save()
        audit.record(request.user, "create", "ApiClient", c,
                     f"API client {c.name} created: acts as {c.user.username}, {c.get_access_display().lower()}, "
                     f"valid until {d['expires_on']:%Y-%m-%d}")  # fmt: skip
        return Response({**client_row(c), "client_secret": secret}, status=status.HTTP_201_CREATED)


class ClientActionView(APIView):
    permission_classes = [IsAdministrator]

    def _client(self, pk) -> ApiClient:
        c = ApiClient.objects.select_related("user", "created_by", "revoked_by").filter(pk=pk).first()
        if c is None:
            from django.http import Http404

            raise Http404
        return c

    @extend_schema(
        request=None,
        responses={200: dict},
        operation_id="integrations_client_action",
        summary="Revoke, renew the secret of, or extend an API client",
    )
    def post(self, request, pk: int, action: str):
        _session_only(request)
        c = self._client(pk)
        out: dict = {}
        with transaction.atomic():
            if action == "revoke":
                if c.revoked_at:
                    raise ValidationError({"detail": "This API client is already revoked."})
                c.revoked_at, c.revoked_by = timezone.now(), request.user
                c.save(update_fields=["revoked_at", "revoked_by"])
                c.tokens.all().delete()
                summary = f"API client {c.name} revoked; its access tokens stop working now"
            elif action == "new-secret":
                if c.state != "active":
                    raise ValidationError({"detail": "Only an active API client gets a new secret."})
                secret = ApiClient.new_secret()
                c.set_secret(secret)
                c.secret_changed_at = timezone.now()
                c.save(update_fields=["secret_hash", "secret_hint", "secret_changed_at"])
                c.tokens.all().delete()
                out["client_secret"] = secret
                summary = f"API client {c.name}: new secret; the old secret and its tokens stop working"
            elif action == "extend":
                if c.revoked_at:
                    raise ValidationError({"detail": "A revoked API client cannot be extended: create a new one."})
                f = serializers.DateField().to_internal_value(request.data.get("expires_on"))
                ClientSerializer().validate_expires_on(f)
                c.expires_at = _end_of(f)
                c.save(update_fields=["expires_at"])
                summary = f"API client {c.name} valid until {f:%Y-%m-%d}"
            else:
                raise ValidationError({"detail": "Unknown action."})
            audit.record(request.user, "update", "ApiClient", c, summary)
        return Response({**client_row(c), **out})

    @extend_schema(
        responses={204: None},
        operation_id="integrations_client_delete",
        summary="Delete a revoked or expired API client",
    )
    def delete(self, request, pk: int, action: str = ""):
        _session_only(request)
        c = self._client(pk)
        if c.state == "active":
            raise ValidationError({"detail": "Revoke the API client before deleting it."})
        audit.record(request.user, "delete", "ApiClient", c, f"API client {c.name} deleted")
        c.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClientDeleteView(ClientActionView):
    http_method_names = ["delete", "options"]


class ClientDoView(ClientActionView):
    http_method_names = ["post", "options"]


class TokenView(APIView):
    """Client ID + secret -> a one-hour access token. No session, no CSRF: other systems call it."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = "api_token"

    @extend_schema(
        request=inline_serializer(
            "TokenRequest", {"client_id": serializers.CharField(), "client_secret": serializers.CharField()}
        ),
        responses={
            200: inline_serializer(
                "TokenResponse",
                {
                    "access_token": serializers.CharField(),
                    "token_type": serializers.CharField(),
                    "expires_in": serializers.IntegerField(),
                },
            )
        },
        summary="Get an access token (API clients)",
    )
    def post(self, request):
        cid = str(request.data.get("client_id") or "")[:40]
        secret = str(request.data.get("client_secret") or "")[:200]
        c = ApiClient.objects.select_related("user").filter(client_id=cid).first()
        ip = client_ip(request)
        # One answer for every failure: it does not tell which part was wrong.
        refused = Response({"detail": "Invalid client ID or secret, or the client is not active."},
                           status=status.HTTP_401_UNAUTHORIZED)  # fmt: skip
        if c is None:
            ApiClient(secret_hash="0" * 64).check_secret(secret)  # same work as a real check
            return refused
        if not c.check_secret(secret) or c.state != "active" or not c.user.is_active or not c.ip_allowed(ip):
            return refused
        raw = secrets.token_urlsafe(40)
        now = timezone.now()
        expires = min(now + timedelta(seconds=ApiToken.LIFETIME_SECONDS), c.expires_at)
        ApiToken.objects.filter(expires_at__lt=now).delete()
        ApiToken.objects.create(client=c, token_hash=digest(raw), expires_at=expires, ip=ip or None)
        ApiClient.objects.filter(pk=c.pk).update(last_used_at=now, last_used_ip=ip or None)
        return Response({"access_token": raw, "token_type": "Bearer",
                         "expires_in": int((expires - now).total_seconds()), "expires_at": expires})  # fmt: skip
