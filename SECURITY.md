# Security

## Reporting a problem
Please do not open a public issue. Email the repository owner with the details and the steps to reproduce.

## Controls by OWASP Top 10 (2021) category

Each control names the file where it lives, so it can be reviewed and tested. Security comments in the
code use the same category names (for example `OWASP A07`).

### A01 Broken Access Control
- Every API endpoint requires a signed-in user (`DEFAULT_PERMISSION_CLASSES`); anything else is opt-in.
- Role and work-group rules live in one module, `backend/apps/accounts/roles.py`, and are applied to every write, including object-level checks: team roles (one per work group), work group leaders, task status and the Master Plan lock.
- Row-level visibility: a team reads only its own register in full, and of other work groups only the records shared with it (`backend/apps/register/visibility.py`). Records outside a user's view answer 404, so their existence is not revealed.
- The Master Plan is limited to Admins, the TMO and Global Viewers; changes to a group's tasks to its *Team Focal Point* and *Team Leader* (a *Team Member* only reads them); leader decisions (including removing a link from another group's task) to the holder of the group's *Team Leader* role; backups and the API description (`/api/docs/`) to Administrators. `API_DOCS_ENABLED=false` removes the API description entirely.
- The web app hides controls the user cannot use, but the API always decides.

### A02 Cryptographic Failures
- Passwords hashed with Argon2id; older PBKDF2 hashes are upgraded at the next sign-in. Backups contain hashes only, never passwords.
- In production: HTTPS redirect, HSTS (optionally with preload, `DJANGO_HSTS_PRELOAD`), `Secure` cookies.
- On HTTPS the cookies are named `__Host-sessionid` and `__Host-csrftoken`: browsers then accept them only when `Secure`, for the whole site and without a `Domain`, so a neighbouring sub-domain cannot plant or overwrite them.
- Database connections can require TLS (`DB_SSLMODE=require`).
- Both cookies are `HttpOnly` (1.38.1): no script can read them. The web app receives the CSRF token in the `X-CSRFToken` response header and keeps it in memory only.

### A03 Injection
- All database access goes through the Django ORM (parameterised queries); there is no raw SQL built from input.
- React escapes everything it renders; the app uses no `dangerouslySetInnerHTML`, `eval` or inline scripts, and the Content-Security-Policy forbids inline scripts.
- **Authenticator app at sign-in (1.30):** TOTP (RFC 6238, SHA-1, 6 digits, 30 s, ±1 step), keys stored encrypted with Fernet from the secret key, a used step refused (replay), five wrong codes end the attempt and count for the lockout. Turning it on needs the administrator's own app set up first; resets and set-ups are audited. First set-up happens after the password (and the email code, when on), so an account whose password leaks before its owner has set up the app is exposed until they do: turn the switch on with the email code also on, or ask everyone to set up the app from the account menu first.
- **Excel export:** text typed by users (task names, notes) that starts with `=`, `+`, `-` or `@` is written as a text cell, never a formula, so opening the export cannot run a formula (`backend/apps/backup/excel.py`).
- Security log lines are built from single tokens, so a crafted user name cannot forge log entries (`backend/apps/core/security.py`).
- **Malformed input (1.32):** detail URLs only match numeric ids (`apps/core/params.IdRouter`), numeric query parameters are read with `int_param`, and model validation and integrity errors are turned into 400 and 409 answers with plain messages (`apps/core/exceptions.py`). `tests/test_malformed_input.py` sends malformed ids, parameters and bodies to every endpoint and requires a 4xx answer.

