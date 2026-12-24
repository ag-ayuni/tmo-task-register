"""
Usage & adoption (1.34, administrators only), and requiring new passwords at the next sign-in.

GET  /api/auth/usage/                       who is signed in now, each person's last sign-in and last
                                            activity, adoption rates and daily active users.
POST /api/auth/users/require-password-change/
     {"scope": "all" | "selected", "ids": [...], "include_me": false}   mark accounts: change at next sign-in
     {"scope": "cancel"}                    clear the mark from every account that has not changed yet

End users are the active accounts that are not administrators. Adoption = end users who have signed in at
least once; active = used the application in the last 7 / 30 days (from the activity rows, and the
last sign-in for the time before activity was recorded).
"""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import audit
from apps.core.security import log_event

from . import activity
from .models import AccountSecurity, UserActivity
from .roles import ADMIN, LEADER_SUFFIX, MEMBER_SUFFIX, TEAM_SUFFIX, is_admin, roles_of

DAYS = 30


def _pct(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def _group_codes(roles: list[str], member_codes: set[str]) -> list[str]:
    """Work groups of a person: from their team roles ("ICT Team Leader") and their member rows."""
    codes = set(member_codes)
    for role in roles:
        for suffix in (LEADER_SUFFIX, MEMBER_SUFFIX, TEAM_SUFFIX):
            if role.endswith(suffix):
                codes.add(role[: -len(suffix)].strip())
                break
    return sorted(codes)


def _admin_only(request) -> None:
    if not is_admin(request.user):
        raise PermissionDenied("Only administrators see usage and adoption.")


class UsageView(APIView):
    @extend_schema(responses={200: dict})
    def get(self, request):
        _admin_only(request)
        User = get_user_model()
        now = timezone.now()
        today = timezone.localdate()
        since30 = today - timedelta(days=DAYS - 1)
        since7 = today - timedelta(days=6)

        users = list(
            User.objects.filter(is_active=True)
            .prefetch_related("groups", "memberships__work_group")
            .order_by("first_name", "last_name", "username")
        )
        acts = {
            r["user_id"]: r
            for r in UserActivity.objects.filter(day__gte=since30)
            .values("user_id")
            .annotate(
                days=Count("id"),
                sign_ins=Sum("sign_ins"),
                last_seen=Max("last_seen"),
                days7=Count("id", filter=Q(day__gte=since7)),
            )
        }
        last_seen_ever = dict(
            UserActivity.objects.values("user_id").annotate(m=Max("last_seen")).values_list("user_id", "m")
        )
        live = activity.online()

        def last_active(u):
            values = [v for v in (last_seen_ever.get(u.pk), u.last_login) if v]
            return max(values) if values else None

        rows = []
        for u in users:
            roles = sorted(roles_of(u))
            a = acts.get(u.pk, {})
            seen = last_active(u)
            on = live.get(u.pk)
            rows.append({
                "id": u.pk,
                "username": u.get_username(),
                "name": u.get_full_name() or u.get_username(),
                "roles": roles,
                "groups": _group_codes(roles, {m.work_group.code for m in u.memberships.all()}),
                "admin": u.is_superuser or ADMIN in roles,
                "last_login": u.last_login,
                "last_active": seen,
                "days_active_30": a.get("days", 0),
                "sign_ins_30": a.get("sign_ins", 0) or 0,
                "active_7": bool(a.get("days7")) or bool(seen and seen.date() >= since7),
                "active_30": bool(a) or bool(seen and seen.date() >= since30),
                "online": bool(on),
                "online_since": on["since"] if on else None,
                "last_request": on["last_request"] if on else None,
                "sessions": on["sessions"] if on else 0,
            })  # fmt: skip

        end = [r for r in rows if not r["admin"]]
        ever = sum(1 for r in end if r["last_login"])
        a7 = sum(1 for r in end if r["active_7"])
        a30 = sum(1 for r in end if r["active_30"])
        summary = {
            "end_users": len(end),
            "accounts": len(rows),
            "signed_in_ever": ever,
            "never_signed_in": len(end) - ever,
            "adoption_rate": _pct(ever, len(end)),
            "active_7": a7,
            "active_7_rate": _pct(a7, len(end)),
            "active_30": a30,
            "active_30_rate": _pct(a30, len(end)),
            "online_now": len(live),
            "sign_ins_30": sum(r["sign_ins_30"] for r in rows),
        }

        # Daily active people and sign-ins, every day of the period (days without use count 0).
        per_day = {
            d["day"]: d
            for d in UserActivity.objects.filter(day__gte=since30).values("day")
            .annotate(users=Count("user", distinct=True), sign_ins=Sum("sign_ins"))
        }  # fmt: skip
        daily = []
        for i in range(DAYS):
            d = since30 + timedelta(days=i)
            v = per_day.get(d, {})
            daily.append({"date": d.isoformat(), "users": v.get("users", 0), "sign_ins": v.get("sign_ins", 0) or 0})

        # By work group: the end users who belong to it (team roles or member rows).
        from apps.masterdata.models import WorkGroup

        names = dict(WorkGroup.objects.values_list("code", "name"))
        by_group = []
        for code in sorted({c for r in end for c in r["groups"]}):
            members = [r for r in end if code in r["groups"]]
            n = len(members)
            e = sum(1 for r in members if r["last_login"])
            act = sum(1 for r in members if r["active_30"])
            by_group.append(
                {"code": code, "name": names.get(code, code), "accounts": n, "signed_in_ever": e,
                 "active_30": act, "adoption_rate": _pct(e, n), "active_30_rate": _pct(act, n)}
            )  # fmt: skip

        # By role (a person with several roles counts in each); work-group roles are counted by their kind
        # (all Team Leaders together, and so on), so the table stays short.
        def kind(role: str) -> str:
            for suffix, label in ((LEADER_SUFFIX, "Team Leaders"), (TEAM_SUFFIX, "Focal Points"),
                                  (MEMBER_SUFFIX, "Team Members")):  # fmt: skip
                if role.endswith(suffix):
                    return label
            return role

        roles: dict[str, dict] = {}
        for r in end:
            for role in sorted({kind(x) for x in r["roles"]}) or ["No role"]:
                x = roles.setdefault(role, {"role": role, "accounts": 0, "signed_in_ever": 0, "active_30": 0})
                x["accounts"] += 1
                x["signed_in_ever"] += bool(r["last_login"])
                x["active_30"] += r["active_30"]
        by_role = [{**x, "adoption_rate": _pct(x["signed_in_ever"], x["accounts"])}
                   for x in sorted(roles.values(), key=lambda x: -x["accounts"])]  # fmt: skip

        return Response({
            "generated_at": now,
            "period_days": DAYS,
            "summary": summary,
            "daily": daily,
            "by_group": by_group,
            "by_role": by_role,
            "users": rows,
        })  # fmt: skip


class RequireChangeSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=["all", "selected", "cancel"])
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, max_length=5000)
    include_me = serializers.BooleanField(required=False, default=False)


