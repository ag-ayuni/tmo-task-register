"""
Usage tracking for the Usage & adoption page (1.34, administrators only).

* touch(user): called by the session middleware on every signed-in request; writes the person's row for
  today at most once every TOUCH_SECONDS (a cache key keeps the rest to a cache read), so it costs nothing
  noticeable per request.
* signed_in(user): the user_logged_in signal; counts the sign-in on today's row.
* online(): who has a live session now, read from the sessions themselves (their last request time and
  start), so it is right even across several servers.
Nothing is recorded about what a person looks at: only that they used the application, and when.
"""

from __future__ import annotations

import time
from datetime import datetime

from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.db.models import F
from django.utils import timezone

TOUCH_SECONDS = 300


def _today():
    return timezone.localdate()


def touch(user) -> None:
    key = f"activity:{user.pk}:{_today().isoformat()}"
    if cache.get(key):
        return
    cache.set(key, 1, TOUCH_SECONDS)
    from .models import UserActivity

    now = timezone.now()
    # Insert-or-ignore, then update: two requests at once never collide on (user, day).
    UserActivity.objects.bulk_create([UserActivity(user=user, day=_today(), last_seen=now)], ignore_conflicts=True)
    UserActivity.objects.filter(user=user, day=_today()).update(last_seen=now)


def signed_in(sender, request, user, **kwargs) -> None:
    from .models import UserActivity

    now = timezone.now()
    UserActivity.objects.bulk_create([UserActivity(user=user, day=_today(), last_seen=now)], ignore_conflicts=True)
    UserActivity.objects.filter(user=user, day=_today()).update(sign_ins=F("sign_ins") + 1, last_seen=now)
    cache.set(f"activity:{user.pk}:{_today().isoformat()}", 1, TOUCH_SECONDS)


def online() -> dict[int, dict]:
    """{user id: {"since": datetime, "last_request": datetime, "sessions": n}} for live sessions."""
    from apps.core.middleware import LAST_SEEN

    from . import policy
    from .signals import SESSION_STARTED

    s = policy.current()
    now = time.time()
    idle = s.idle_timeout_minutes * 60 if s.idle_timeout_enabled else None
    limit = s.session_limit_hours * 3600 if s.session_limit_enabled else None
    out: dict[int, dict] = {}
    for session in Session.objects.filter(expire_date__gt=timezone.now()).only("session_data"):
        try:
            data = session.get_decoded()
        except Exception:  # noqa: S112 - a damaged session row is simply not counted  # nosec B112
            continue
        uid = data.get("_auth_user_id")
        if not uid:
            continue
        seen, started = data.get(LAST_SEEN), data.get(SESSION_STARTED)
        if idle is not None and seen is not None and now - seen > idle:
            continue
        if limit is not None and started is not None and now - started > limit:
            continue
        uid = int(uid)
        tz = timezone.get_current_timezone()
        row = out.setdefault(uid, {"since": None, "last_request": None, "sessions": 0})
        row["sessions"] += 1
        if started and (row["since"] is None or started < row["since"].timestamp()):
            row["since"] = datetime.fromtimestamp(started, tz)
        if seen and (row["last_request"] is None or seen > row["last_request"].timestamp()):
            row["last_request"] = datetime.fromtimestamp(seen, tz)
    return out
