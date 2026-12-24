"""
Making sure email works before the System settings page turns it on (1.29).

* check_smtp(): connects to the SMTP server with the settings typed on the page (TLS and sign-in included)
  without sending anything, and says in plain words what went wrong. Outgoing email is switched on only
  after it succeeds.
* send_setup_code() / setup_code_ok(): before the email code at sign-in is switched on, a code goes to the
  administrator's own address and must be typed back. That proves the codes arrive, so nobody is locked out
  by a server that accepts the connection but never delivers.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import smtplib
import socket
import ssl
import time

from django.conf import settings

from . import mail, policy

SETUP_KEY = "mfa_setup"
SETUP_MINUTES = 10
SETUP_TRIES = 5


def check_smtp(host: str, port: int, security: str, user: str, password: str) -> str:
    """'' when the server accepts the connection (and the sign-in, if a user is given); else the reason."""
    host = (host or "").strip()
    if not host:
        return "Enter the SMTP server."
    timeout = min(settings.SMTP["timeout"], 20)
    context = ssl.create_default_context()
    try:
        if security == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        with server:
            server.ehlo()
            if security == "starttls":
                if not server.has_extn("starttls"):
                    return (
                        f"{host} does not offer STARTTLS on port {port}. Choose SSL/TLS for port 465, or None "
                        "only for a server inside your network."
                    )
                server.starttls(context=context)
                server.ehlo()
            if user:
                if not password:
                    return "Enter the password of the sending mailbox."
                server.login(user, password)
        return ""
    except smtplib.SMTPAuthenticationError:
        return (
            "The server refused the user name or password. For Microsoft 365, the mailbox must have "
            "'Authenticated SMTP' turned on, and accounts with MFA need an app password."
        )
    except socket.gaierror:
        return f"The server name {host} was not found. Check the spelling."
    except TimeoutError:
        return (
            f"No answer from {host} on port {port}. Check the port, and that the firewall allows this server "
            "to connect out."
        )
    except ConnectionRefusedError:
        return f"{host} refused the connection on port {port}. Check the port."
    except ssl.SSLError:
        return (
            f"The secure connection to {host} failed. Check the Security choice: port 587 uses STARTTLS, "
            "port 465 SSL/TLS."
        )
    except smtplib.SMTPNotSupportedError:
        return f"{host} does not accept a sign-in on this connection. Check the Security choice."
    except (smtplib.SMTPException, OSError) as exc:
        return f"The connection to {host} failed: {exc.__class__.__name__}."


def _digest(code: str, nonce: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"setup:{nonce}:{code}".encode(), hashlib.sha256).hexdigest()


def send_setup_code(request) -> str:
    """Email a confirmation code to the administrator; '' when sent, else the reason."""
    user = request.user
    if not user.email:
        return "Add an email address to your own account first (User access): the code is sent there."
    if not mail.configured():
        return "Switch on outgoing email first: the code is sent by email."
    code = f"{secrets.randbelow(1_000_000):06d}"
    nonce = secrets.token_hex(8)
    ok = mail.send(
        user.email,
        "Confirm the email code at sign-in",
        [
            "You asked to turn on the email code at sign-in. Enter this code on the System settings page:",
            f"It is valid for {SETUP_MINUTES} minutes. If you did not ask for it, tell IT.",
        ],
        code=code,
    )
    if not ok:
        return "The code could not be sent. Check the email settings and send a test email."
    request.session[SETUP_KEY] = {
        "digest": _digest(code, nonce),
        "nonce": nonce,
        "until": time.time() + SETUP_MINUTES * 60,
        "tries": 0,
        "user": user.pk,
    }
    return ""


def setup_code_ok(request, code: str) -> str:
    """'' when the code matches the one just sent (and forgets it); else the reason."""
    p = request.session.get(SETUP_KEY)
    if not p or p.get("user") != request.user.pk:
        return "Send yourself a code first."
    if time.time() > p["until"]:
        request.session.pop(SETUP_KEY, None)
        return "The code has expired. Send a new one."
    if p["tries"] >= SETUP_TRIES:
        request.session.pop(SETUP_KEY, None)
        return "Too many wrong codes. Send a new one."
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if not hmac.compare_digest(_digest(code, p["nonce"]), p["digest"]):
        p["tries"] += 1
        request.session[SETUP_KEY] = p
        return "That code is not right. Check the latest email."
    request.session.pop(SETUP_KEY, None)
    return ""


def stored_password() -> str:
    return policy.decrypt(policy.fresh().smtp_password_enc)
