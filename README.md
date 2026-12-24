# Task Register — Al-Ayuni TMO

**Version 1.10.0** · see [CHANGELOG.md](CHANGELOG.md) · based on the TMO Task Register prototype v1.9

A web application in which each work group keeps its **register of tasks** (its business plan for the Final Mile to 2027), links its tasks with other groups, runs an **automatic check**, and in which the TMO builds the consolidated **Master Plan** from the tasks that are ready.

It covers registering and planning only. It does not track execution (progress or health).

The task form follows the **Simplified Task Register v1.7** template, in its four steps:

| Step | What the group fills in |
|---|---|
| 1. Describe the task | Task, direction, main workstream, sub-objective (optional) |
| 2. Who it involves | Owner role (Direct / Enable / Support); **Partners**: up to twenty partner groups, added with *+ Add partner*, each with its role and **what we need, when, and their task number**. The partner groups are the ones that **enable or support** the task (since 1.41 there are no separate contributions) |
| 3. Plan | Planned start and finish (working days are calculated, Friday and Saturday off); the activities of big tasks |
| 4. Readiness | Ready to include, or Needs completion |

The automatic check uses the template's rules and messages. On top of it, the API refuses data that cannot be right: a planned finish before its start, a date outside the register's range (2024–2035 by default, set with `REGISTER_DATE_MIN` / `REGISTER_DATE_MAX`), an activity outside its task's planned dates or starting before its predecessor finishes, and task dates that would leave an activity outside. The forms show these problems next to the field before saving. When both groups record each other's task number, the link shows as **agreed both sides**.

What else is in the app:

* **Priority.** Every task has a priority: Critical, High, Medium (the default) or Low. It shows as a coloured pill on the register, the task page and the Master Plan, and can be filtered and exported.
* **Master Plan filters.** The schedule and the Gantt timeline filter by direction, workstream, work group, lifecycle stage and priority; the filters stay in the page address.
* **Workload by owner.** A page of its own: how the activities are spread over the people who own them, with filters (person, work group, role, activity state, task priority, lifecycle, dates), KPIs, activities per owner, a monthly load heat map, load by work group, planned working days, the spread of the load, details per person with their activities, CSV download, and the members without activities.
* **Activity ownership.** An activity has no owner, one person, several people (shared) or the whole work group.
* **TMO Escalation** ("Approvals tracker" before 1.42, "Pending approvals" before 1.46), **open to every work group since 1.46**: Focal Points and leaders see their groups' escalated decisions and **Master Plan tasks late** to start or to finish (or with late activities), with *Update progress*; the menu badge counts both, and the action centre lists them first. Filters for the whole page (search, deciding group, task's group, priority, on time or escalated, days waited). The TMO sees every leader decision still waiting (tasks Ready to include and link reviews), how many working days each has waited, and an escalation zone for those past the TMO escalation days (System settings, 5 by default). Leaders see what their own tasks depend on, approved or pending and for how long.
* **Locked tasks.** A task in the Master Plan is locked for its group and leader; only the TMO can unlock it and send it back. Once its work has started (In progress or Completed), only an administrator can change it.
* **Paging** in every long table, 50 rows per page by default (5 to 100).
* **API access (administrators).** System › *API access*: create an API client for another system (Power BI, an ERP, a script): it acts as a chosen account (never an administrator), read only or read and write, valid for up to a year, optionally from given IP addresses. The system gets a client ID and a secret (shown once), exchanges them for a one-hour access token (`POST /api/integrations/token/`) and calls the API with `Authorization: Bearer <token>`. Extend, give a new secret or revoke at any time.
* **Clear feedback (1.52–1.54):** coloured messages at the top right naming the task or link and what happens next; a confirmation after every action saying what was done and a red message with the reason when something is not done, shown 3 seconds by default (System settings → *Messages after an action*); leader decisions are final and show as an *Approved* / *Rejected* badge.
* **Work Map (1.59):** one simple screen for decisions. On the left the tasks to decide (or all the work of the group); on the right the chosen task and what **runs at the same time**: each task, its priority and its bar in time, with Approve and Reject (a request can be rejected with the date the group can do it).
* **One request per link, and a rejection unlinks (1.58):** a partner group's leader is asked once, when the partner or *Their task* is added; saving the task again does not ask again. When the leader rejects, their task is taken off the link by itself (at once while the asking task is Draft or Needs completion, otherwise when it comes back to its group); the row keeps the reason and the number of the task.
* **Every link approved by its leader (1.51):** each partner group's leader approves the link, whether *Their task* names an existing task of theirs or is left empty; the TMO includes a task in the Master Plan only once every link is approved.
* **Links that create tasks, TMO direct add, additional fields (1.50):** approving a link that names no task of the partner group creates a Draft task in their register, linked both ways (so *Their task* is optional); the TMO adds tasks straight into the Master Plan (**+ Add to Master Plan**, check OK required); the TMO keeps its own name / text fields on any task, up to 10, shown as coloured tags (**Additional fields** tab, the TMO officer role and administrators), and searches the Master Plan and the Execution tracker on them (1.50.2).
* **Authenticator app (1.49.1):** anyone who has set up an authenticator app is asked for its code at every sign-in, even with the System settings switch off; the switch on asks everyone.
* **Planned vs actual (1.49):** each Master Plan task's % done is compared with the % it should have reached by today (planned working days past, weighted by activity duration): green on track (≤ 5 pts behind), amber slightly behind (5–15 pts), red behind plan (> 15 pts), in both views, with colour filters and plan figures weighted by task duration.
* **Execution tracker views (1.47):** *Standard* (the table) or *Visual*: every Master Plan task on a time line by work group or by status (planned period, % done, actual start, today, late in red, a dot for a change waiting for the TMO), status chips to filter, folding groups, hover details, click to update; both views open **full screen**.
* **Wide tables (1.47):** a shadow shows there are more columns to scroll to, and an actions column (Approve, Reject, Update progress…) stays pinned on the right.
* **Clear filters** on every page with filters, in the same place and the same way.
* **Work group selector.** A team chooses only among the work groups assigned to it; the TMO, administrators and viewers choose any group or All work groups (one group on Links with other groups).
* **Their task: search and pick.** When adding a partner, search the partner group's tasks by number or name; anything typed that is not one of its tasks is cleared.
* **Approvals export.** Every table of the TMO Escalation page (escalation zone, leader decisions, link reviews), or all of them at once, downloads as an Excel file to send to the leaders concerned.
* **Execution tracker, by activity** ("Plan progress" before 1.44). For the tasks in the Master Plan. *Update progress* opens the task on its first tab, **Activities progress**: for each activity a status, a % done slider, the actual start and finish. Statuses are configurable (**Reference data › Activity / Task statuses**: Not started; under way: In progress, At risk, Delayed, On hold, Blocked; finished: Completed), and a status that asks for a reason needs a note for the TMO. The task's progress follows its activities and is read only (% weighted by each activity's duration in planned working days, not by count — weights shown on the task; finished when all are; otherwise the most serious status under way). The TMO approves or rejects each change.
* **Overview: tasks by workstream and by priority**, next to tasks by work group.
* **Group members belong to a work group.** An activity owner is picked from the members of the task's own group; the API refuses an owner from another group, and the check flags an activity whose owner was later moved to another group.
* **Activities page** (sheet 4): every activity with its owner, dates, predecessors and check, a timeline grouped by task, activities finishing per month and the workload of each owner. Activities can be added and edited there or on the task page.
* **Every count opens its rows.** Click a number on the Overview, Activities, Master Plan or Configuration pages, or a bar or segment of a chart, to see the tasks or activities behind it; click a row to open the task. Every bar and segment has a tooltip that explains it.
* **Governance by work group leaders.** Each work group has one leader. The leader approves or rejects the group's tasks that are **Ready to include** (approved tasks go to the TMO for the Master Plan), and reviews every **dependency other groups record with the group** (what they need from us, what they deliver to us): **approve or reject**, with a reason when needed. Decisions show on the task, on the Links page and in the other group's check. Every task's page and edit form show its **status workflow**: an animated stepper of the readiness flow with who took each step and when, and the full history with every reason. See the **Governance** page.
* **Action centre.** A bell in the header counts what waits for you: for the Focal Point, tasks and links sent back with the reason and tasks to complete; for the Team Leader, tasks to approve or reject and links to review; for the TMO, tasks to include in the Master Plan. An item opens the task with what to do pointed out, and leaves the list once it is done.
* **Register as a table or a Gantt timeline**, with the same filters. Each task can carry a **description** (scope and expected result) next to its name.
* **Audit trail** page: every change with the values before and after, who made it, when and from where; failed sign-ins and admin-site changes too. Filters and CSV download.
* **System issues** page for administrators: server errors with technical details, errors in users' browsers, and security warnings, with resolve / reopen.
* **Group members** have optional job title, email and phone.
* **Master Plan at a glance:** planned progress by today (weighted by working days), the plan of each work group, what finishes in the next 45 days, active tasks per month and activities finishing per month, with short entrance animations (turned off when the device asks for reduced motion).

