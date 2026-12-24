# Architecture and code layout

```
backend/                      Django project (config/) and four apps
  config/settings.py          All settings from environment variables (django-environ)
  apps/core/                  Audit log, pagination, error handling, health check
  apps/accounts/              roles.py (all permission rules; per group "<CODE> Team Leader / Focal Point / Member"; the readiness flow Draft → Ready → Leader Approved → In Master Plan), role_names.py (1.16 renames), sign-in API, initial passwords
  apps/masterdata/signals.py  Creates, renames and removes a work group's three roles with it
  apps/masterdata/membership.py  Keeps a member's type (Leader / Focal Point / Member) and their account's role in step
  apps/masterdata/initial.py  Loads initial_data/initial_data.json (command load_initial_data)
  apps/masterdata/            Work groups, directions, group members (GroupMember), configurable lists (LookupValue)
  apps/register/              Tasks, activities, partner rows (up to twenty per task), leader decisions, plan progress
    visibility.py             Who sees which tasks and links (teams: own register + shared part only)
    services/checks.py        The automatic check: one place, used by the API, the register's check filter and the live form check
    management/commands/      seed_demo (demo data and trial users)
  apps/backup/                Full backup / restore (services.py), restore points (models.py), Excel export, export_data and import_data
  tests/                      pytest: check rules, permissions, authentication
frontend/
  src/api/                    Typed API client (CSRF aware), types, React Query hooks
  src/auth/                   Session state and the client-side mirror of the edit rules
  src/components/             Layout, shared UI (tooltips, pager, modal), Gantt, charts, drill-down window, activity form
  src/pages/                  Overview, Register (table and Gantt), Governance, Task, Task form, Activities, Links, Check, Master Plan, Configuration, Backup
  src/lib/                    Field definitions, help texts, formatting, entrance animation, drill-down helpers
  docker/                     nginx config and security headers
```

