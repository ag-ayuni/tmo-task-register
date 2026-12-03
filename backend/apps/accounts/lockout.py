"""
Account lockout after repeated failed sign-ins (OWASP A07: Identification and Authentication Failures).

Set on the System settings page (1.31; before, LOGIN_LOCKOUT_* in the environment):

* on/off;
* how many failed sign-ins lock (5 by default);
* for how long (24 hours by default), or until an administrator unlocks the account on User access;
* what is locked: the account from anywhere (the default, as most policies ask), or the account only
  from the address the failures came from (a stranger then cannot lock a colleague out everywhere; the
  account is still locked from anywhere after 4 × as many failures spread over many addresses).

Counters and locks live in the shared cache (the database cache, so every server worker sees them). A
lock is its own entry, lasting the lock time from the failure that set it; a successful sign-in clears
the counters, not a lock. The same rule applies to user names that do not exist, so the lock message
reveals nothing about which accounts exist. The check sits in the authentication backend, so it also
guards the Django admin sign-in.
"""

import hashlib
import time

from django.core.cache import cache

from . import policy

USER_FACTOR = 4  # address scope: failures from anywhere that still lock the whole account
COUNT_WINDOW = 24 * 3600  # failures are counted over this window when a lock lasts until unlocked


def _hash(*parts: str) -> str:
    # Hashed so user names of any length or character set make safe cache keys.
    return hashlib.sha256("|".join(p.lower() for p in parts).encode()).hexdigest()[:40]


def _key(kind: str, username: str, *parts: str) -> str:
    # The user's generation is part of every key: unlock() moves it on, which drops all their counters and
    # locks (from every address) at once.
    gen = cache.get(f"lockout:gen:{_hash(username)}", 0)
    return f"lockout:{kind}:{gen}:{_hash(username, *parts)}"


def rules() -> dict:
    s = policy.current()
    return {
        "on": s.lockout_enabled,
        "attempts": max(1, s.lockout_attempts),
        "seconds": s.lockout_minutes * 60,  # 0: until an administrator unlocks
        "scope": s.lockout_scope,
    }


def is_locked(username: str, ip: str) -> bool:
    if not username or not rules()["on"]:
        return False
    return bool(cache.get(_key("lock", username)) or cache.get(_key("lock", username, ip)))


def _count(key: str, window: int) -> int:
    # add() starts the window on the first failure; incr() keeps its expiry.
    if cache.add(key, 1, window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.set(key, 1, window)
        return 1


def register_failure(username: str, ip: str) -> bool:
    """Count one failed sign-in; returns True when this failure locks the account."""
    r = rules()
    if not username or not r["on"]:
        return False
    window = r["seconds"] or COUNT_WINDOW
    pair = _count(_key("pair", username, ip), window)
    user = _count(_key("user", username), window)
    until = time.time() + r["seconds"] if r["seconds"] else 0
    timeout = r["seconds"] or None  # None: kept until unlocked
    if r["scope"] == "account":
        if user >= r["attempts"]:
            cache.set(_key("lock", username), until or -1, timeout)
    else:
        if pair >= r["attempts"]:
            cache.set(_key("lock", username, ip), until or -1, timeout)
        if user >= r["attempts"] * USER_FACTOR:
            cache.set(_key("lock", username), until or -1, timeout)
    return is_locked(username, ip)


def reset(username: str, ip: str) -> None:
    """A successful sign-in: forget the failures counted so far (a lock stays until it ends)."""
    cache.delete_many([_key("pair", username, ip), _key("user", username)])


def unlock(username: str) -> None:
    """Clear every failed sign-in and lock for the user name (User access → Unlock)."""
    key = f"lockout:gen:{_hash(username)}"
    cache.set(key, cache.get(key, 0) + 1, None)


def locked_anywhere(username: str) -> bool:
    """Locked for every address (per-address locks are not visible from here)."""
    return rules()["on"] and bool(cache.get(_key("lock", username)))


def locked_until(username: str) -> float | None:
    """When the account-wide lock ends (a timestamp), 0 when only an administrator can end it, else None."""
    v = cache.get(_key("lock", username))
    if not v or not rules()["on"]:
        return None
    return 0 if v == -1 else v


def locks_of(usernames: list[str]) -> dict[str, float | None]:
    """locked_until() for many accounts at once, in two cache reads (the User access list)."""
    if not usernames or not rules()["on"]:
        return dict.fromkeys(usernames)
    gen_keys = {u: f"lockout:gen:{_hash(u)}" for u in usernames}
    gens = cache.get_many(list(gen_keys.values()))
    lock_keys = {u: f"lockout:lock:{gens.get(gen_keys[u], 0)}:{_hash(u)}" for u in usernames}
    locks = cache.get_many(list(lock_keys.values()))
    out: dict[str, float | None] = {}
    for u, key in lock_keys.items():
        v = locks.get(key)
        out[u] = None if not v else (0 if v == -1 else v)
    return out


def describe(seconds: int) -> str:
    if not seconds:
        return "until an administrator unlocks it"
    hours, minutes = divmod(seconds // 60, 60)
    if hours >= 24 and hours % 24 == 0:
        days = hours // 24
        return f"for {days} day{'s' if days > 1 else ''}" if days > 1 else "for 24 hours"
    if hours:
        return f"for {hours} hour{'s' if hours > 1 else ''}"
    return f"for {minutes} minutes"
