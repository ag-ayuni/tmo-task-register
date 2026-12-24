"""Errors raised outside serializers still reach the web app as readable JSON (1.32)."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from rest_framework.test import APIRequestFactory

from apps.core.exceptions import api_exception_handler


def _ctx():
    return {"request": APIRequestFactory().post("/api/tasks/")}


def test_model_validation_error_is_a_400_with_the_field(db):
    r = api_exception_handler(ValidationError({"code": ["Use letters and digits only."]}), _ctx())
    assert r.status_code == 400 and r.data == {"code": ["Use letters and digits only."]}
    r = api_exception_handler(ValidationError("The finish date is before the start."), _ctx())
    assert r.status_code == 400 and "finish date" in r.data["detail"]


def test_integrity_error_is_a_409_that_says_what_to_do(db):
    r = api_exception_handler(IntegrityError("duplicate key value violates unique constraint"), _ctx())
    assert r.status_code == 409 and r.data["code"] == "conflict"
    assert "duplicate key" not in r.data["detail"] and "Reload" in r.data["detail"]