| Part | Technology |
|---|---|
| API | Python 3.15 · Django 6.1 · Django REST Framework · drf-spectacular (OpenAPI) |
| Web app | React 19 · TypeScript (strict) · Vite 8 · TanStack Query · React Router |
| Database | PostgreSQL 16 |
| Delivery | Three containers (nginx + React, gunicorn + Django, Postgres) · GitHub Actions → GHCR |
| Sign-in | Accounts with passwords; optional authenticator app (TOTP) or email code |

```
browser ──► frontend (nginx :8080) ──/api, /admin, /static──► backend (gunicorn :8000) ──► db (postgres :5432)
                 └── serves the React build for every other path
```

Only the frontend container publishes a port. The API and the database sit on an internal Docker network.

---

## 1. Run it with Docker Desktop

You need Docker Desktop 4.x (with Compose v2) and Git.

```bash
git clone https://github.com/<you>/task-register.git
cd task-register
cp .env.example .env
```

Edit `.env` and replace every `CHANGE-ME` value:

* `DJANGO_SECRET_KEY`: generate it with `python -c "import secrets; print(secrets.token_urlsafe(50))"`
* `DB_PASSWORD`: any long random value
* `DEMO_USER_PASSWORD`: the password for the trial users below
* `AUTHENTICATOR_APP_ENABLED`: `false` (the default in `.env.example`) switches the authenticator app off on your local copy, so signing in needs only the password while you test. Leave it empty to let **System settings › Sign-in** decide, as on Render. It is not in `render.yaml`, so the hosted site is not affected.

Then start it:

```bash
docker compose up --build
```

Open **http://localhost:8080** and sign in with one of the trial users.

The first start runs the migrations, creates the roles and loads the **organisation's initial data**: the 13 work groups with their mission and weight, their 103 directions, 78 sub-objectives and 75 group members (69 people), each with a sign-in account and the role the focal-point sheet gives them (see [Initial data](#initial-data)). The register starts **empty** (no tasks), with the dropdown lists ready, and `ADMIN_PASSWORD` creates the first administrator (`ADMIN_USERNAME`, default `admin`). While `SEED_DEMO=true` (a trial; default `false`) it also loads the trial users and a sample register: 55 tasks across all 13 work groups with 149 activities, and links between groups at every governance state (waiting, approved, rejected). Sign in as `shadi.alghanim` (ICT Team Leader) and open **Governance › Other groups' tasks with us** to see the requests other groups made to ICT. Later starts keep your data, which lives in the `pgdata` volume.

* `INITIAL_USER_PASSWORD`: the initial password of every account that has not signed in yet. Any value works, even `123`; if it is empty, `DEMO_USER_PASSWORD` is used. At the first sign-in each person must choose their own strong password before anything else. A new value is applied at the next start to everyone who has not signed in yet; people who have signed in keep their own passwords. Everyone can change their password later from the menu (**Change password**).

| Useful command | What it does |
|---|---|
| `docker compose logs -f backend` | Follow the API log (the trial users are listed there on first start) |
| `docker compose exec backend python manage.py createsuperuser` | Create a real administrator (or set `ADMIN_PASSWORD` before the first start) |
| `docker compose exec backend python manage.py reset_tasks` | Delete all task data for a fresh start (also on System settings) |
| `docker compose exec backend python manage.py seed_demo --reset` | Wipe the register and reload the initial and demo data |
| `docker compose exec backend python manage.py load_initial_data` | Add what is missing from the initial data (existing records are kept); `--update` also restores the file's names, texts and member types; `--no-users` adds no accounts |
| `docker compose down` | Stop the containers and keep the data |
| `docker compose down -v` | Stop and **delete** the database volume |

### If the backend stops with `password authentication failed for user "task_register"`

PostgreSQL takes `DB_PASSWORD` **only the first time** it creates the `pgdata` volume. If you started once and then changed `DB_PASSWORD` in `.env`, the database still expects the first password. The backend log says this in plain words. To fix it, do one of these:

* put the original `DB_PASSWORD` back in `.env` and run `docker compose up -d`; or
* start again with an empty database. **This deletes the data in it**, so download a backup first if you need it:
  ```bash
  docker compose down -v
  docker compose up --build
  ```