### A04 Insecure Design
- Data validation on save: dates inside the register's range, finish on or after start, activities inside their task's dates and after their predecessors, task numbers in the `HCM-T012` form (`backend/apps/register/validation.py`).
- Request size limits: 2 MB for ordinary requests (Django and nginx); only the restore upload accepts up to 50 MB, and only a `.json` file.
- **Rate limits (1.34.2): off by default**, so sign-ins and page visits are never refused when a whole office shares one internet address. Password guessing is stopped per account by the sign-in lockout (System settings, 5 wrong passwords by default), and each code step allows 5 tries. A limit per client address can be turned on with `THROTTLE_LOGIN`, `THROTTLE_LOGIN_CODE`, `THROTTLE_ANON` and `THROTTLE_USER` (e.g. `30/min`); with a reverse proxy, also set `DJANGO_NUM_PROXIES`. Browser error reports keep 30 per hour.
- **Required password change (1.34):** an administrator can require new passwords from everyone or chosen accounts (`must_change_password`); `SessionLifetimeMiddleware` answers `password_change_required` to every other API call until the person changes it. Audited, and logged as `password_change_required`.
- **Usage data (1.34):** the Usage & adoption page is for administrators only. It records per person and day only the last activity time and the number of sign-ins (`UserActivity`), never pages or content. The CSV export prefixes cells that start with `= + - @` (CSV injection).
- **Reset task data (1.33)** deletes every task: administrators only, the typed phrase `RESET TASKS` plus the administrator's password (re-authentication), a restore point taken first, one transaction, an audit entry and a security-log event (`task_reset`, or `task_reset_refused` for a wrong password).
- A restore needs a dry run first and the typed word `RESTORE`; a restore point of the current data is kept automatically, and the restore is atomic.
- Rate limits: 60 requests a minute for anonymous clients, 10 sign-in attempts a minute per client, 1,200 requests a minute per user.

### A05 Security Misconfiguration
- `DEBUG` is off by default and `DJANGO_SECRET_KEY` is required whenever it is off. CI runs `manage.py check --deploy`.
- CI runs the static security scanner **Bandit** on the backend (`bandit -r apps config -ll`, failing on medium and high findings). Reviewed false positives (labels that contain the word "password", an empty-string reset) carry `# nosec <rule>` on their line with the reason.
- Response headers on every API answer (`backend/apps/core/middleware.py`): `Content-Security-Policy: default-src 'none'`, `Cache-Control: no-store` (register data and user details are not kept in browser or proxy caches), `Permissions-Policy`, `Cross-Origin-Resource-Policy`, plus Django's `X-Frame-Options: DENY`, `X-Content-Type-Options`, `Referrer-Policy` and `Cross-Origin-Opener-Policy`.
- The web app is served with a strict Content-Security-Policy (`default-src 'self'`, no inline scripts, `frame-ancestors 'none'`), by nginx in Docker (`frontend/docker/security-headers.conf`) and by the static site on Render (`render.yaml`). Fonts are self-hosted, so no third-party origin is needed.
- nginx hides its version; containers run as non-root with read-only file systems and no Linux capabilities.
- The trial-user hint on the sign-in page shows only in development builds.

### A06 Vulnerable and Outdated Components
- Python dependencies pinned in `requirements.txt`; npm dependencies locked in `package-lock.json`.
- CI job *Dependencies* runs `pip-audit --strict` and `npm audit --omit=dev` and fails the build on a known vulnerability. Dependabot proposes updates every week.
- Known, accepted: `picomatch` (a build-time dependency of Vite and the linter) has a ReDoS advisory without a fixed release. It only matches the project's own file patterns at build time and is never part of the shipped app.