class RequirePasswordChangeView(APIView):
    """
    Everyone (or the accounts chosen) must set a new password at the next sign-in. Accounts with no password
    yet are left out. People signed in now are asked at their next action (the server holds back every other
    call until they change it).
    """

    @extend_schema(request=RequireChangeSerializer, responses={200: dict})
    def post(self, request):
        _admin_only(request)
        form = RequireChangeSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        scope = form.validated_data["scope"]
        if scope == "cancel":
            n = AccountSecurity.objects.filter(must_change_password=True).update(must_change_password=False)
            audit.record(request.user, "update", "User", label="All accounts",
                         summary=f"Required password change cancelled for {n} accounts")  # fmt: skip
            log_event("password_change_required_cancelled", request, accounts=n)
            return Response({"marked": 0, "cancelled": n, "skipped_no_password": 0})

        User = get_user_model()
        qs = User.objects.filter(is_active=True)
        if scope == "selected":
            ids = form.validated_data.get("ids") or []
            if not ids:
                return Response({"ids": ["Choose at least one account."]}, status=status.HTTP_400_BAD_REQUEST)
            qs = qs.filter(pk__in=ids)
        if not form.validated_data["include_me"]:
            qs = qs.exclude(pk=request.user.pk)
        no_password = qs.filter(password__startswith="!")  # no usable password yet  # nosec B106
        skipped = no_password.count()
        users = list(qs.exclude(pk__in=no_password.values("pk")))
        with transaction.atomic():
            for u in users:
                sec = AccountSecurity.of(u)
                if not sec.must_change_password:
                    sec.must_change_password = True
                    sec.save(update_fields=["must_change_password"])
            audit.record(request.user, "update", "User",
                         label="All accounts" if scope == "all" else f"{len(users)} accounts",
                         summary=f"New password required at the next sign-in for {len(users)} accounts")  # fmt: skip
        log_event("password_change_required", request, accounts=len(users), scope=scope)
        return Response({"marked": len(users), "cancelled": 0, "skipped_no_password": skipped})
