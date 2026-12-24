# Deploying on Render (Pro workspace)

`render.yaml` is a Render **Blueprint**: one file that creates and configures everything. It creates three
resources in the **Frankfurt** region (the closest Render region to Saudi Arabia):

| Resource | Type | Instance | What it is |
|---|---|---|---|
| `ayn-tmo-task-register-db` | Render Postgres 16 | `1c-2g`, 15 GB, storage grows automatically | The database. Reachable only from the services below (private network). High availability ready to switch on. |
| `ayn-tmo-task-register-api` | Web service (Python) | `1c-2g` (formerly "Standard"), autoscaled 1–3 instances | Django API, 3 gunicorn workers per instance. Migrations run once, in the pre-deploy step. |
| `ayn-tmo-task-register` | Static site | none (static sites have no compute) | The React web app. Forwards `/api`, `/admin` and `/static` to the API. |

> **Data location (PDPL).** Render has no region in Saudi Arabia. Frankfurt keeps the data in the EU. For
> personal data under the PDPL, check with your data-protection officer that a transfer outside the Kingdom
> is allowed, or use the Azure Saudi Arabia deployment (`docs/deploy-azure-portal.md`).

### What the Pro workspace gives this deployment

| Pro feature | How `render.yaml` uses it |
|---|---|
| **Autoscaling** (Pro and higher only) | The API runs **1 instance**, and up to **3** when CPU stays above 70 % or memory above 75 %. Sessions, sign-in lockouts, the cache and the settings are all in Postgres, so every instance sees the same state. You pay for the extra instances only while they run. |
| **Database high availability** | Ready but **off** (`highAvailability.enabled: false`): a standby in another zone with automatic failover. It needs a database plan with at least 1 CPU (hence `1c-2g`) and doubles the database cost. Switch it on when the register becomes business-critical. |
| **Point-in-time recovery: 7 days** | Restore the database to any moment of the past week (section 4). |
| **Private network and IP rules** | The database accepts connections only from this workspace's services (`ipAllowList: []`). |
| **Preview environments** | Available but **off**: each preview copies the whole stack, with its own database, for a pull request. Set `previews.generation: manual` to create one on request. |
| **Unlimited team members** | Invite the people who manage the deployment: *Workspace settings → Members*. |