### A07 Identification and Authentication Failures
- **Account lockout (System settings, 1.31):** on by default: **5** failed sign-ins (wrong passwords or codes) lock the **account from anywhere** for **24 hours**; the number (3, 5, 10), the time (15 minutes, 1 hour, 24 hours, or until an administrator unlocks it) and the scope (the account from anywhere, or only from the address the failures came from, with the account still locked after 4 × as many failures from anywhere) are settings with an on/off switch. The right password is refused while locked, and unknown user names lock the same way, so nothing reveals which accounts exist. **Administrators unlock** an account at once on User access (Edit → Password and sign-in → Unlock), which also shows when the lock ends; the filter *Locked* lists them. Locks are kept in the shared database cache, so all server workers see them; the check sits in the authentication backend, so it also guards the Django admin sign-in. Trade-off of the account scope: anyone who knows a user name can lock that account; the address scope avoids that.
- **Password rules (System settings):** at least **12** characters (on/off, 8–16) and, since 1.31, **complexity** (on/off): upper- and lower-case letters, a number and a special character; plus Django's checks against common passwords, digits only and similarity to the person's name. Temporary passwords from User access always meet the rules.
- A failed sign-in shows the same message whatever went wrong, and the form clears the password.
- Passwords: at least 12 characters by default (System settings › Minimum password length, 8–16, switchable), not common, not all digits, not similar to the user name, and different from the current one. Optional **password expiry** (60/90/180 days): until a new one is chosen, the API answers only the sign-in, sign-out, "me" and password calls (`password_change_required`). Passwords set by an administrator (new account, reset) are temporary and must be changed at the next sign-in.
- Sessions: server-side, in an `HttpOnly`, `SameSite=Lax` cookie, never in browser storage. The session key changes at sign-in (no session fixation). A session ends after 60 idle minutes and at the latest 10 hours after sign-in by default (System settings › Automatic sign-out: 15 minutes–8 hours idle, 8 hours–7 days in total, each switchable; never more than 8 days), and when the browser closes; the web app then returns to the sign-in page with a notice.
- CSRF protection on every state-changing request, including sign-out.
- **Initial passwords (1.36):** accounts that have not signed in yet get the initial password from the settings (`INITIAL_USER_PASSWORD`, or `DEMO_USER_PASSWORD`). It may be short, but it is marked "must change": until the person sets a password that passes the rules, the server answers only the password calls. Only an HMAC of the value is stored. Microsoft Entra ID sign-in was removed in 1.36.
- The SMTP password entered on the System settings page is stored encrypted (Fernet, key derived from `DJANGO_SECRET_KEY`) and never returned by the API.
- User access (accounts and roles) is for administrators only; an administrator cannot remove their own Admin role or deactivate themselves, and one active administrator always remains. Unlocking clears the failed sign-ins of the account from every address.
- **Optional email code at sign-in** (multi-factor, off by default; Configuration › Sign-in security, administrators only): after a correct password a 6-digit code is emailed; the user is not signed in until it is entered. Only a keyed hash (HMAC-SHA256 with the secret key) of the code is kept, in the server-side session; codes expire (10 minutes by default), work once, and 5 wrong codes end the attempt and count as failed sign-ins for the lockout. New codes at most every 30 seconds and 5 times per attempt; the code step can have its own rate limit (`THROTTLE_LOGIN_CODE`, off by default). Turning it on or off is recorded in the audit trail; `manage.py signin_code off` is the server-side way back.

- **API access (1.45):** other systems use an API client created by an administrator (System › API access): a client ID and a 256-bit secret shown once and kept only as a SHA-256 fingerprint; it acts as a chosen non-administrator account (its rights, never more), read only or read and write, valid for at most 365 days, optionally from listed IP addresses only. The client exchanges its ID and secret (`POST /api/integrations/token/`, rate-limited to 30 a minute, one answer for every failure, constant-time comparison) for a one-hour Bearer token, also kept only as a fingerprint. Tokens never reach the sign-in, account or API access endpoints; read-only clients cannot change anything. Revoking a client or giving it a new secret stops its tokens at once; every action is in the audit trail; API clients are not in backups and are removed by a restore.

### A08 Software and Data Integrity Failures
- Backups are parsed as data (JSON, no code). A checksum detects edited or damaged files, only known tables are accepted, and a backup without an active administrator is refused.
- CI builds the images from the locked dependency files; GitHub Actions run with read-only repository permissions.