Other checks:
* `.env` must sit next to `docker-compose.yml`. Run `docker compose config` to see the values Compose actually uses.
* A password containing `$` must be wrapped in single quotes: `DB_PASSWORD='pa$word'`.

Other addresses:

* Django admin: http://localhost:8080/admin/ (Admin role). Off by default: switch it on in **System settings › Django admin site** (or fix it on the server with `DJANGO_ADMIN_ENABLED=true` / `false`). While off, `/admin/` answers 404.
* API docs (Swagger): http://localhost:8080/api/docs/
* Health check: http://localhost:8080/healthz

---

### Upgrading from 1.4

Start the new version as usual. The database migration converts the data:

* each dependency on another group becomes the row of that partner (what we need, when, their task number); a group that was not yet a partner is added, with its role left for the team to choose;
* one contribution per Enable / Support task is kept;
* milestones, the internal links between a group's own tasks, and the fields the simplified form dropped (task type, output type, target, guidelines, acceptance, oversight, responsible person, profiles, capability, control, cost, effort, capacity, requirements) are removed, together with their lists.

**Download a backup before upgrading** (Backup & restore page), and an Excel export if you want to keep the removed fields for reference. Backups from 1.4 cannot be restored on 1.5: restore them on 1.4, upgrade, then take a new backup.

### Upgrading from 1.5

Start the new version as usual. The migrations turn the old list of group members (plain names) into members of a work group: each person goes to the group whose tasks they own most activities on, and every activity keeps its owner. **A person who owned no activity is put in the first work group (by code)**, so open Configuration › Group members after the upgrade and move them to their own group. Backups made with 1.5 restore on 1.7 and later the same way.

### Upgrading to 1.50 on Render

1. Take a backup first: the app's **Backup & restore** page (download it), and check the Render database's point-in-time recovery is on.
2. Push the new code to the branch Render deploys (`main`). Render builds it, runs the migration `register 0022` (it only adds two task columns and one table) in the pre-deploy step, and switches over only when the health check passes; if anything fails, 1.49.1 keeps running.
3. Check: the API service's deploy log shows `Applying register.0022_tmo_tasks_extra_fields... OK` (or *No migrations to apply* on a second deploy); sign in (with the authenticator code); as the TMO, the Master Plan page shows **+ Add to Master Plan** and a task shows the **Additional fields** tab.
4. If something is wrong: Render → the API and web services → **Deploys** → **Rollback** to the 1.49.1 deploy. The database needs no change to go back.

### Quick trial on Render (free, no Docker)

The `render.yaml` Blueprint deploys the application on a paid **Render Pro** workspace in one step (**New → Blueprint**): the Postgres database (point-in-time recovery for the past 7 days), the API (migrations in the pre-deploy step), and the web app; database backups are scheduled in the Render dashboard (daily or weekly) on top of point-in-time recovery. See [docs/render.md](docs/render.md) for the steps, the custom domain and how to restore a backup.

### Upgrading from 1.24