## Main API endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/login/`, `POST /api/auth/logout/`, `GET /api/auth/me/` | Session sign-in; `me` lists `work_groups` (groups the user may change) and `view_groups` (every group they belong to, with their role) |
| `POST /api/auth/password/` | Change one's own password (`current_password`, `new_password`) |
| `GET/POST /api/tasks/`, `GET/PATCH/DELETE /api/tasks/{id}/` | Register (filters: `work_group`, `status`, `direction`, `workstream`, `check=ok/not_ok`, `search`) |
| `POST /api/tasks/{id}/transition/` | Change the status (the Master Plan include and release are TMO only) |
| `POST /api/tasks/check-draft/` | Live check of unsaved form data |
| `GET /api/tasks/summary/` | Figures for the Overview and Check pages, and `drill`: the tasks behind each figure (`rows`, and `sets` from a figure to task ids) |
| `GET /api/tasks/master-plan/` | Consolidated plan with activities and what each task waits for (Admin, TMO, Global Viewer) |
| `POST /api/auth/settings/check-smtp/` | Connects to the SMTP server typed on System settings (TLS and sign-in, nothing sent); 400 with the reason in plain words. Admin (1.29) |
| `POST /api/auth/settings/mfa-code/` | Emails a confirmation code to the administrator; `PATCH /api/auth/settings/` with `mfa_confirm_code` then turns the email code at sign-in on. Admin (1.29) |
| `GET/POST /api/auth/authenticator/`, `POST …/authenticator/confirm/` | The signed-in person's authenticator app: status; a new QR code and key; the first code saves it (`apps/accounts/totp.py`, RFC 6238). Sign-in: after the password (and email code), `method: app` asks for the app's code, `method: enroll` sets it up. Admin reset: `POST /api/auth/users/{id}/reset-authenticator/` (1.30) |
| `GET /api/tmo-desk/` | TMO review (1.27, named TMO Action Center until 1.28, `apps/register/reports.py`): Leader Approved tasks with the days since the leader approved, longest first, and the TMO's decisions of the last 30 days (from `tmo_at` / `tmo_note`). TMO and Admin |
| `GET /api/tasks/timeline/` | The register's tasks for the Gantt view (same filters as the list; teams see their own groups) |
| `GET /api/tasks/governance/?work_group=` | The leader's desk: the group's Direct tasks with their approval, and the links other groups record with it, with `pending` counts |
| `POST /api/tasks/{id}/approval/` | The leader's decision on a task that is Ready to include: `approved` or `rejected`, with an optional note (1.20: `clarification` and `timeline` are no longer accepted; older decisions keep showing) |
| `POST /api/auth/login/` | Signs in; with the email code on (1.24, `apps/accounts/mfa.py`) it answers `{"mfa_required": true, "email", "minutes", "resend_after"}` instead and emails a code |
| `POST /api/auth/login/verify/`, `POST /api/auth/login/resend/` | The second step: the code (signs in), or a new code |
| `GET/PATCH /api/auth/settings/`, `POST /api/auth/settings/test-email/` | System settings (administrators; `SecuritySettings`, one row, read through `apps/accounts/policy.py` with a 10-second cache): outgoing SMTP (`email_enabled`, `smtp_*`, write-only `smtp_password` stored encrypted), `mfa_email_enabled`/`mfa_code_minutes`, `password_expiry_enabled`/`_days`, `password_length_enabled`/`password_min_length` (validator `apps.accounts.validators`), `idle_timeout_enabled`/`_minutes`, `session_limit_enabled`/`_hours` (enforced by `SessionLifetimeMiddleware`, which also holds back a user who must change their password). `/api/auth/security/` is the 1.24 name |
| `GET/POST /api/auth/users/`, `PATCH …/{id}/`, `POST …/{id}/reset-password/`, `POST …/{id}/unlock/`, `GET …/roles/` | User access (administrators, `apps/accounts/users.py`): accounts, email, programme roles and one role per work group (through `GroupMember`, so the member list and the leader stay in step), temporary passwords (`AccountSecurity.must_change_password`), unlock (`lockout.unlock`) |
| `GET/POST /api/auth/delegations/`, `POST …/{id}/cancel/`, `GET …/candidates/?work_group=` | Leaders' delegates (1.24, `apps/accounts/delegations.py`, `LeaderDelegation`): while one runs, `roles.decide_group_ids()` includes the group for the delegate, so they approve and reject and see the group's register, without editing it |
| `GET /api/notifications/` | The action centre (1.21, `apps/register/notifications.py`): what the signed-in person has to do now, worked out from the register (nothing stored per item): `kind` (`returned_tmo`, `returned_leader`, `link_rejected`, `complete`, `decide`, `review_link`, `include`), role, task, who, when, note, the page to open and `new` (later than the last `POST /api/notifications/seen/`, kept in `NotificationState`) |
| `GET /api/tasks/{id}/workflow/` | The task's way through the readiness flow (1.20, `apps/register/workflow.py`): each step (`created`, `submitted`, `withdrawn`, `leader_approved`, `leader_rejected`, `included`, `sent_back`) with who, their role, when, the status before and after and the note. Built from the audit trail; steps it lacks (data loaded before it) are completed from the task's own fields |
| `GET /api/audit/` (filters `actor`, `action`, `entity`, `entity_id`, `work_group`, `date_from`, `date_to`, `q`), `GET /api/audit/{id}/`, `GET /api/audit/facets/`, `GET /api/audit/export/` | The audit trail with values before and after; CSV export |
| `GET /api/system-events/` (filters `level`, `source`, `resolved`, `q`), `GET …/summary/`, `POST …/{id}/resolve/`, `POST …/{id}/reopen/`, `POST …/resolve-all/` | System issues (Admins) |
| `POST /api/client-errors/` | The web app reports an error in the user's browser |
| `GET /api/tasks/directory/` | Code and title of tasks, to choose "their task" for a link |
| `/api/activities/` | Activities (sheet 4) of the visible registers (filters `task`, `task__work_group`); each row carries its task, owner and owner group. The owner must be a member of the task's work group |
| `GET /api/partners/` | Partner rows for the Links page (filter `involves=<group>`). They are saved with the task: the `partners` list in the task body (up to twenty). Contributions were removed in 1.41. `POST …/{id}/review/`: the leader of the group the row names decides (`approved` or `rejected`, with an optional note). Since 1.22 a leader can no longer remove the row from the other group's task |
| `GET /api/tasks/approvals/export/?table=leader\|links\|escalated\|all` | The TMO Escalation page as an Excel file (1.41) |
| `GET /api/progress/`, `POST /api/progress/{task}/request/` (1.43/1.44: `{note, activities: [{activity, status, progress_percent, actual_start, actual_finish}]}`, `status` an Activity / Task status from `/api/lookups/?list_key=progress_status` with its `phase`; the task's progress is worked out from its activities), `GET /api/progress/{task}/history/`, `POST /api/progress/requests/{id}/decide/`, `POST /api/progress/requests/{id}/withdraw/` | Execution tracker (1.41): tasks In Master Plan with their approved progress; the group asks for a change, the TMO or an administrator approves or rejects it (a reason is required) |
| `GET /api/work-groups/leader-candidates/` | Active users who can lead a group (Admin, TMO) |
| `/api/work-groups/`, `/api/directions/`, `/api/members/`, `/api/lookups/` | Configuration (members: teams read their own groups only) |
| `GET /api/audit/` | Audit log |
| `GET /api/backup/export/`, `GET /api/backup/export-excel/`, `POST /api/backup/restore/` | Backup, Excel export, restore (Admins only). The check (`dry_run`) returns the backup's counts with the current ones |
| `GET /api/backup/restore-points/`, `GET …/{id}/download/`, `POST …/{id}/restore/` | Restore points kept before every restore (the last five) |

The full OpenAPI description is at `/api/schema/`, with a browsable version at `/api/docs/`.

## API access for other systems (1.45)

| Endpoint | Purpose |
|---|---|
| `POST /api/integrations/token/` | `{client_id, client_secret}` → `{access_token, token_type: "Bearer", expires_in}` (one hour). No session, no CSRF. |
| any `/api/...` with `Authorization: Bearer <access_token>` | The API with the rights of the account the client acts as; read-only clients use GET only. Not `/api/auth/` nor `/api/integrations/clients/`. |
| `GET/POST /api/integrations/clients/` | Administrators (signed in to the app): list and create API clients; the secret is in the create answer only. |
| `POST /api/integrations/clients/{id}/revoke/`, `/new-secret/`, `/extend/` (`{expires_on}`); `DELETE /api/integrations/clients/{id}/` | Revoke, replace the secret, extend; delete a revoked or expired client. |

The OpenAPI description (`/api/docs/` when `API_DOCS_ENABLED`) lists the Bearer scheme. Code: `apps/integrations`.

## Security modules

| File | What it does |
|---|---|
| `backend/apps/accounts/lockout.py`, `backends.py`, `signals.py` | Sign-in lockout (also for the admin), session start time, sign-in events |
| `backend/apps/core/middleware.py` | Idle and absolute session limits; security headers on API answers |
| `backend/apps/core/security.py` | The `security` log and the client address behind trusted proxies |
| `backend/apps/core/audit.py`, `backend/apps/register/auditing.py` | Audit entries with request context and before / after snapshots |
| `backend/apps/core/events.py` | Logging handler that stores server errors and security warnings for System issues |
| `backend/apps/core/exceptions.py` | JSON errors; `code: not_authenticated` for ended sessions; refused requests logged |
| `frontend/src/api/client.ts` | CSRF header, ended-session event; no tokens in browser storage |

SECURITY.md maps every control to its OWASP Top 10 category.

## Save-time validation

`apps/register/validation.py` holds the rules the API enforces when a task or activity is saved (`TaskSerializer.validate`, `ActivitySerializer.validate`); the same rules run in the browser (`frontend/src/lib/dates.ts`) so the forms can show them first:

- every planned date within `REGISTER_DATE_MIN`–`REGISTER_DATE_MAX` (settings, from the environment);
- task: planned finish on or after planned start; when the dates change, every activity still inside them;
- activity: finish on or after start, inside the task's planned dates, after its predecessors finish and before its successors start; the task must have both dates;
- task title and activity name: trimmed, at least 3 characters with a letter; their task numbers like `HCM-T012`; no newly picked inactive group or member.

The live check (`POST /api/tasks/check-draft/`) reports these as errors instead of refusing.

## The check

`check_task(task, partners=None)` returns a list of issues, each with a field, a label, a message and a level (`error` or `warning`). The form's live check passes the rows as typed. A task is OK when it has no errors and no "before ready" warnings. The rules follow sheet 5 (Check) of the Simplified Task Register:

- Required: task, direction, main workstream, owner role, readiness status. Before Ready: planned start and finish.
- The direction belongs to the task's own work group; the planned finish is not before the start.
- Each partner (up to twenty): a role, what we need, when, and their task number written as `<GROUP>-T000` of that partner group; a group is named once and is never the task's own group.
- Governance: a Direct task waiting for its leader, or with a question, is a warning; a rejected one is an error. On links, another group's leader rejecting is an error; a question or a proposed new date is a warning.
- Activities (sheet 4): inside the task dates, finish after start, predecessors of the same task, start after each predecessor finishes, and an owner who is a member of the task's own work group.

## Languages

The interface and the user guide are in English only (the Arabic interface was removed in 1.38). Month names come from `lib/format.ts`.

## Usage & adoption (1.34)

`apps/accounts/activity.py` keeps one `UserActivity` row per person and day. `touch()` runs from `SessionLifetimeMiddleware` on signed-in requests and writes at most every 5 minutes per person (guarded by a cache key). `signed_in()` runs on `user_logged_in` and counts the sign-in. `online()` decodes the live sessions (last request and start time) and applies the idle and maximum session rules. `apps/accounts/usage.py` serves `GET /api/auth/usage/` (administrators) and the required password change. The project stage is `SecuritySettings.app_stage`, sent in `/api/auth/me/` and `/api/auth/csrf/`.

## Performance

- **Queries.** Lists load their related rows with `select_related` / `prefetch_related` (`task_queryset()` in `apps/register/views.py`); helpers that work on one row also read what a list prefetched (`roles_of`, `group_roles_of`, the lock states of `lockout.locks_of`, the "agreed both ways" pairs of `serializers.back_links`). `tests/test_query_budget.py` checks that every main page runs the same number of queries with 20 tasks as with the whole sample.
- **Bundle.** Pages are loaded on demand (`React.lazy`); React and the data library are one `vendor` file (`vite.config.ts`).
- **Type scale.** Font sizes come from the `--fs-*` tokens in `styles.css` (11 to 20 px; larger display sizes for titles and figures). The management report keeps fixed print sizes.