### A09 Security Logging and Monitoring Failures
- The `security` logger writes one key=value line per event: `login`, `login_failed`, `account_locked`, `login_refused_locked`, `logout`, `session_expired`, `permission_denied`, `throttled`, `backup_export`, `excel_export`, `backup_restore`, with user, client address, method and path. Passwords, session keys and tokens are never logged.
- **Change password** (menu): asks for the current password, applies the password rules, keeps the session signed in, is rate-limited like sign-in, and is recorded in the audit trail and the security log. Accounts created from the member list have no usable password unless `INITIAL_USER_PASSWORD` (or, on a demo, `DEMO_USER_PASSWORD`) is set.
- The **audit trail** records every create, update, delete, status change, decision, sign-in, sign-out, failed sign-in and Django admin change, with the field values before and after, the user, address, browser and request. Admins, the TMO and the committee read it in full (filters, CSV export); other users see only their own actions.
- The **System issues** page (Admins only) stores server errors with tracebacks, errors in users' browsers, and security warnings, grouped by problem, with resolve / reopen. Kept for `SYSTEM_EVENT_RETENTION_DAYS` (90). Browser reports need a signed-in user and are limited to 30 an hour each; their text is stored and shown as text, never run.
- Behind a reverse proxy set `DJANGO_NUM_PROXIES` (1 for the Docker nginx, 2 with Caddy in front) so logs, rate limits and lockouts see the real client address.

### A10 Server-Side Request Forgery
- The server never fetches a URL supplied by a user. Its only outbound calls are to the email server configured by the administrator.

## Before going live
- [ ] `SEED_DEMO=false`, and trial users removed (or deactivated); if the database was used for a trial, *System settings › Reset task data*
- [ ] `ADMIN_PASSWORD` removed from the environment once the administrator has signed in and changed it
- [ ] Unique `DJANGO_SECRET_KEY` and database password, kept in a secret store
- [ ] HTTPS settings on: `DJANGO_SECURE_COOKIES`, `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_HSTS_SECONDS`
- [ ] Real `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`
- [ ] `DJANGO_NUM_PROXIES` matches the proxies in front of the API
- [ ] Security log lines collected by the monitoring tool, with an alert on `account_locked` and repeated `permission_denied`
- [ ] Consider `API_DOCS_ENABLED=false` if the API description is not needed
- [ ] Database backups set up and tested; application backups stored in an access-controlled location

## Web application scan, 26 Nov 2026 (fixed in 1.38.1)

The five medium findings of the Qualys WAS scan of the Render deployment:

| QID | Finding | Fix |
|---|---|---|
| 150622 | Suspected path manipulation: the Django admin sign-in page `/admin/login/` was public | The Django admin site is off by default and `/admin/` answers 404. Administrators can switch it on and off in **System settings › Django admin site** (1.38.2; audited); `DJANGO_ADMIN_ENABLED=true/false` on the server fixes it and locks the switch. All everyday administration is in the application. |
| 153006 | Password submission in GET request: the sign-in form had no `method` | Every form declares `method="post"`; the web app sends the password as JSON in a POST body, and the API accepts the sign-in only by POST. |
| 150123 | Cookie without `HttpOnly`: `__Host-csrftoken` | `CSRF_COOKIE_HTTPONLY = True`. The token travels in the `X-CSRFToken` response header and stays in memory; a request refused because the token was renewed in another tab is retried once with a fresh token. |
| 150112 | Sensitive form field has not disabled autocomplete | `autocomplete="off"` on the sign-in form and on every password field. Modern browsers may still offer their password manager; people on shared computers should not save passwords. |
| 150476 | Cookies issued without user consent | No cookie is set before the person signs in: the status call made when a page opens no longer issues the CSRF cookie; the token (and its cookie) is fetched only when the sign-in form is submitted. The sign-in page states that only two strictly necessary cookies are used (session and CSRF protection), with no tracking or analytics. |

The scan also listed a 503 from `/api/auth/csrf/` (information gathered): the API was starting or being redeployed during the scan; the web app retries such replies while the server starts.
