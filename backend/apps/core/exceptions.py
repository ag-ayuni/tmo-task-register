"""Consistent JSON errors for the API, including database integrity errors."""

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError, RestrictedError
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

from .security import log_event


def api_exception_handler(exc, context):
    if isinstance(exc, (ProtectedError, RestrictedError)):
        count = len(getattr(exc, "protected_objects", []) or getattr(exc, "restricted_objects", []))
        return Response(
            {"detail": f"This value is still in use by {count} record(s). Change those records first."},
            status=status.HTTP_409_CONFLICT,
        )
    if isinstance(exc, DjangoValidationError):
        # A model or validator rule checked outside a serializer: the same 400 with the field's message.
        data = exc.message_dict if hasattr(exc, "error_dict") else {"detail": " ".join(exc.messages)}
        set_rollback()
        return Response(data, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, IntegrityError):
        # Two people saving the same thing at once (a unique code, a slot): never a 500 with SQL in the log view.
        set_rollback()
        log_event("integrity_error", context.get("request"), level=logging.WARNING, error=type(exc).__name__)
        return Response(
            {"detail": "This record conflicts with one that already exists (it may have just been saved by "
                       "someone else). Reload the page and try again.", "code": "conflict"},
            status=status.HTTP_409_CONFLICT,
        )  # fmt: skip
    response = exception_handler(exc, context)
    request = context.get("request")
    if isinstance(exc, exceptions.NotAuthenticated) and response is not None:
        # A machine-readable reason, so the web app can tell an ended session from a refused action.
        response.data["code"] = "not_authenticated"
    elif isinstance(exc, exceptions.PermissionDenied) and response is not None:
        # OWASP A09: refused actions are logged, so probing for other groups' data shows up in monitoring.
        log_event("permission_denied", request, level=logging.WARNING, status=response.status_code)
    elif isinstance(exc, exceptions.Throttled):
        log_event("throttled", request, level=logging.WARNING)
    return response