> **Names (1.46).** The services are `ayn-tmo-task-register` (web app), `ayn-tmo-task-register-api` (API) and
> `ayn-tmo-task-register-db` (database), so the app is at `https://ayn-tmo-task-register.onrender.com`. The
> previous Blueprint (`task-register-*`) is kept as `render.old.yaml` for reference; Render reads only
> `render.yaml`. **Moving from the old names:** applying the new Blueprint creates new services and a new,
> empty database (Render cannot rename a service's address). In the old app, *Backup & restore → Download
> backup*; open the new app, sign in with the admin account and *Restore* that file; check it, then delete the
> old services. API clients are not in backups: create them again.

## 1. Before you start

1. A Render account in a workspace on the **Pro** plan (Render dashboard → *Workspace settings → Billing*).
   On Pro, the database keeps **point-in-time recovery for the past 7 days**. On Hobby it is 3 days.
2. The repository on GitHub (or GitLab/Bitbucket), with `render.yaml` at its root.
3. Values to have ready (Render asks for them once, when the Blueprint is created):

| Variable | What to enter |
|---|---|
| `ADMIN_PASSWORD` | The administrator's first password (user name `admin`). Any value works; a weak one must be replaced at the first sign-in. |
| `INITIAL_USER_PASSWORD` | The first password of every other account, e.g. `Welcome2027`. Each person chooses their own strong password at the first sign-in. |
| `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Optional, for outgoing email (Microsoft 365: `smtp.office365.com` and a mailbox allowed to send). Leave them empty to send no email. |

## 2. Deploy with the Blueprint

1. Render dashboard → **New → Blueprint**.
2. Connect the GitHub account if asked, and pick the repository and the branch (`main`).
3. Render reads `render.yaml` and lists the three resources. Enter the values Render asks for (table above).
4. Click **Apply**. Render creates the database, then builds the API and the web app.
   - The API's **pre-deploy step** runs the migrations, creates the roles, loads the organisation's work
     groups, lists and members, creates `admin`, and gives every account that has not signed in yet the
     initial password. If any of this fails, the new version does not go live; the previous one keeps
     running.
   - The first build takes about 5 to 10 minutes.
5. When all three show **Deployed** / **Available**, open the web app: `https://ayn-tmo-task-register.onrender.com`.
6. Sign in as `admin` with `ADMIN_PASSWORD` and choose a strong password when asked.
7. In the application, **Administration → System settings**:
   - *Project stage*: for example **UAT**, then **Go live** on launch day.
   - *Sign-in*: turn on the authenticator app if wanted (switching it on opens your own set-up first and is saved once your app's code is confirmed). Anyone who sets up an app is asked for its code at every sign-in from then on.
   - *Sample data*: load it for training; **remove it before go-live**.
8. Tell people their user name (shown on User access) and the initial password. Each person chooses their
   own password at the first sign-in. **Usage & adoption** shows who has signed in.

### If a name is taken

If Render reports that `ayn-tmo-task-register` or `ayn-tmo-task-register-api` is taken and adds a suffix, the addresses
change (for example `task-register-x1y2.onrender.com`). Update `render.yaml`:

- the three `destination:` routes of the web app, with the API's address;
- `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and `APP_PUBLIC_URL`, with the web app's address.

Commit and push. Render syncs the Blueprint (or click **Manual sync** on the Blueprint page).

## 3. Custom domain (recommended on Pro)

1. Web app `ayn-tmo-task-register` → **Settings → Custom Domains → Add**, for example `tasks.al-ayuni.com`.
2. Add the DNS record Render shows (a CNAME to `ayn-tmo-task-register.onrender.com`) at your DNS provider. Render
   issues the HTTPS certificate automatically.
3. In `render.yaml`, set `DJANGO_ALLOWED_HOSTS` to `tasks.al-ayuni.com`,
   `DJANGO_CSRF_TRUSTED_ORIGINS` to `https://tasks.al-ayuni.com` and `APP_PUBLIC_URL` to the same address.
   Commit and push.

## 4. Backups: every day, the last 7 days kept

Two layers protect the data; both run automatically once the Blueprint is applied.

### Layer 1: Render point-in-time recovery (the whole database, past 7 days)

Included with every paid Render Postgres database. On a **Pro** workspace you can restore the database as
it was at **any moment of the past 7 days** (3 days on Hobby). It also covers losing the database itself.
Nothing to set up.

**To check:** Dashboard → `ayn-tmo-task-register-db` → **Recovery**. The Point-in-Time Recovery section shows the
available window.

**To restore:**

1. `ayn-tmo-task-register-db` → **Recovery** → **Restore database**.
2. Enter a name (for example `ayn-tmo-task-register-db-restored`) and the date and time to go back to (in UTC;
   Riyadh is UTC+3). It can't be within the last ten minutes.
3. **Start recovery.** Render creates a **new** database with the data of that moment; the current one is
   untouched.
4. When it is *Available*, point the API at it: `ayn-tmo-task-register-api`
   → **Environment** → `DATABASE_URL` → the new database's **Internal Database URL** → **Save**
   (or change `name:` under `fromDatabase` in `render.yaml` and push).
5. Check the application, then suspend or delete the old database.

### Layer 2: scheduled backups set in Render (daily or weekly)

The Blueprint has no backup job (removed in 1.44): backups are configured on Render itself.
Point-in-time recovery is always on (layer 1). The daily or weekly database backups are set up in the
Render dashboard for `ayn-tmo-task-register-db`, as your workspace offers them; keep a downloaded copy outside
Render from time to time.

In the application, **Backup & restore** still makes a full backup on demand (*Download backup*) and keeps a
restore point before every restore or reset. `python manage.py daily_backup` is still available if you ever
want a scheduled restore point in the application: add a Render cron job that runs it (see the 1.43
`render.yaml`).

### A database export by hand

Dashboard → `ayn-tmo-task-register-db` → **Recovery** → **Create export**. Render keeps exports for 7 days. Download
the `.dir.tar.gz` file and store it with the company's backups. To restore it into a database, use
`pg_restore` (Render's Recovery page explains how).

## 5. Updates

Every push to `main` deploys automatically (`autoDeployTrigger: commit`): Render builds, runs the
pre-deploy step (migrations) and switches to the new version only when it is healthy (`/healthz`). People
stay signed in.

## 6. Day-to-day settings

| To change | Where |
|---|---|
| The administrator's password, if forgotten | API → Environment → `ADMIN_PASSWORD` → a new value → **Save, rebuild and deploy**. It is applied and the account unlocked. |
| The initial password for people who have not signed in yet | API → Environment → `INITIAL_USER_PASSWORD` → **Save, rebuild and deploy** |
| Outgoing email | API → Environment → `EMAIL_*` |
| Lockout, password rules, sign-out, project stage, sample data | In the application: System settings |
| More capacity | API → Scaling (raise *Maximum instances*), or `scaling.maxInstances` in `render.yaml`; for faster pages, API → Settings → Instance type `2c-4g` |
| Database high availability | `highAvailability.enabled: true` in `render.yaml` (then sync the Blueprint), or Database → Settings → High availability |

## 7. Troubleshooting

| Symptom | What to check |
|---|---|
| Deploy fails in *pre-deploy* | API → Logs: the failing command is shown; the previous version keeps running. |
| The web app shows "Network error" | The three routes in `render.yaml` must point at the API's real address. |
| "CSRF verification failed" when signing in | `DJANGO_CSRF_TRUSTED_ORIGINS` must be the web app's exact address, with `https://`. |
| Cannot sign in as `admin` | Set a new `ADMIN_PASSWORD` and deploy (see Day-to-day settings). |
