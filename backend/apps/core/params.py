"""Reading query parameters safely: a malformed value is treated as absent or refused, never a server error."""

from __future__ import annotations

from rest_framework.routers import DefaultRouter


def int_param(request, name: str) -> int | None:
    """?name=12 -> 12; missing, blank or not a whole number -> None."""
    raw = str(request.query_params.get(name) or "").strip()
    return int(raw) if raw.isdigit() else None


def bad_int_param(request, name: str) -> bool:
    """True when the parameter was given but is not a whole number (the caller returns no rows)."""
    raw = str(request.query_params.get(name) or "").strip()
    return bool(raw) and not raw.isdigit()


class IdRouter(DefaultRouter):
    """A router whose detail URLs only match numeric ids: /api/tasks/abc/ is a 404, not a database error."""

    def get_lookup_regex(self, viewset, lookup_prefix=""):
        if getattr(viewset, "lookup_value_regex", None) is None and getattr(viewset, "lookup_field", "pk") in (
            "pk",
            "id",
        ):
            viewset.lookup_value_regex = r"\d+"
        return super().get_lookup_regex(viewset, lookup_prefix)