Deploy as usual. Migration `accounts 0006` runs on start. Settings now live in the application (*Administration › System settings*); their first values match 1.24: email code off, password expiry off, minimum length 12, sign-out after 60 idle minutes and at the latest after 10 hours (from `SESSION_IDLE_MINUTES` / `SESSION_ABSOLUTE_HOURS` if you had changed them). Outgoing email can now be entered on that page instead of the `EMAIL_*` environment variables (those still work while the page's SMTP server is off). Accounts, emails and roles are managed on *Administration › User access*. *Configuration* is now *Reference data* (`/reference-data`).

### Upgrading from 1.23

Deploy as usual. Migration `accounts 0005` runs on start and adds the sign-in settings and the leaders' delegations. Nothing changes for users until an administrator turns something on:

* **Email code at sign-in** stays **off**. To use it, set the outgoing email variables (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`; see [section 7](#7-sign-in-code-by-email-optional)), make sure every account has an email address (Configuration › Group members), then switch it on in **Configuration › Sign-in security**.
* Leaders can name a **delegate** on the Governance desk.
* The **User guide** is at `/guide`, linked from the page header and the sign-in page.

### Upgrading from 1.18

Deploy as usual. Migrations `accounts 0004`, `masterdata 0009` and `register 0012` run on start:

* the role *`<CODE>` Team Coordinator* is renamed **`<CODE>` Team Focal Point**, keeping its users;
* a new readiness status, **Leader Approved**: Ready tasks the leader already approved become Leader Approved (they now wait for the TMO); Ready tasks the leader rejected or questioned go back to Needs completion; tasks in the Master Plan count as approved. Other Ready tasks, Enable and Support ones included, now wait for their leader;
* a group can edit or delete a task only while it is Draft or Needs completion.

Backups from earlier versions restore the same way (backup format 9). To see the new flow on a demo, run `seed_demo --reset` once (on Render: `SEED_DEMO_RESET=true` for one deploy).

### Upgrading from 1.17

No database change. To see the larger sample on a demo, run `seed_demo --reset` once (on Render: `SEED_DEMO_RESET=true` for one deploy).

### Upgrading from 1.16

No database change: deploy as usual.

### Upgrading from 1.15

Deploy as usual. Migrations `accounts 0003` and `masterdata 0008` run on start, then the initial data is loaded:

* roles are **renamed, keeping their users**: *Administrator* → **Admin**, *Viewer* → **Global Viewer**, *`<CODE>` Team* → **`<CODE>` Team Coordinator**, *`<CODE>` Group Leader* → **`<CODE>` Team Leader**; a new **`<CODE>` Team Member** role is created for every group;
* work groups get their mission and weight, the directions and sub-objectives are added (each sub-objective now belongs to one group), and the group members from the focal-point sheet are added with their type and a sign-in account. Records you already have are kept; a member row that had no account yet takes the sheet's type;
* an existing task keeps its sub-objective; if that sub-objective now belongs to another group, the task form says so, and the task needs one of its own group's before it saves again.

Set `LOAD_INITIAL_DATA=false` to skip the initial data. On Render, set `SEED_DEMO_RESET=true` for one deploy to wipe the demo and reload everything, then set it back to `false`. Backups from earlier versions still restore; their roles are renamed the same way.

### Upgrading from 1.14

Deploy as usual: migration `masterdata 0007` creates a *`<CODE>` Group Leader* role (named *`<CODE>` Team Leader* from 1.16) for every work group and gives it to the leader already chosen in Configuration, so nothing changes for current leaders.

### Upgrading from 1.13

Deploy as usual: migrations `core 0004`, `masterdata 0006` and `register 0011` run on start. Existing audit entries keep their author. Backups from earlier versions still restore.

### Upgrading from 1.12

Deploy as usual: migration `core 0003` creates the cache table for rate limits and lockouts. New optional settings are listed in `.env.example` (lockout, session limits, `DJANGO_NUM_PROXIES`, `API_DOCS_ENABLED`); the Docker Compose files and `render.yaml` already set them. Everyone signs in again once, because on HTTPS the cookies get new names. New passwords need at least 12 characters.

### Upgrading from 1.11

No database change. The new rules apply when data is saved: an existing task or activity whose dates break them saves again once its dates are corrected (the automatic check already lists them).

### Upgrading from 1.10

Deploy as usual: migrations `masterdata 0005` and `register 0010` run on start. Then, in **Configuration › Work groups**, pick the **leader** of each group. Existing Direct tasks start as *Waiting for review*, so their leaders approve them on the **Governance** page; tasks already in the Master Plan stay there. Backups from 1.7 to 1.10 still restore.

### Upgrading from 1.8 or 1.9

No database change: deploy the new version as usual. Each person's theme choice is kept in their browser.

### Upgrading from 1.7

Start the new version as usual. Migration 0009 lets a task hold up to five contributions (each with its number) and up to five partners; every existing contribution becomes contribution 1 of its task. In the API a task now carries `contributions` (a list) instead of `contribution`. Backups made with 1.7 restore on 1.8 unchanged.

## 2. Roles and trial users

Roles are Django groups. There are three fixed roles (**Admin**, **TMO Officer**, **Global Viewer**) plus **three roles per work group**, named after its code: **`<CODE>` Team Leader**, **`<CODE>` Team Focal Point** and **`<CODE>` Team Member** (for example *HCM Team Leader*, *HCM Team Focal Point*, *HCM Team Member*). They are created automatically when a work group is added (in Configuration or the admin), renamed if its code changes, and removed with the work group. A user can hold roles in several groups. All rules are enforced by the API (`backend/apps/accounts/roles.py`); the web app only hides the buttons that the API would refuse.

| Role | Registers | Master Plan | Changes |
|---|---|---|---|
| **Admin** | All, in full | Yes | Everything, including users, backup and restore |
| **TMO Officer** | All, in full | Yes | Configuration; decides on **Leader Approved** tasks: **include** them in the Master Plan, or **send them back** to the group with a reason (also a task already in the plan); full audit log |
| **Global Viewer** (the committee) | All, in full | Yes | None (read-only) |
| **`<CODE>` Team Leader** (for example **HCM Team Leader**; one per group) | **Own group only** in full; of other groups, only the **shared part** | **No** | **Full control of the group**: everything the Focal Point does, plus governance: decides on the group's tasks that are **Ready to include** (any type): **approve** (→ *Leader Approved*, for the TMO) or **reject** (→ *Needs completion*, back to the Focal Point, with a reason when needed); and decides on **other groups' Direct and Enable / Support tasks that involve the group**: **approve or reject** (with a reason when needed). Also edits the contact details of the group's members |
| **`<CODE>` Team Focal Point** (for example **HCM Team Focal Point**) | As the leader | **No** | **Adds** the group's tasks; **edits and deletes** them, with their partner rows and activities, while they are **Draft** or **Needs completion**; **submits** them to the leader (*Ready to include*) and may withdraw them to Draft until the leader decides |
| **`<CODE>` Team Member** (for example **HCM Team Member**) | As the leader | **No** | None: reads the whole register of the group (read-only) |

**How people get these roles.** In Configuration › Group members, each person of a group is a **Leader**, **Focal Point** or **Member**. When the person has a sign-in account (shown in the *Account* column), the type gives the account that group's role, and changing the type changes the role. Each group has one leader: making someone Leader (here, by picking the leader in Configuration › Work groups, or by giving the *Team Leader* role on User access) moves the previous leader to Member. Roles can also be given directly on User access.

### Readiness: from the Focal Point to the Master Plan

| Status | Who acts | What happens next |
|---|---|---|
| **Draft** / **Needs completion** | The group's **Focal Point** (or its leader) prepares the task and can edit or delete it | *Submit to the leader* → **Ready to include** |
| **Ready to include** | The **Team Leader** decides (Governance › *Our tasks to approve*); the Focal Point can still withdraw it to Draft | Approve → **Leader Approved**; reject → **Needs completion**, with the reason if given |
| **Leader Approved** | The **TMO** decides (Master Plan › *TMO decisions*) | Include → **In Master Plan**; send back → **Needs completion**, with the reason |
| **In Master Plan** | Locked for the group and the leader; only the TMO can unlock it and send it back to the group, with a reason. Once its work has started (In progress or Completed), only an administrator can change it | → **Needs completion** |

**Leader away?** On the Governance desk the leader (or an administrator) names a **delegate**: a person of the group, for up to 90 days. While it runs, the delegate gets the group's approvals in the bell and on the Governance desk and approves or rejects in the leader's place (reading the group's register, never editing it). The leader keeps their own rights and can cancel at any time; the delegate is told by email when email is set up, and every delegation is in the audit trail.

Every step is confirmed in a dialog; the leader's note and the TMO's reason show on the task and in its check until it is submitted again. Deleting a task deletes its activities and partner rows; the confirmation says how many activities go with it and takes an optional reason, kept in the audit trail.

### Initial data

`backend/apps/masterdata/initial_data/initial_data.json` holds the organisation's data, taken from the three files provided:

* **Work groups and directions** from *Directions from Leadership – Group-Wise*: 13 groups with their name, mission, weight (they add up to 100%) and directions with what each means (103 in total; IDs like `HCM-D01`).
* **Sub-objectives** from *13 Groups Subobjectives*: 78, each assigned to its group. Bidding & Commercial has none in the file.
* **Group members** from *Task Register Group Focal Points* (sheet *Final*): 75 rows, 69 people (some sit in more than one group). The type comes from the note in front of each name: *Leader*, *Coordinator* (now named **Focal Point**), otherwise **Member**. Each person gets one account, named from their name (`amr.gomaa`, `rakan.alauni`, …), with the role of each group they are in.

`load_initial_data` runs on every start (unless `LOAD_INITIAL_DATA=false`) and only adds what is missing, so changes made in Configuration are kept.

Group members (the people who can own activities) are maintained by administrators and the TMO in Configuration. A team sees the members of its own groups only.

**What a team sees of other work groups.** Only what other groups have in common with it:

* the **Links with other groups** page lists every partner row on either side: its own, and those other groups recorded with it;
* opening another group's linked task shows a **shared view**: code, title, owner group, status and dates, plus the links with the team's group. The task's direction, workstream, activities and check stay hidden;
* another group's task with no link to the team is not shown at all;
* the Register and Overview pages cover only the team's own register, and other groups' task counts are hidden;
* to record a link, the team picks "their task" from a list showing only each task's code and title.

All of this is enforced by the API (`backend/apps/register/visibility.py`), not only by the screens.

Upgrading from a version before 1.9? The database migration gives every user who had *Group Lead* or *Group Editor* the coordinator role of their work group, and `setup_roles` (run on every start) then removes the old roles.

Task lifecycle: **Draft → Needs completion → Ready → In Master Plan**.

* Only the TMO (or an administrator) moves a task into the Master Plan, and only when its check is OK and, for a Direct task, its leader has approved it.
* Once a task is in the Master Plan it is locked for the work group until the TMO releases it.
* Values in use (directions, list values, work groups) cannot be deleted. The core values that drive the rules can be renamed but not deleted.

Trial users (all with the password from `DEMO_USER_PASSWORD`). On a demo, the accounts of the real group members get the same password, so you can also sign in as them:

| User | Role | Work group |
|---|---|---|
| `admin` | Admin | — |
| `tmo.officer` | TMO Officer | — |
| `committee.viewer` | Global Viewer | — |
| `ict.team`, `hcm.team`, `fin.team` | ICT / HCM / FIN Team Focal Point | ICT, HCM, FIN |
| `hcm.member` | HCM Team Member (read-only) | HCM |
| `shadi.alghanim` | ICT Team Leader | ICT |
| `rakan.alauni` | HCM Team Leader | HCM |
| `hussam.eldien.salah` | FIN, SCM and SS Team Leader | FIN, SCM, SS |
| `amr.gomaa` | ICT Team Focal Point | ICT |

> Trial users and demo data are for testing only. In production set `SEED_DEMO=false` and give everyone an initial password (`INITIAL_USER_PASSWORD`), which each person replaces at the first sign-in. To load or remove only the sample tasks: **System settings › Sample data**. To empty a register used for a trial: **System settings › Reset task data** (or `python manage.py reset_tasks`); a restore point is kept first.

---

### Setting or recovering the administrator password

Set the password in `.env` and re-create the containers:

```
ADMIN_USERNAME=admin
ADMIN_PASSWORD=123          # any password; if empty, DEMO_USER_PASSWORD is used
```

`docker compose up -d` (a plain restart does not read `.env` again). The start log says *"Administrator admin: password set from ADMIN_PASSWORD; the account is unlocked and active"*. Then:

- **Any password works**, even `123`. If it does not meet the password rules (System settings; by default 12+ characters with upper- and lower-case letters, a number and a special character), the application asks for a strong password right after that sign-in, before anything else.
- **A new value is applied at the next start**: the password is set, and the account is unlocked, re-activated and given the Administrator role. A forgotten password or a lockout is fixed the same way.
- **The same value is not applied again**, so a password chosen in the application stays after restarts. To apply the same value again, set `ADMIN_RESET=true` for one start.

On Render, set the same values under *Environment* and deploy. With a shell on the server: `ADMIN_PASSWORD=... python manage.py create_admin`.

## 3. Backup and restore

Administrators have a **Backup & restore** page in the menu.

| Action | What you get |
|---|---|
| **Download backup** | One JSON file with *everything*: users (password hashes only), roles, work groups, directions, lists, all tasks with their partner rows, activities and progress history, and the audit log. A checksum inside detects damaged or edited files. |
| **Download Excel** | A readable workbook, one sheet per table, for reports and review. It cannot be restored. |
| **Restore** | Upload a backup and check it: the page shows what it holds next to the current figures (nothing changes yet). Type `RESTORE`, and all current data is replaced with the backup. All or nothing: if anything fails, the current data stays as it was. |
| **Restore points** | Before every restore the server keeps a full backup of the current data. The last five are listed on the page: download one, or go back to it (which keeps a new restore point first). |

Every download and restore is recorded in the audit log and shown on the page. Only the Admin role can use these functions; the API refuses everyone else.

**Scheduled backups** from the server's command line:

```bash
# Write a backup file on the host (the containers stay read-only)
docker compose exec -T backend python manage.py export_data -o - > backups/task-register-$(date +%F).json

# Check a backup file, then restore it
docker compose exec -T backend python manage.py import_data - < backups/task-register-2026-11-14.json
docker compose exec -T backend python manage.py import_data - --yes < backups/task-register-2026-11-14.json
```

Keep backup files somewhere safe and access-controlled: they contain users' password hashes. On Azure, the managed PostgreSQL's own automatic backups (point-in-time restore) remain your first line of defence. This feature adds a portable copy you control, which you can also move between environments, for example from test to production.

## 4. Push it to your GitHub repository

```bash
cd task-register
git init -b main
git add .
git commit -m "Task Register v1.5"
git remote add origin https://github.com/<you>/<repo>.git
git push -u origin main
```

`.env` is in `.gitignore`. Never commit it.

On every push and pull request, the **CI** workflow (`.github/workflows/ci.yml`):

1. checks the backend: ruff lint and format, the Bandit security scan, the OpenAPI schema, missing migrations, `manage.py check --deploy`, and the pytest suite against Postgres 16 (including the query-count and malformed-input tests);
2. checks the frontend: ESLint, TypeScript, the production build and `npm audit`;
3. on pushes to `main` and on `v*` tags, builds both images and publishes them to GitHub Container Registry:
   * `ghcr.io/<you>/<repo>-backend`
   * `ghcr.io/<you>/<repo>-frontend`

To run the published images instead of building locally, set `IMAGE_PREFIX=ghcr.io/<you>/<repo>` and `IMAGE_TAG=latest` in `.env`, then run `docker compose pull && docker compose up -d`. Packages are private by default; make them public under **Packages → Package settings**, or sign in first with `docker login ghcr.io`.

Dependabot (`.github/dependabot.yml`) opens weekly update PRs for Python, npm, the base images and the Actions.

---

## 5. Develop without Docker

Backend (Python 3.15; 3.12 and later work):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
export DJANGO_DEBUG=true DJANGO_SECURE_COOKIES=false DEMO_USER_PASSWORD='Trial@Register2026'
python manage.py migrate && python manage.py setup_roles && python manage.py seed_demo
python manage.py runserver          # http://localhost:8000 (SQLite unless DATABASE_URL is set)
pytest && ruff check . && ruff format --check .
```

Frontend (Node 26; 22 and 24 work):

```bash
cd frontend
npm ci
npm run dev                          # http://localhost:5173, proxies the API to :8000
npm run lint && npm run typecheck && npm run build
```

---

## 6. System settings, user access and the sign-in code

**Administration › System settings** (administrators) holds the sign-in and email policies, each with its own switch: outgoing email (SMTP), the email code at sign-in, password expiry (60/90/180 days), minimum password length, sign-out after inactivity and the maximum session length. **Administration › User access** creates accounts, sets their email, gives and removes roles, resets passwords and unlocks accounts, without the Django admin site.

The email code at sign-in (multi-factor) is **off by default**. To use it:

1. Set up outgoing email on **System settings › Outgoing email** (server, port, security, user, password, sender; for Microsoft 365: `smtp.office365.com`, port 587, STARTTLS, a mailbox allowed to send with SMTP AUTH) and send a test message. Alternatively set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` in the environment. Set `APP_PUBLIC_URL` for links in emails.
2. Give every account an email address: **User access** (filter *No email*), or Reference data › Group members (a member's email becomes their account's email).
3. Switch **Email code at sign-in** on. You can also set how long a code stays valid (5 to 30 minutes).

After the password, the person receives a code by email and enters it to finish signing in. A code works once; 5 wrong codes end the attempt and count towards the account lockout; a new code can be sent every 30 seconds. If email stops working, turn it off on the server with `python manage.py signin_code off`.

---

## 7. Going to production

**Azure VM + Azure Database for PostgreSQL:** follow [docs/deploy-azure.md](docs/deploy-azure.md) (Azure CLI) or [docs/deploy-azure-portal.md](docs/deploy-azure-portal.md) (Azure Portal). It uses `docker-compose.azure.yml` (no database container, automatic HTTPS with Caddy). **Everything on one VM**, PostgreSQL included: add `docker-compose.azure-db.yml` (Part B of the Portal guide; nightly backups with `deploy/azure/backup-local-db.sh`).

In general:

* Put the frontend container behind HTTPS (Azure Container Apps, App Service, or a reverse proxy).
* Set `DJANGO_SECURE_COOKIES=true`, `DJANGO_SECURE_SSL_REDIRECT=true`, `DJANGO_HSTS_SECONDS=31536000`, and your real `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.
* Use a managed PostgreSQL with backups, and keep the secrets in the platform's secret store.
* Set `SEED_DEMO=false`.
* The **project stage** beside the page titles (*Under development*, *Under testing*, *UAT*, *Go live* or *Hypercare*) is chosen by an administrator on **System settings › Project stage** (1.34); it is no longer fixed when the frontend is built.

See [SECURITY.md](SECURITY.md) for the security controls, and [docs/architecture.md](docs/architecture.md) for the code layout.
