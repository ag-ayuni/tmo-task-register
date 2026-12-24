# Changelog

## 1.59.0 — 2026-12-24
**Work Map: one simple screen.**
- **Choose, see, decide.** On the left, the tasks to decide, the most important first (*All work* lists every open task). On the right, the chosen task with Approve and Reject, and under it **Runs at the same time**: each task, its priority and its bar on the timeline. After a decision the next task opens by itself.
- One line says how heavy the period is, for example *18 other tasks: 1 critical, 2 high*.
- Two colours only: blue for our tasks, gold for work for another group.
- **Removed from the page:** the figures and charts on top, the five views (timeline, decision board, priorities, by group, calendar), the filters and the details window. Rejected requests are on *Leader approvals*.

### Upgrade notes (1.58.0 → 1.59.0)
- Only the web app changes. No database migration, no new settings, the same API; backups stay format 16.
- **Rollback:** deploy 1.58.0 again; nothing else to do.

## 1.58.0 — 2026-12-24
**A rejected link lets go of the other group's task, and each link is requested once.**
- **Rejecting unlinks.** When a partner group's leader rejects a link, the task named in *Their task* is taken off by itself while the asking task is **Draft** or **Needs completion**. A task already submitted is locked, so its rejected links let go when it comes back to its group (withdrawn, or sent back by its leader or the TMO). The partner row stays, with the rejection, its reason and the number of the task that was unlinked. The other group's task itself is not changed.
- **One request, not one at every save.** The leader is asked when a partner group is added, or when *Their task* becomes another task. Before, every save marked a waiting request as new in the leader's bell, and any change of wording sent an approved link back for approval.
  - An **approved** link stays approved when the task is saved again, also when *What we need*, *When needed* or the role changes. The changes are in the audit trail, as before.
  - A **waiting** request stays the same request, with its waiting time.
  - A **rejected** link is asked again only when the request changes: another task of theirs, or another need, time or role. Naming the rejected task again with nothing else changed is refused, with the reason. New planned dates after a rejection with a date ask again about the same task, as in 1.55.
- **Clearer task form:** each partner row says where its request stands (waiting, approved or rejected with the reason) and what saving will do.
- **Fixed:** a task form opened before the leader's approval, and saved after it, could lose the Draft task the approval created and ask for the link again.
- Tests: `tests/test_link_requests.py`.

### Upgrade notes (1.57.0 → 1.58.0)
- **Database:** two migrations, applied by themselves at the start: `register 0024_rejected_task_ref` (one empty column) and `register 0025_unlink_rejected`, which unlinks the links **already rejected** on tasks in Draft or Needs completion. The numbers are kept, so this can be undone (`python manage.py migrate register 0024`).
- Backups are format 16; older backups still restore. A backup taken on 1.58 does not restore on 1.57.
- Environment variables, `render.yaml`: no change.
- **Rollback:** deploy 1.57.0 again; it ignores the new column. Links already unlinked stay so.

## 1.57.0 — 2026-12-24
**The web app on current versions: Node 26, React 19, Vite 8. The pages look and work as before.**
- **Node 26**, the long-term support version (security updates until April 2029), builds the web app on Render, in Docker and in CI. Node 20 has had no security updates since April 2026.
- **Libraries at their latest stable versions:** React 19.3, React Router 7.18, TanStack Query 5.108, Vite 8.4, ESLint 10, TypeScript 6.0 (7 is out, but the code checker does not support it yet).
- **Docker web server:** nginx 1.30 (stable), from `nginx/nginx-unprivileged`. The old image name, `nginxinc/nginx-unprivileged`, gets no more updates.
- **Fixed:** the 1.56.0 correction for lost letters in the search boxes was not complete; very fast typing on a slow computer could still lose one on Master Plan, Workload by owner, Leader approvals and Work Map.

### Upgrade notes (1.56.0 → 1.57.0)
- **Node on Render:** `render.yaml` now asks for `NODE_VERSION` 26 on the web app. A service that is not synced with the Blueprint keeps its own value: change it under *Environment* of the web app, then deploy. The build also works with Node 22 and 24, and still with Node 20.
- No change to the API, the database, the environment variables of the server or the backups.
- **Rollback:** deploy 1.56.0 again; nothing else to do.

## 1.56.0 — 2026-12-24
**Work Map: only the work, seen five ways. Python 3.15 and Django 6.1.**
- **The Demand & Capacity page is now Work Map** (`/work-map`; the old address still opens it). It shows the work only. Gone from the page: capacity, the people each task needs, the members and who is free when.
- **At a glance:** the open work, what waits for a decision, what runs now and what starts within 30 days; and three charts: ours or for others, who needs our work, and what waits for a decision by priority.
- **Five views of the same work:**
  - **Timeline**: 13 weeks, 12 months or 2 years; grouped by decision, who needs it, priority or when; how many tasks run together in each column (click it to list them).
  - **Decision board**: To decide, Drafts, Agreed, Rejected, with the decision on the card.
  - **Priorities**: how important against how soon.
  - **By group**: which group needs work, and in which periods.
  - **Calendar**: what starts and what finishes on each day.
- **Click a task in any view** for its details, what is needed and for whom, what else runs at the same time, and to approve or reject. A request can still be rejected with the date the group can do it, and the group can still set its own dates for it.
- Filters (search, who needs it, priority, when, decision) work in every view, and the view and filters are kept in the page address.
- **Fixed:** on a slow computer, fast typing in the search boxes of Master Plan, Workload by owner and Leader approvals could lose letters, and two filters changed quickly could lose the first one.
- **Latest stable versions:** Python 3.15.3, Django 6.1.4, Django REST framework 3.18, gunicorn 27, psycopg 3.3. The unused `mozilla-django-oidc` and the packages it brought are removed. E-mail uses Django 6.1's new `MAILERS` setting; the `EMAIL_*` variables are the same.
- Tests: `tests/test_work_map.py`.

### Upgrade notes (1.55.0 → 1.56.0)
- **Python on Render:** `render.yaml` now asks for `PYTHON_VERSION` 3.15.3. A service that is not synced with the Blueprint keeps its own value: change it under *Environment*, then deploy. The code also runs on Python 3.12 to 3.14, so a deploy before that change still works.
- **Database:** no migration. The columns and the table that 1.55 added for people and capacity are kept, unused, so that 1.55 keeps running during the deploy and a rollback is safe. They will be removed in a later version.
- Environment variables: the same. Backups: still format 15.
- API: `/api/capacity/` is replaced by `/api/work-map/`.
- **Rollback:** deploy 1.55.0 again; nothing else to do.

## 1.55.0 — 2026-12-24
**Demand & Capacity: a work group's own tasks and the requests of other groups on one map, against the people it has.**
- **New page Demand & Capacity** (menu, for every work group; the TMO, administrators and viewers see all groups, one at a time):
  - **The load**, by week (13) or month (12): the people needed on the busiest day of each column against the people available, own work and work for others apart, agreed and not agreed yet apart, columns over capacity in red. Click a column to list its work.
  - **The work**: requests and tasks waiting for the leader, drafts, agreed work and rejected requests, each with its priority, dates on the map, people needed, and whether it fits on top of the agreed work and the more important work.
  - **What if:** tick open work in and out; *Choose by priority* takes what fits, the most important first.
  - **Decide there:** approve (a confirmation when it goes over the capacity), or reject with the reason and the first date that fits filled in.
  - **Who is free when:** the activities each member owns, in the same columns.
- **Capacity** of each group: the usual number of people and the months that differ. **Estimates:** people needed for each task and request, and the group's own dates for a request. The leader, their delegate and the Focal Point keep them; the groups that ask do not see them. Changes are in the audit trail.
- **Each piece of work counts once:** a request carried by a task of the group adds nothing. Approving a request creates the task with the people and dates planned for it.
- **Reject with a date:** rejecting a request (here and on Leader approvals) can say from when the group can do it. The asking group sees the date in the task's check, its links and its notifications. When it changes its planned dates, the request goes back to the leader as a new one. A rejection without a date stays final, as before.
- Tests: `tests/test_v155.py` (12).

### Upgrade notes (1.54.0 → 1.55.0)
- **Database:** two migrations, applied by themselves at the start: `masterdata 0012_demand_capacity` (a new table) and `register 0023_demand_capacity` (four empty columns). No existing data is changed.
- Backups are format 15; older backups still restore. A backup taken on 1.55 does not restore on 1.54.
- No new environment variables; `render.yaml` unchanged.
- **Rollback:** deploy 1.54.0 again; it ignores the new table and columns. If capacities were set, empty the table `masterdata_groupcapacity` before you delete a work group or restore a backup on 1.54.0.

## 1.54.0 — 2026-12-24
**A clear message after every action, everywhere in the application.**
- **Easier to see.** Messages moved from a small box at the bottom right to a larger, coloured card at the top right: green when done, red when not done, blue for information. A bar shows the time left, and the message waits while the pointer is on it. On phones it uses the full width at the top. The time is still set on System settings (3 seconds by default).
- **They say what happened, to what, and what comes next.** For example *ICT-T001 approved: “Roll out the new service desk” goes to the TMO now, to be included in the Master Plan.* This covers creating, saving, submitting, approving, rejecting, sending back, withdrawing, including and deleting tasks; partner links; activities; progress; reference data; users; settings; delegates; API clients; system issues.
- **Actions that said nothing before now do:** signing in and out, an ended session, sign-in codes, every download (backup, restore point, Excel, audit trail, usage, workload), copying a password or secret, and creating a user with a temporary password.
- **Failures that were silent or unclear are now explained:** a download the server refuses, a copy the browser blocks, a sign-out that did not go through, a page that could not load its data, a lost connection (and its return), and a task form with something missing (it used to jump to the step without a word).
- Deleting a task no longer asks the server again for the task just deleted.

### Upgrade notes (1.53.1 → 1.54.0)
- No database change, no new settings; `render.yaml` unchanged. People see the new messages after they reload the page.
- **Rollback:** safe; deploy 1.53.1 again.

## 1.53.1 — 2026-12-23
**Final verification release: a security update and four corrections found by testing the whole application end to end.**
- **Security:** Django 5.2.19 → 5.2.20 (seven published security fixes). Two build-only npm packages updated (`cross-spawn`, `minimatch`); they are not part of the running application.
- **Task history corrected.** On the task page, the history showed a progress update decided by the TMO as *Rejected by the leader*, and each activity added as a second *Created*. It now holds the task's own steps only. The stored data was always right, so existing tasks show correctly at once.
- **Links with other groups:** the group this page picks by itself is no longer kept when the page is refreshed or the browser closed there, so the Master Plan and the other pages open on *All work groups* again.
- **Links texts** now say when a link is agreed since 1.51: the partner group's leader approves it, and both tasks name each other.
- **API access:** someone who is not an administrator and types its address goes to the Overview, as on the other administration pages (the server already refused the data).

### Upgrade notes (1.53.0 → 1.53.1)
- No database change, no new settings; `render.yaml` unchanged. Render and Docker install the new Django version by themselves on the next build.
- **Rollback:** safe; deploy 1.53.0 again.

## 1.53.0 — 2026-12-22
**Leader decisions are final; messages stay 3 seconds, set on System settings.**
- **A leader's approval or rejection is final.** The **Change** link of 1.52 is removed: once decided, a link or a task shows only **✓ Approved** or **✕ Rejected**, with no way to change or cancel it.
  - The server refuses a second decision on a link, from anyone (administrators included): *This link was already approved by Rakan Alauni on 2026-12-22. A decision on a link is final and cannot be changed.* Two quick clicks cannot both decide (the link is locked while one decision is saved).
  - A task's decision was already final: the leader decides only while the task waits (Ready to include).
  - When the requesting group later changes what it needs from the partner, that is a new request, and the leader decides on it (unchanged).
- **Messages after an action stay on screen for 3 seconds** (confirmations, errors and information alike), and close sooner with ✕.
  - New System settings section **Messages after an action**: *Show each message for* 2 to 15 seconds. It applies at once for the administrator who changes it, and for everyone else at their next page load.
- Tests: a second decision on an approved or rejected link refused (administrator too), the message time (3 by default, 2 to 15, administrators only).

### Upgrade notes (1.52.0 → 1.53.0)
- **Database:** one migration, `accounts 0014_message_seconds`, that adds the setting (3 seconds). No data is changed.
- **Rollback:** safe; 1.52.0 ignores the new column.
- No new environment variables; `render.yaml` unchanged.

## 1.52.0 — 2026-12-22
**Administrators see everything again, decided links look decided, and every action says what happened.**
- **Administrators see the additional fields.** The TMO officer role and administrators see, add, edit and delete them (the task tab, the plan-form step, the tags and the search box on the Master Plan and the Execution tracker), and see their audit-trail entries. Everyone else still sees none of them.
- **Decided items no longer show Approve / Reject.** Once a leader approves or rejects a link (Governance desk, *Other groups' tasks with us*, and the task page) or a task, the buttons give way to a clear **✓ Approved** or **✕ Rejected** badge with a small **Change** link. *Change* offers the other decision and **Keep approval** / **Keep rejection** to go back. Items still waiting show **✓ Approve** and **✕ Reject** as before, with neither looking pressed.
- **A message after every action, across the application:**
  - Confirmations say what was done: *Task ICT-T031 created.*, *Task submitted. It waits for your work group leader's approval.*, *Task included in the Master Plan.*, *Link approved. Your group agrees to this link.*, *Progress approved. The Master Plan shows it now.*, *Activity deleted.*, *Expiry date saved.*, *Data restored…*, *Your password has been changed.* and others.
  - Every failed action shows a red message with a title saying what was not done (*Task not saved*, *Decision not recorded*, *Password not changed*…) and the server's reason. Forms keep their inline message too.
  - Information messages (blue) for things to know, such as a backup file checked before a restore.
  - Errors stay on screen longer (7 seconds) and screen readers announce them at once; any message can be closed.
- Tests: additional fields for administrators and the TMO, refused to leaders, members and viewers.

### Upgrade notes (1.51.0 → 1.52.0)
- No database change, no new settings; `render.yaml` unchanged.
- **Rollback:** safe; deploy 1.51.0 again.

## 1.51.0 — 2026-12-22
**Every partner link approved by its leader, progress always approved by the TMO, 50 rows per page, additional fields private to the TMO.**
- **Every link needs its partner leader's approval.** When a task is saved with partner groups (before start or during execution), each partner group's leader gets the link request on the Governance desk, whether *Their task* names an existing task of theirs or is left empty.
  - A link counts as *agreed* only once that leader approves it (both tasks pointing at each other is no longer enough).
  - The TMO cannot include a task in the Master Plan while any of its links waits: the include is refused with *Waiting for the leader of HCM, FIN to approve the link…*. On **TMO review** the card shows **Link approval pending** with those groups, and its Include button and tick box are off until they approve.
  - Tasks the TMO adds straight into the plan (**Add to Master Plan**) keep their links pending for the partner leaders to review, as before.
- **Progress of tasks added by the TMO needs the TMO's approval**, like every other task. The 1.50.4 System settings switch *TMO approval of progress on tasks added by the TMO* is removed; no progress is applied to the Master Plan directly.
- **50 rows per page** by default in every table and list (5 to 100 can still be chosen); the API pages at 50 (at most 100).
- **Additional fields are private to the TMO officer role.** Only users with the TMO officer role see, add, edit or delete them: the task tab, the plan-form step, the tags and the search box on the Master Plan and the Execution tracker. Administrators and everyone else no longer see them, and their audit-trail entries are hidden from them too.
- Tests: a link to an existing task waits for its leader, the include refused until every leader approves, progress of a TMO-added task waiting for the TMO, the switch gone from System settings, additional fields refused to administrators and others.

### Upgrade notes (1.50.6 → 1.51.0)
- **No database migration.** The unused column of the removed progress switch stays one release so a rollback to 1.50.x keeps working.
- **Before upgrading:** tasks already *In Master Plan* are not changed. Tasks waiting on TMO review whose links are not yet approved will need those leaders' approval before the TMO can include them (look at the Governance desk).
- No new environment variables; `render.yaml` unchanged.
- **Rollback:** safe; deploy 1.50.6 again.

## 1.50.6 — 2026-12-22
**Fix: the "Their task" list was hidden behind the next partner.**
- On **Who it involves**, the list of the partner group's tasks under *Their task* was cut off by the next partner's box (and by the form's scroll area), so it could not be read or clicked with one partner or several.
- The list now floats above the form: it opens under the box, or above it when there is more room there (near the bottom of the screen), stays in place while the page scrolls, and is as wide as needed to read the task titles.
- *Their task* now takes the full width of the partner box, so the chosen task's number and title are readable.
- The keyboard works as before (arrows, Enter, Escape), and the highlighted task stays in view in a long list.

### Upgrade notes (1.50.5 → 1.50.6)
- Frontend only: no database change, no new settings, `render.yaml` unchanged.

## 1.50.5 — 2026-12-21
**Switch the authenticator app off for local testing (`.env`).**
- New server setting **`AUTHENTICATOR_APP_ENABLED`**, for local testing with Docker:
  - `false`: the authenticator app is off on this server. Nobody is asked for the app's code at sign-in, not even people who set one up, whatever System settings says. The System settings switch shows *Switched off on this server* and is locked; the account menu hides **Authenticator app**; a set-up is refused.
  - Empty or not set: unchanged, System settings and each person's app decide (as on Render).
- **Off by default locally:** `.env.example` has `AUTHENTICATOR_APP_ENABLED=false`, and `docker-compose.yml` passes it with `false` when it is missing from `.env`. To test the authenticator locally, set it empty (`AUTHENTICATOR_APP_ENABLED=`).
- **Not in `render.yaml`:** the hosted site keeps the authenticator as set on System settings.
- The users' apps and the System settings switch are kept as they are: removing the line brings them back.
- Tests: no code asked with the server switch off (even with an app set up and the switch on), the switch and the set-up refused, back to normal without it.

### Upgrade notes (1.50.4 → 1.50.5)
- No database change. Render: nothing to do (`render.yaml` unchanged; the variable is not set there).
- Docker: copy the new `AUTHENTICATOR_APP_ENABLED=false` line from `.env.example` into your `.env` if you want to state it (it is off locally even without the line).

## 1.50.4 — 2026-12-21
**Progress of tasks added by the TMO: applied at once, or approved by the TMO (a System settings switch).**
- New System settings section **Progress of tasks added by the TMO**, with the switch **TMO approval of progress on tasks added by the TMO**:
  - **Off (default):** a progress change that the work group sends for a task the TMO added with "Add to Master Plan" is applied at once: it shows in the Master Plan and the Execution tracker straight away, and the audit trail records it as *applied directly*.
  - **On:** each change waits for the TMO's approval, as for every other task.
  - Every other task in the plan is unchanged: its progress always needs the TMO's approval.
- On such a task the progress tab says *Added by the TMO: the change shows in the Master Plan at once*, the button reads **Update progress**, and the message after sending is *Progress updated in the Master Plan*.
- API: the progress request answers `applied` (true when it was applied at once); the task's `access.progress_direct` says whether it will be.
- Tests: applied at once by default, waiting for the TMO with the switch on, other tasks unchanged, the switch on System settings.

### Upgrade notes (1.50.3 → 1.50.4)
- **Database:** one migration, `accounts 0013`, that only adds the switch (off). No data is changed.
- **Rollback:** safe; 1.50.3 ignores the new column.
- No new environment variables; `render.yaml` unchanged.

## 1.50.3 — 2026-12-20
**Additional fields while adding a task to the Master Plan.**
- The TMO's **Add to Master Plan** form has a new step, **Additional fields**, before Readiness (5 steps instead of 4): the same coloured name chips and texts as the task's tab, name suggestions from other tasks, up to 10, optional. The fields are saved with the task, so there is no need to open the task afterwards.
- A name used twice or a text without a name shows in the live check and on the step, and the task cannot be added until it is fixed. If the task is refused (its check not OK), nothing is saved, fields included.
- The fields given with the task are recorded in the audit trail, like changes made on the tab. Later changes stay on the task's Additional fields tab (the edit form does not change them).
- API: the task's `extra_fields` (write only, on creation, the TMO and administrators only); `GET /api/tasks/extra-field-names/` lists the names in use.
- Tests: fields saved with a new plan task (trimmed, in order, audited), duplicates and an 11th refused, nothing left behind when the task is refused, others refused.

### Upgrade notes (1.50.2 → 1.50.3)
- No database change, no new settings, `render.yaml` unchanged: push and Render deploys it.

## 1.50.2 — 2026-12-20
**Search the Master Plan and the Execution tracker on the additional fields.**
- A new **Additional fields** box in the filters of the **Master Plan** (schedule and Gantt timeline) and the **Execution tracker** (Standard and Visual views), for the TMO and administrators (the only ones who see the fields).
  - Words: every word must be found in the task's fields, in a name or a text (`board 2027`).
  - `name: text` looks in one field only (`contract: PO-44`); `name:` alone finds every task that has such a field.
  - Case and spaces do not matter. The matching fields show as small coloured tags under each task.
  - Works with the other filters and "Clear filters"; on the Master Plan the search is kept in the page address, so a filtered plan can be shared.
- The plan, timeline and tracker rows carry the task's additional fields for the TMO and administrators only (one extra query per page); others get none.
- Tests: the rows carry the fields for the TMO and administrators, and not for a viewer or a team.

### Upgrade notes (1.50.1 → 1.50.2)
- No database change, no new settings, `render.yaml` unchanged: push and Render deploys it.

## 1.50.1 — 2026-12-20
**Additional fields: up to 10 per task, shown as coloured tags.**
- **Up to 10 fields per task** (was 30). The tab shows how many are used (*4 / 10*); "+ Add field" stops at 10, and the server refuses more.
- **Coloured tags.** Saved fields show as tags: the name on a coloured background, its text beside it (*no text* when empty). A field name keeps the same colour on every task (the colour comes from the name), so the same tag is recognised at a glance. Light and dark themes.
- **Editing.** "Edit fields" (or "+ Add field") turns the tags into coloured name chips with a text box beside each, a round remove button, and the name suggestions from other tasks; "Cancel" leaves the saved fields as they were. On a phone each field stacks its name over its text.
- Tests: 10 fields accepted, an 11th refused.

### Upgrade notes (1.50.0 → 1.50.1)
- No database change, no new settings. A task that already has more than 10 fields (possible only on 1.50.0) keeps them; it can be saved again once it is down to 10.

## 1.50.0 — 2026-12-20
**Links that create the partner group's task, tasks the TMO adds straight into the Master Plan, and the TMO's additional fields.**

- **Approving a link creates the partner group's task.** When the leader of a partner group approves a link (a partner row of another group's task) that names no task of theirs, a **Draft task is created in their register**:
  - filled from the requesting task: its **title** and **priority**; the owner role is the link's role (**Enable** or **Support**); the workstream when it is shared by every group;
  - a description saying where it comes from, **what is needed** and **when** (the link's "When needed");
  - planned dates from "When needed": *Before start* → to finish the day before the requesting task starts; *During execution* → the requesting task's planned start and finish;
  - **linked both ways**: the partner row's *Their task* becomes the new task, and the new task names the requesting group pointing back (approved), so the link counts as **agreed** at once.
  - The partner group's Focal Point completes the Draft and submits it as usual. The task shows *Created when … approved the link from …*; the leader sees *Approved. HCM-T029 was added to HCM's register as a Draft*.
  - Nothing is created when *Their task* is already filled in, for any answer other than Approve, or a second time.
  - The decision and the new task are saved together (all or nothing).
- **"Their task" is optional.** It is no longer needed to submit a task (Ready to include) or to include it: leave it empty and the approval fills it in. The live check and the task check no longer ask for it.
- **TMO: Add to Master Plan.** On the Master Plan page, the TMO (and administrators) have **+ Add to Master Plan** (top right):
  - the usual task form, for any work group, saved straight as **In Master Plan** without the leader's review;
  - its check must be OK (every Required and Before ready field), as for including a task;
  - partners can be named: their leaders still review the links (and approving creates their task, above);
  - the task shows **Added by the TMO**, and its status workflow shows the submission and the leader's step as skipped;
  - the TMO can keep editing it (and its activities) until its work starts; its group updates its progress as for any task in the plan; the TMO can unlock it and send it back to the group as usual.
- **Additional fields (TMO).** A new **Additional fields** tab on every task, for the TMO and administrators only: free fields like tags, each a **name** and a **text** (e.g. *Contract reference*, *Board item*).
  - Up to 30 per task, each name once per task; names used on other tasks are suggested.
  - Kept whatever the task's status (also when locked in the plan); every change is in the audit trail.
  - Others do not see the tab or the fields (the API refuses them).
- **Fix (Postgres):** a user search containing a NUL byte (`%00`) answered with a server error; the byte is now dropped.
- Backup format 14 (adds the additional fields and the two new task fields). Older backups still restore.
- Tests: tasks created from approved links (fields, dates, both-way link, no duplicates, no creation without approval), the TMO's direct add (complete only, groups refused, editing rights, status workflow), additional fields (rights, duplicates, audit, backup). The whole suite now also runs on Postgres, as on Render.

### Upgrade notes (1.49.1 → 1.50.0)
- **Database:** one migration, `register 0022`, that **only adds**: two columns on tasks (`added_by_tmo`, default false; `created_from`, empty) and one new table (additional fields). No data is changed or removed. It runs in Render's pre-deploy step before the new version takes traffic. Tested on a copy of a 1.49.1 database (55 tasks, 44 partner rows kept) and reversed back to 1.49.1 without loss.
- **Rollback:** safe. Render's *Rollback* to the 1.49.1 deploy works with the migrated database (1.49.1 ignores the new columns and table). Additional fields and the two task markers are not visible on 1.49.1 but stay in the database.
- **Environment variables:** none new or changed. `render.yaml` is unchanged.
- **After deploying:** the existing links with an empty *Their task* that are already approved are left as they are (no tasks are created for past approvals); a new approval creates the task.

## 1.49.1 — 2026-12-03
**Fix: the authenticator app's code was not asked at sign-in after it was set up (seen on Render).**
- The code was asked only while the System settings switch *Authenticator app at sign-in* was on. Setting up the app from System settings needed a second confirmation to save the switch; when that was missed (or the app was set up from the account menu) the switch stayed off, so the next sign-in went straight in after the password.
- **Now:** a person who has set up an authenticator app is **always** asked for its code after the password, whether or not the switch is on. The switch, when on, asks everyone (those without an app set one up at that sign-in).
- **System settings:** flipping the switch on, then setting up your own app, saves the switch on at once (no second confirmation). The card says who is asked while it is off.
- Lost phone, on the server: `python manage.py signin_code status --reset-app USER` (as well as *Reset app* on User access).
- Tests: asked with the switch off once an app is set up, password-only for others, stopped by a reset; the server command.

## 1.49.0 — 2026-12-01
**Planned against actual progress on the Execution tracker, and progress weighted by duration.**
- **Planned vs actual:** for every Master Plan task the tracker works out the % that should be done by today (the share of planned working days already past; for a task with activities, their planned % weighted by duration) and compares it with the actual % done. **Green — On track** (at or ahead of the plan, up to 5 points behind, or finished), **amber — Slightly behind** (5 to 15 points behind), **red — Behind plan** (more than 15 points behind).
  - **Standard view:** new column *Planned vs actual* next to Progress (a Plan bar, an Actual bar and the gap in points, coloured); the status filter can show only red, amber or green; the figures *Actual vs planned* (with the gap) and *On track · watch · behind*; the group bars show done and planned.
  - **Visual view:** bars coloured green, amber or red; a tick marks the % planned by today and each bar reads *actual % / planned %*; colour chips to show only one; the tooltip gives the planned % and the gap.
  - **Task › Activities progress:** the task's planned-by-today against its actual, and for each activity its planned % and colour.
- **Weights by duration, not by count:** each activity weighs its planned working days, and the task's % is the weighted mix (each activity now shows its weight). The plan's and the groups' averages are weighted by each task's duration too (they were a plain average of tasks).
- API: progress rows gain `planned_percent`, `variance`, `schedule`, `weight`, `duration_days`; the summary gains `planned_percent`, `on_track`, `watch`, `behind`. Tests for duration weighting, planned % and the colours; user guide and README updated.

## 1.48.0 — 2026-12-01
**Menu counts and page figures follow the work group chosen in the menu.**
- **Menu badges** (Leader approvals, TMO Escalation, TMO review, Execution tracker) now count for the work group chosen in the side menu, or for everything the person sees with All work groups. They used to count for all groups whatever was chosen. Each badge uses the same data as its page, so the number in the menu and the figures on the page always match.
- **Page figures after changing the work group:** the count-up animation of the figures could put the previous group's number back over the new one (for example TMO Escalation kept showing the escalated and late totals of all groups). The animation now stops as soon as the page shows new numbers.

## 1.47.0 — 2026-12-01
**A visual view and full screen for the Execution tracker, and actions always in sight in wide tables.**
- **Execution tracker › Tasks in the plan:** two views, **Standard** (the table) and **Visual** (remembered in the browser). Visual is an interactive time line of every Master Plan task, by work group or by status: the planned period as a bar, the % done filled in (blue under way, green finished, amber when the status asks for a reason, red when late), the actual start, today, and a dot for a change waiting for the TMO; month and year scale; status chips to show one phase; fold or unfold groups with their average %; hover a bar for its details; click it to open the task's Activities progress. The filters (search, status, late only) apply to both views. **Full screen** shows either view over the whole window, with the view switch at the top (Esc to leave).
- **Wide tables, everywhere:** when a table is wider than the page, a soft shadow shows the side with more columns; when its last column holds actions (Approve, Reject, Update progress, Withdraw, History…), that column stays **pinned on the right** while the rest scrolls, so the actions are always visible (on a phone the buttons stack). One watcher covers every table of the app, including tables in dialogs and tabs.
- User guide updated.

## 1.46.0 — 2026-12-01
**Render names with the ayn-tmo-task-register prefix, TMO Escalation open to every work group with late Master Plan tasks, and a readable daily chart.**
- **render.yaml:** the services are now `ayn-tmo-task-register` (web app, `https://ayn-tmo-task-register.onrender.com`), `ayn-tmo-task-register-api` and `ayn-tmo-task-register-db`; the addresses inside (allowed host, CSRF origin, rewrites) follow. The previous Blueprint is kept as **`render.old.yaml`** (Render reads only `render.yaml`). Moving to the new names creates new services and an empty database: download a backup from the old app and restore it in the new one (`docs/render.md`).
- **Pending approvals → TMO Escalation.**
- **Escalations and lateness reach the work groups:** the page is open to every work group (Focal Points and leaders see what involves their groups; the TMO, administrators and viewers see all). New panel **Late in the Master Plan**: tasks not started after their planned start, not finished after their planned finish, or with late activities, the most late first (working days), with *Update progress* for the group. New figure *Late in the plan*. The menu badge counts escalated decisions plus late tasks. The **action centre** (bell) lists late tasks first ("Late: act as soon as possible") for the group's Focal Points and leaders, and marks a leader's decision that is escalated to the TMO.
- **Usage & adoption › Daily active people:** the chart is drawn at its real width, so its dates and numbers are 12 px in the body font like the rest of the page (they grew with the page width before). This applies to every bar chart.
- Tests for the scoped lateness, the late items in the action centre and the escalated mark.

## 1.45.0 — 2026-11-30
**API access for other systems, a standard "Clear filters", round menu badges, a cleaner daily chart, balanced tables and one type scale.**
- **API access** (new page, System › *API access*, administrators only). Create an **API client** for a system that connects to the REST API: a name, the account it acts as (its rights; administrators cannot be chosen), *Read only* or *Read and write*, valid until a date (30 days to 1 year; extendable), optional allowed IP addresses. The page shows the **client ID and secret once** (copy buttons, a curl example). The system gets a one-hour **access token** with `POST /api/integrations/token/` and sends `Authorization: Bearer <token>`. *New secret* and *Revoke* stop the old secret and every token at once; revoked or expired clients can be deleted. Secrets and tokens are stored only as SHA-256 fingerprints; tokens cannot reach the sign-in, account or API access endpoints; every action is in the audit trail; the token endpoint is rate-limited; the OpenAPI description shows the Bearer scheme. API clients are not in backups and are removed by a restore. New app `apps.integrations` (migration `integrations 0001`).
- **Menu badges:** every count is a round badge of the same size and type (amber = waiting, red = escalated or errors); the Pending approvals count was a red square.
- **Clear filters** everywhere there are filters (Task Register, Task activities, Workload, Master Plan, Pending approvals, Execution tracker, TMO review, Leader approvals, Reference data lists, User access, Usage & adoption, Audit trail, System health): the same button at the end of the bar, enabled as soon as a filter is set.
- **Usage & adoption › Daily active people** uses the app's bar chart: dates read "28 Nov", spaced to fit, today marked, the full date and the sign-ins in the tooltip (the old chart stretched its text).
- **Balanced tables:** people's names (leaders, members, owners, who asked) stay on one line; long text such as a work group's mission takes the room left, two lines at most.
- **One type scale:** page titles, figures and badges use the type-size tokens (new display sizes 24/28/32 px) like the rest; every page checked at 360, 768, 1024 and 1920 px wide without sideways scrolling.
- Tests for API access (token, read-only, blocked endpoints, new secret, revoke, expiry, IP list, admin-only, bad headers); user guide and docs updated.

## 1.44.0 — 2026-11-30
**Configurable progress statuses, the Execution tracker, a simpler work group selector, fewer charts, and no backup job in render.yaml.**
- **Work group selector** (side menu): no more "My work group" or "All my work groups". A team chooses only among the work groups assigned to it (one group: the selector is fixed). The TMO, administrators and Global Viewers choose any group by name, or All work groups; on **Links with other groups**, which always looks at one group, All work groups is not offered (the first group is shown, and All work groups comes back when you leave the page).
- **Plan progress → Execution tracker.** *Update progress* opens the task on its new first tab, **Activities progress** (a task in the Master Plan opens there by default).
- **Activity / Task statuses** (new list in **Reference data**, with Not started; under way: In progress, At risk, Delayed, On hold, Blocked; finished: Completed). Each status has a phase (Not started, Under way, Finished) and can ask for a reason. Administrators and the TMO rename them or add new ones; the three standard statuses cannot be deleted or change phase. Migrations `masterdata 0011`, `register 0020` and `0021` add the list and give every activity, task and progress change the standard status of its phase.
- **Progress editor:** per activity a status (grouped by phase), a **% done slider with the number beside it**, actual start and actual finish, each labelled. Validation in the page and on the server: a status from the list; start given once work starts, never in the future, not more than a year before the planned start; finish not in the future nor before the start; under way below 100%; finished = 100%; **a status that asks for a reason needs a note for the TMO**. The task follows its activities (read only) and takes the most serious status of its activities under way.
- **Fewer, clearer screens:** Overview (4 KPIs; tasks by work group and by workstream, check results, priority, coverage, coming up), Pending approvals (4 KPIs, one chart), Workload by owner (5 KPIs; activities per owner, monthly load, details), Task activities (4 KPIs; timeline and register), Master Plan (5 KPIs; plan by work group and next finishes), Execution tracker (4 KPIs; progress by work group).
- **render.yaml:** the nightly backup cron job is removed; database backups are set up in the Render dashboard (daily or weekly) on top of point-in-time recovery. `docs/render.md` updated.
- Backups are format 13; older ones restore with the standard statuses added. Tests for the statuses, the reason rule, the most serious status and the date checks; user guide updated.

## 1.43.0 — 2026-11-30
**Progress by activity, shorter page names, the Management board removed, and a searchable "Their task".**
- **Progress by activity.** Once a task is in the Master Plan, the task stays locked but its activities are open for progress. The Focal Point (or leader) opens the task, **Progress** tab, and sets each activity's status (Not started, In progress, Completed), % done, actual start and finish, with a note, then *Send to the TMO*.
  - The **task's progress is read only and follows its activities**: its % is the average of its activities weighted by their planned working days; it is Completed when all its activities are, Not started while none has started, In progress otherwise; its actual start is the earliest activity start, its actual finish the last one. The tab shows the result as you type. A task without activities is still updated as a whole.
  - The **TMO** sees every change on Plan progress (each activity, before → after, and the task's resulting progress) and approves or rejects it there or on the task's Progress tab. Approved, the activities and the task show it in the plan; rejected, nothing changes and the group sees the reason. One change waits per task; a new one replaces it; *Withdraw* takes it back.
  - Activities show their progress on the task's Activities tab; the Excel export has progress columns for activities. Activity progress cannot be set through the activities API: only through an approved change. If an administrator adds, changes or removes an activity of a task in the plan, the task's progress is worked out again.
  - Migration `register 0019` (activity progress; the activity rows of a progress change). Backups are format 12 (older ones restore unchanged).
- **Shorter names:** *Pending approvals & escalations* → **Pending approvals**; *System errors & alerts* → **System health**.
- **Management board removed**: the page, its four PDF reports and the board pack, the `/api/reports/board-summary/` and `/api/reports/dependencies/` APIs, and the PDF libraries (a smaller app). Old links open the Overview.
- **Pending approvals filters** now look like every other page's: one row of search, drop-downs and *Waited at least … days*, with *Clear filters* when any is set.
- **Their task** (adding or editing a partner): search the partner group's tasks by number or name and pick one from the list (arrow keys and Enter work too). Anything typed that is not one of that group's tasks is cleared when you leave the field, and ✕ removes the pick.
- Tests for progress by activity (weighted %, completion, approval, the checks on activity rows, the activities API not taking progress); user guide, README and docs updated.

## 1.42.0 — 2026-11-30
**HR becomes HCM, "Pending approvals & escalations" with filters, paging in every table, and locked tasks.**
- **HR is now HCM** everywhere: the Human Capital Management work group's code, its task IDs (HR-T012 → HCM-T012) and direction IDs (HR-D01 → HCM-D01), the task numbers other groups recorded for it, its roles (HCM Team Leader, HCM Team Focal Point, HCM Team Member), the initial data, the sample data and the trial accounts (hcm.team, hcm.member). Migration `masterdata 0010` converts an existing database; nothing changes if there is no HR group. The audit trail keeps what it recorded at the time.
- **Approvals tracker → Pending approvals & escalations** (the TMO's page; same address, `/approvals`).
- **Filters for the whole page**: search (task ID or name, what is needed, their task, group or leader), deciding group, task's group, priority, on time or escalated, and a minimum number of working days waited. They drive the figures, the escalation zone, the charts and the tables, stay in the page address (shareable), and apply to the Excel exports too: the workbook's About sheet lists the filters (API: `q`, `decides`, `owner`, `priority`, `waiting`, `min_days` on `/api/tasks/approvals/export/`).
- **Paging** in the escalation zone and the tables of this page, and in Leader approvals (all three tabs), TMO review (the waiting tasks and the decisions), Plan progress (both tables), a task's activities and every "rows behind a number" window. Every pager now appears as soon as a table has more than 5 rows, with 5, 10, 20, 50 or 100 rows per page.
- **A task in the Master Plan is locked.** Its group and its leader cannot edit it, delete it or change its status; only the TMO can unlock it and send it back to the group ("Unlock and send back to the group", with a reason). The task page shows a lock note, and the API refuses with the reason.
- **A started task is locked for everyone but Admin.** Once its progress is In progress or Completed, nobody but an administrator can edit it, change its activities, send it back or set its progress back to Not started. Progress updates through Plan progress go on as before. The task page shows the progress in the plan.
- Tests for the locks, the HCM migration path and the export filters; user guide, README and docs updated.

## 1.41.0 — 2026-11-30
**Contributions removed, a Plan progress page approved by the TMO, Excel export of the approvals, a Render Pro blueprint, and no more Data quality check page.**
- **Contributions removed from the whole application.** A task's links are its partner rows only: the groups that **enable or support** it. The task form, the task page, the Links page, the Overview, the reports, the check, the API (`/api/contributions/` is gone), the Excel export and the backups no longer have contributions (migration `register 0017` deletes them). Backups are format 11; an older backup restores without its contribution rows, and the restore screen says how many were left out.
- **Task details show the links.** The Details tab lists the partner groups (what we need, when, their task, the leader's answer) and the other groups' tasks that depend on this one. The Links page's second table is now *What other groups need from us* (their partner rows naming our group).
- **Plan progress** (new page, everyone who sees tasks). Every task In Master Plan starts **Not started**. The group's Focal Point or leader chooses *Update progress*: In progress (actual start, % done) or Completed (actual finish, 100 %), with a note, and sends it to the TMO. The plan keeps the approved values until the TMO **approves** the change; a **rejection** needs a reason, shown on the task. One change waits per task (a new one replaces it; *Withdraw* takes it back). KPIs (not started, in progress, completed, average % done, late to start or finish, waiting), a donut, progress by work group, filters, and the history of each task. The menu shows the TMO how many changes wait. Migration `register 0018`; every request and decision is in the audit trail; the Excel export has the progress columns.
- **Approvals tracker:** *Escalated only* sits at the right of the filters, checkbox and text on one line. **Export to Excel**: the escalation zone, the current table (leader decisions or link reviews), or *Export everything to Excel* (one sheet per table and an About sheet with the escalation days). API: `GET /api/tasks/approvals/export/?table=`; each export is in the audit trail.
- **Data quality check page removed.** Its menu entry is gone; old links (`/check`) open the Task Register filtered on *Check: not OK*, which lists the same tasks.
- **Render Pro workspace** (`render.yaml`, `docs/render.md`): the API **autoscales from 1 to 3 instances** (CPU 70 %, memory 75 %); the database moves to `1c-2g` (1 CPU, the minimum for high availability) with **high availability ready to switch on** (`highAvailability.enabled`); point-in-time recovery 7 days, private network; preview environments explained and left off.
- Tests for the progress flow, who may ask and decide, the approvals export and old backups with contributions; user guide updated.

## 1.40.0 — 2026-11-30
**Drafts are never "not OK", activity ownership for groups and several people, partners agreed before submitting, and an approvals tracker with escalation.**
- **Drafts.** Draft is a readiness status like the others: the check no longer reports "Readiness status is not set", and on a Draft every point is "to complete" (amber, shown as *Draft · N to complete*), never "not OK". Drafts are left out of the "not OK" counts and lists; the Excel export writes "Draft, to complete". Once the task is submitted, the same gaps are problems again.
- **Activity ownership** (optional, as before): *No owner*, *One person*, *Several people* (two or more, the first one leads) or *Whole group* (every member of the task's work group). The activity form has a choice for it, a person picker, or a member checklist with the chosen people shown. The API takes `owner_mode` and `owners` (an old client sending only `owner` still works), and returns `owner_ids`, `owner_names` and a readable `owner_name` ("Name + 2 more", "All of ICT"). Existing owned activities become *One person* (migration `register 0016`); the Excel export has an Ownership column; backups are format 10 (older backups are upgraded on restore).
- **Workload by owner** follows the new ownership: an activity counts for each person who owns it (a *Shared* column and KPI); whole-group activities get a row per group, or count for every member with *Count whole-group activities for each member*; a new *Ownership* filter; activities without an owner have their own row. The Activities page owner filter and chart count shared activities for each person.
- **Task form.** The contributions part is gone from the form (Enable and Support tasks record partners only; contributions saved earlier stay and are still checked, and no longer required). A partner's *Their task* is optional while the task is Draft or Needs completion and **required to set it to Ready to include** (the form, the task page and the API all refuse it without, naming the groups). *Add to register* is on the last step (Readiness) for a new task, with *Next* on the others; Ctrl+S on an earlier step goes to the last one. *Readiness status* has no Required mark and starts as Draft.
- **Approvals tracker** (new page for the TMO, administrators and viewers, with a red count of escalated items in the menu): tasks waiting for their own group's leader (Direct, Enable or Support) and links of submitted tasks waiting for the other group's leader, each with the leader it waits for and the working days waited. An **escalation zone** lists what has waited longer than the **TMO escalation days**, the longest first. KPIs, waiting by deciding group (on time / escalated), how long decisions wait, what is waiting, and a filterable table. API: `GET /api/tasks/approvals/`.
- **TMO escalation days** (System settings, new section; 1 to 60 working days, 5 by default; migration `accounts 0012`). A leader decision waits from the task's last submission (`Task.ready_at`, new); a link review from the later of the row being added or changed (`review_requested_at`, new) and the task's submission.
- **Leader approvals:** a *Waiting* column on both tabs (red once escalated), and a new tab **What our tasks depend on**: every link of the group's tasks with other groups, the other leader's answer (approved, pending, rejected) with who and when, their task and where it stands, and how long a pending one has waited.
- The demo sample shows the new ownership and waiting times. Tests for drafts, ownership, Their task on submission, the tracker, escalation, the setting and the dependencies; the query budget test now compares like with like (a TMO task with activities in both samples). User guide updated.

## 1.39.1 — 2026-11-29
**Links with other groups: full screen shows the whole "Links between work groups" block.**
- Before, full screen showed only the diagram; the totals, the line about the group pointed at and the legend stayed behind on the page.
- Now full screen shows everything, laid out to fit the window: the totals (needed from, delivered to, and how many groups are linked), the line about the group pointed at or selected (with "show the rows"), the diagram, the **Links by group** chart with its legend beside it, the selected group's card, and the diagram's legend at the bottom. Nothing needs scrolling on a laptop, a wide screen or a phone (where the chart goes under the diagram). Esc or *Exit full screen* goes back.

## 1.39.0 — 2026-11-29
**Workload by owner, tasks by workstream on the Overview, and safer approve / reject decisions.**
- **New page: Workload by owner** (menu, after Task activities; every role, for the registers they can see). Owners are the group members who own activities.
  - **Filters**, kept in the page address: search a person, work group, role in the group (Leader, Focal Point, Member, or no owner yet), activity state, task priority, task lifecycle stage, a date window, and "people without activities". *Clear filters* resets them.
  - **KPIs:** owners of the members in scope, activities, average per owner, the busiest person, under way, due in 30 days, heavily loaded people (more than 4 activities under way in the same month), and activities without an owner.
  - **Charts** (click any number for the activities behind it): activities per owner by state, by activity state, by task priority, how the load is spread (people by number of activities), a **monthly load heat map** (activities under way per person and month, current month outlined, peaks flagged), load by work group, and planned working days.
  - **Workload details:** one row per person with activities, tasks, under way, upcoming, past finish, due in 30 days, critical/high, working days, monthly peak and next finish; sortable; open a row for the person's activities with task, priority, stage, dates and state; **Download CSV**. Members without activities are listed at the end.
  - API: activities now include the task's priority, workstream and direction, and the owner's role in the group and job title.
- **Overview:** new **Tasks by workstream** chart (by readiness, like Tasks by work group, most first, "Not set" last; click a number for the tasks) and **Tasks by priority** donut. The summary rows now carry each task's workstream and priority.
- **Approve and reject, checked end to end** (Focal Point submits, leader approves or rejects with a reason, TMO includes or sends back with a reason, link reviews approved and rejected, resubmission), in the browser and in tests. Hardened:
  - The leader's decision and every readiness move lock the task row, so two decisions at the same moment (the leader and a delegate, a double click, two tabs) cannot both go through.
  - A decision made on a page that is out of date is refused with a clear message (for example "This task is not waiting for a decision: it is Leader Approved … reload the page") instead of a generic one.
- Tests for the full decision lifecycle and its audit trail, second and racing decisions, the TMO rules, link reviews, the new activity fields (with a query-count guard) and the summary's workstream and priority. User guide and README updated.

## 1.38.2 — 2026-11-29
**The Django admin site can be switched on and off in the application.**
- **System settings › Django admin site:** a new section with an on/off switch, for administrators (off by default). While off, `/admin/` and `/admin/login/` answer 404 (Qualys QID 150622 stays fixed). Switched on, the admin site opens at `/admin/` for administrator accounts, with the same password rules, lockout and audit trail; the page warns that the sign-in page is then reachable from the internet. A change takes effect within a few seconds in every server worker and is recorded in the audit trail. Migration `accounts 0011`.
- **Server override:** `DJANGO_ADMIN_ENABLED` now means: empty (the default) = the System settings switch decides; `true` = always on; `false` = always off. When it is set, the switch is locked and says so. Before, `false` was the default in `.env.example`, the Compose files and `render.yaml`; it is now empty or left out, so the switch works out of the box. The admin no longer turns on by itself with `DJANGO_DEBUG`.
- User guide, README and SECURITY.md updated. Tests: off by default, switching on and off, administrators only, the server override and its values.

## 1.38.1 — 2026-11-29
**Fixes for the five medium findings of the Qualys web-application scan (26 Nov 2026).** Details in SECURITY.md.
- **Django admin off in production** (QID 150622, path manipulation on `/admin/login/`): new setting `DJANGO_ADMIN_ENABLED` (default off; always on with `DJANGO_DEBUG`). Off, `/admin/` answers 404. Added to `.env.example`, both Compose files and `render.yaml`.
- **CSRF cookie is HttpOnly** (QID 150123): the token is sent in the `X-CSRFToken` response header (new `CsrfTokenHeaderMiddleware`) and in the body of `/api/auth/csrf/` for signed-in users, and the web app keeps it in memory instead of reading `document.cookie`. A request refused because the token was renewed (sign-in in another tab) is retried once with a new token.
- **No cookies before sign-in** (QID 150476): opening any page (sign-in, user guide) no longer sets the CSRF cookie. The token is requested (`/api/auth/csrf/?token=1`) only when the person submits the sign-in form. The sign-in page states that only two strictly necessary cookies are used, with no tracking or analytics.
- **Password forms use POST** (QID 153006): every form declares `method="post"`; inputs on the sign-in form are named.
- **Autocomplete off on password fields** (QID 150112): the sign-in form and all password fields (change password, reset task data).
- Tests: no cookie before sign-in, the HttpOnly cookie and header token, token renewal at sign-in, the admin switched off and on.

## 1.38.0 — 2026-11-29
**English only, priority on every task, the task shown on each activity, and filters on the Master Plan.**
- **Arabic removed.** The language switch (header, sign-in and password pages, user guide), the Arabic dictionary and translation layer, right-to-left styles, Arabic month names and the Arabic font package are gone. Emails (sign-in codes, delegation notices, the test email) are sent in English only. The user guide is English only.
- **Priority** (Critical, High, Medium, Low) is a new main-data field on every task. Existing and new tasks start at Medium. It is chosen on the task form, shown as a coloured pill on the register, the task page and the Master Plan schedule and Gantt tooltip, filterable on the register and in the API (`?priority=`), and exported as a column in the Excel export. Migration `register 0015`. The sample data has a spread of priorities.
- **Activities show their task.** Opening an activity (Activities page, task page or timeline) shows the task ID and name it belongs to, with a link to the task; the timeline tooltip names the task too.
- **Master Plan filters.** Both the Schedule and the Gantt timeline tabs filter by direction, workstream, work group, lifecycle stage and priority. The lifecycle starts at *In Master Plan* and can be set to any stage or *All stages* (this replaces the Gantt's own "All tasks / In Master Plan" toggle). *Clear filters* resets them; the filters are kept in the page address, so a filtered plan can be bookmarked or shared. The overview figures stay for the whole plan.
- User guide, README and architecture notes updated. Tests for priority (default, filter, validation, export).

## 1.37.0 — 2026-11-28
**Render production deployment (Pro workspace) with daily backups, and a clean `.env`.**
- **`render.yaml` for a paid Render workspace (Pro plan):**
  - **Database:** Render Postgres 16 (`0.5c-1g`, 15 GB, storage autoscaling), reachable only on Render's private network. It has point-in-time recovery for the past 7 days.
  - **API:** `1c-2g`, 3 gunicorn workers, health check `/healthz`. Migrations, roles, initial data, the administrator and initial passwords run in the **pre-deploy step**, so a failed migration never goes live and restarts are fast.
  - **Web app:** the static site with the same security headers.
  - **Nightly backup:** a new cron job, `task-register-daily-backup`.
  - Everything is in Frankfurt, using Render's current instance-type names. Preview environments are off.
- **Daily backup, the last 7 kept:** `python manage.py daily_backup` keeps a full copy of the data as a restore point of kind *Daily*. It runs every night at 01:00 Riyadh time on Render. Daily copies are trimmed to 7 separately from the copies kept before a restore or reset (still 5). They are marked *Daily* on Backup & restore, where they can be restored or downloaded. Migration `backup 0002`.
- **docs/render.md rewritten:** deploying with the Blueprint step by step, a custom domain, both backup layers (Render point-in-time recovery for the database, nightly restore points in the app), how to restore each, optional weekly exports, updates and troubleshooting.
- **`.env` clean-up:**
  - **Removed:** `SESSION_IDLE_MINUTES` and `SESSION_ABSOLUTE_HOURS` (set on System settings since 1.24), the `LOGIN_LOCKOUT_*` settings (System settings since 1.31) and the leftover Microsoft sign-in keys.
  - **Fixed:** the `THROTTLE_*` rate limits are now passed to the backend container by both Compose files; before, setting them in `.env` had no effect.
  - `.env.example` is regrouped in the order it is filled in, with up-to-date comments.

## 1.36.0 — 2026-11-28
**Everyone gets an initial password and chooses their own strong password at the first sign-in; Microsoft sign-in is removed.**
- **Initial password for everyone who has not signed in yet.** `INITIAL_USER_PASSWORD` (or `DEMO_USER_PASSWORD` when that is empty) can be any value, even `123`.
  - **Who gets it, and when:** every active account that has never signed in, or has no password at all, on every start (`manage.py apply_initial_passwords`, in the Docker entrypoint and the Render start command). New member accounts from the initial data get it when created.
  - **First sign-in:** the person signs in with it and must choose their own strong password before anything else. The password rules apply to the new password.
  - **What is kept:** people who have signed in keep their own passwords. A password an administrator sets on User access is not replaced at a restart.
  - **Changing it:** a new value is applied at the next start to everyone who has still not signed in. Only a keyed one-way hash of the value is stored.
  - The administrator account stays with `ADMIN_PASSWORD` (1.34.4).
- **Microsoft Entra ID sign-in removed:** the OpenID Connect backend and `/oidc/` URLs, the `mozilla-django-oidc` package, the *Sign in with Microsoft* button, the `OIDC_*` settings in Compose and `.env` files, the nginx and Vite routes, and the README and deploy sections. User access no longer shows *"Signs in with Microsoft: no password here"*. An account without a password now shows *"No password yet"* until it receives the initial password or a reset. Accounts that only ever signed in with Microsoft receive the initial password like everyone else. *Reset task data* now always asks for the administrator's password.
- User guide: the first sign-in step (English and Arabic). Tests for the initial password (`123` → forced change → strong password), people who signed in keeping theirs, values set on User access, new values, and the removal of the Microsoft routes.

## 1.35.0 — 2026-11-27
**System settings in collapsible sections, sample data from the settings, and the email section removed.**
- **Collapsible sections** on System settings: Project stage, Sign-in, Passwords, Failed sign-ins, Automatic sign-out, Sample data and Task data. Each closed section shows a one-line summary of what is set (e.g. *"Lock after 5, 24 hours"*). *Expand all* and *Collapse all* are at the top, and the browser remembers which sections were open.
- **Sample data** (System settings, administrators):
  - *Load sample data* adds the sample register (55 tasks of all work groups, with activities, links and leader and TMO decisions) to an empty register.
  - *Remove sample data* deletes only the sample tasks and keeps real ones, after a restore point.
  - No user accounts are created or changed.
  - Tasks carry a new `is_sample` flag. Migration `register 0014` marks sample tasks already in a database by number and title, so a real task that reuses a number such as ICT-T001 stays real.
  - API `GET/POST /api/register/sample/`; `seed_demo --no-users`.
- **Email section removed from System settings.** Outgoing email (the SMTP form) and the email code set-up are gone from the page. Email is configured on the server (`EMAIL_HOST` and the other email settings); SMTP settings saved earlier keep working. If the email code at sign-in is on, its card stays in the Sign-in section so it can be turned off. The authenticator app is unchanged.
- **Usage & adoption** has its own icon in the side menu and comes right after System settings.
- User guide updated (English and Arabic). Tested: every page for five roles, in English and Arabic, at desktop and phone width, with no errors.

## 1.34.4 — 2026-11-27
**The administrator password is set from `.env` again, with no restrictions on it.**
- **Any password works** (`ADMIN_PASSWORD`, or `DEMO_USER_PASSWORD` when that is empty), even `123`. If it does not meet the password rules, the person must choose a strong password at the next sign-in, before anything else; the rules still apply to that new password.
- **A new value is applied at the next start** (`docker compose up -d`, or a deploy on Render). It also unlocks the account, re-activates it and restores the Administrator role, so a forgotten password or a lockout is fixed by setting a new value.
- **The same value is not applied twice.** A keyed one-way hash of the last value applied is kept (`AccountSecurity.env_password_digest`, migration `0010`), so a password chosen in the application survives restarts. `ADMIN_RESET=true` applies the same value again.
- **Upgrading:** if `ADMIN_PASSWORD` (or `DEMO_USER_PASSWORD`) is set on the server, the first start of 1.34.4 applies it once to the administrator account.

## 1.34.3 — 2026-11-27
- **Recover the administrator from settings: `ADMIN_RESET=true`.** With `ADMIN_PASSWORD`, one restart (or deploy on Render) sets that password on the administrator account, creating it if missing, so you can sign in again. It also unlocks the account, re-activates it, restores the superuser flag and the Administrator role, and does not force a password change. Use it for a forgotten password, a lockout after wrong tries, or a password changed in `.env` that never applied, because `ADMIN_PASSWORD` and `DEMO_USER_PASSWORD` are used only when an account is created. A password that fails the password rules (e.g. `123`) is refused with the reason in the start log, and nothing changes. Also `python manage.py create_admin --reset`. Set it back to `false` afterwards.
- The start log now says why an existing administrator was left unchanged and how to recover it. `.env.example` explains that `DEMO_USER_PASSWORD` applies only with `SEED_DEMO=true` and only to new accounts. The README has a *"Cannot sign in as the administrator?"* section.

## 1.34.2 — 2026-11-27
- **No sign-in or visit limits by default.** The per-address rate limits (sign-in, code step, requests before sign-in, and requests per signed-in person) are now off unless set on the server, so the application never refuses people because many of them share the office's internet address. Accounts stay protected: the sign-in lockout (System settings) stops password guessing per account, and each code step allows 5 tries. To turn a limit on, set `THROTTLE_LOGIN`, `THROTTLE_LOGIN_CODE`, `THROTTLE_ANON` or `THROTTLE_USER` to a rate such as `30/min` (`off` or empty = no limit). Browser error reports keep their limit of 30 per hour.
- Tests: 40 sign-ins from one address in a row all succeed with the defaults, and a limit set on the server still applies.

## 1.34.1 — 2026-11-27
Fixes for sign-in at busy moments.

- **No more `duplicate key value violates unique constraint "app_cache_pkey"` errors.** The shared cache (lockout counters, settings, rate limits, usage tracking) lives in the database. When two server workers wrote the same entry at the same moment, Django's database cache tried to insert it twice. Django ignored the failure, but PostgreSQL logged an ERROR on most sign-ins, more often since 1.34 added usage tracking. On PostgreSQL the cache now writes with one `INSERT … ON CONFLICT` statement (`apps/core/cache.py`), so simultaneous writes never collide; SQLite keeps Django's code. Usage rows are created the same way. Tested with 72 simultaneous sign-ins and page loads on 3 workers: 0 database errors.
- **Rate limits sized for a whole office.** Staff behind one office connection share one internet address, and the old limits per address (60 anonymous calls and 10 sign-ins a minute) could refuse people at go-live. The defaults are now 300/min, 30/min and 60/min (code step), adjustable with `THROTTLE_ANON`, `THROTTLE_LOGIN` and `THROTTLE_LOGIN_CODE`. Wrong passwords are still stopped per account by the lockout.
- Tests: cache semantics (set, add, expiry, many at once) on SQLite and PostgreSQL.

## 1.34.0 — 2026-11-27
Rollout controls for administrators: new passwords for everyone, the project stage, and usage & adoption.

- **Require new passwords** (User access › *Require new passwords…*): everyone, or the accounts in the filtered list, must choose a new password at their next sign-in. People signed in now are asked at their next action, because the server holds back every other call until they change it. Your own account is left out unless you tick it; Microsoft-only and deactivated accounts are left out. The request can be cancelled for those who have not changed yet. Recorded in the audit trail and the security log. API: `POST /api/auth/users/require-password-change/`.
- **Project stage** (System settings › *Project stage*): *Under development*, *Under testing*, *UAT*, *Go live* or *Hypercare*, each with its own colour beside every page title (only *Under development* keeps the moving stripes). It is now a setting instead of a build option: `VITE_APP_STAGE` / `APP_STAGE` were removed from the Dockerfile, Compose files and CI. Existing installations start at *Under development*.
- **Usage & adoption** (Administration › *Usage & adoption*, administrators only):
  - **Figures:** adoption rate (end users who have signed in at least once; administrators are not counted), people active in the last 7 and 30 days, and who is signed in now.
  - **Breakdowns:** daily active people and sign-ins for 30 days; adoption by work group and by role (Team Leaders, Focal Points, Team Members, Global Viewer…).
  - **Per account:** last sign-in, last activity, days active and sign-ins in 30 days, and status (signed in now, active, inactive, never signed in), with filters and a CSV download (protected against spreadsheet formulas).
  - The page refreshes every minute.
- **Activity record:** one row per person per day, holding the last activity time and the number of sign-ins. It is written at most every 5 minutes per person, and a failure never breaks a request. Nothing is recorded about what people look at. "Signed in now" is read from the live sessions, honouring the automatic sign-out settings. Migration `0009_stage_and_activity`.
- The forced password screen now says *"An administrator asked you to choose a new password"*. User guide updated (English and Arabic). Tests for all three features.

## 1.33.0 — 2026-11-27
Ready for the official launch: start the register empty, and empty a register that was used for a trial.

- **Reset task data** (System settings › *Task data*, administrators only): deletes every task with its activities, partner rows and contributions, for all work groups. The card shows how many of each will go and what stays: work groups, directions, sub-objectives, the dropdown lists, group members, user accounts and roles, delegations, System settings, the audit trail and restore points.
  - **Safe by design**: a restore point of all data is taken first (undo from *Backup & restore*); you type `RESET TASKS` and your password (Microsoft-only accounts: the phrase); it runs as one transaction and is written to the audit trail and the security log.
  - Task numbers start again from 001 in every group, and record ids from 1.
  - From the server: `python manage.py reset_tasks` (asks for the phrase) or `--yes`. API: `GET/POST /api/register/reset/`.
- **A new installation starts with no tasks.** `SEED_DEMO` now defaults to `false` everywhere: local Docker, Azure, and Render (which used to always load the 55 sample tasks). `SEED_DEMO=true` still loads the sample and the trial users for a trial.
- **The standard dropdown lists are part of the initial data** (workstreams, owner roles, partner roles, *needed*), so a register started without the sample is ready to use. Before, only the sample loaded them. A list already edited in Configuration is left alone.
- **First administrator from settings**: `ADMIN_USERNAME` (default `admin`) and `ADMIN_PASSWORD` create the administrator on the first start (`python manage.py create_admin`), also on Render's free plan, which has no shell. An existing account is never changed; a password that fails the password rules is reported without stopping the start. Render also asks for `INITIAL_USER_PASSWORD`, the group members' first password.
- User guide updated (English and Arabic). Tests: permissions, the phrase and the password, what is deleted and kept, the restore point, numbering from 001, the command line, an empty start with the lists, and the first administrator.

**Going live on an existing trial (Render):** set `SEED_DEMO` to `false` (and add `ADMIN_PASSWORD` / `INITIAL_USER_PASSWORD` if you want them), deploy, then System settings › *Reset task data*. Trial accounts (`tmo.officer`, `ict.team`, …) can be deactivated on User access.

## 1.32.0 — 2026-11-26
A quality release: faster pages, safer input handling, clearer error messages and a tidier type scale. No change to how anything is used.

**Performance**
- **User access** loads in a fixed handful of database queries instead of about nine per account (~555 with the sample's 70 accounts → 6). Roles, group memberships and lock states are now read in batches.
- **Master Plan, Management board › Dependencies, Links (partner and contribution rows) and task pages** no longer run one query per row for reviewers, decision makers and the "agreed both ways" check (for example Dependencies 34 → 5, Master Plan 38 → 6 on the sample).
- **Smaller first download**: the Arabic dictionary loads only when Arabic is chosen, and React and the data library are a separate file that stays cached between releases. The first script is 87 kB instead of 564 kB (28 kB instead of 167 kB compressed).
- New test: every main page runs the same number of queries with 20 tasks as with the whole sample, so a per-row query cannot creep back.

**Input handling and error messages**
- Malformed input never causes a server error any more. Fixed: a task address that is not a number (`/api/tasks/abc/`), a non-numeric `?work_group=` on the Master Plan, task directory and governance lists, a non-numeric task id in the live check, and a partner row saved without its group (now *"Choose the partner group in every partner row."*).
- A model rule checked outside a form now answers 400 with the field's message; two people saving the same unique value at once answers 409 *"This record conflicts with one that already exists… Reload the page and try again."* instead of a server error.
- The web app names the row of a nested error (*"Partners, row 2 · Need: This field may not be blank."*, not *[object Object]*), and has a plain message for every common status (not found, conflict, too large, too many attempts, server problem). All in Arabic too.
- New tests send malformed ids, query parameters and bodies to every endpoint and require a 4xx answer.

**Fonts, colours and accessibility**
- One type scale for the whole app (11, 12, 13, 14, 15, 16, 18 and 20 px, as `--fs-*` tokens) instead of 22 different sizes; nothing is smaller than 11 px. The management report keeps its fixed print sizes.
- Muted text, amber and warning colours darkened (lightened in the dark themes) to reach the WCAG AA contrast of 4.5:1 on every surface, in all four themes.
- Keyboard focus is always visible on buttons, chips, fields, tabs and menu items; touch targets are at least 40 px on phones and tablets; long codes and addresses wrap inside messages.
- The user guide's header fits a phone screen.

**Code standards and security checks**
- Stricter lint rules (comprehensions, return style, Ruff's own rules, no stray `print`); the code was brought in line.
- Static security scan with **Bandit** added to CI (no findings; reviewed false positives are marked on their line), and the OpenAPI schema is validated with warnings treated as errors (fixed: typed responses for notifications, restores and dates, and a stable enum name).
- `hashlib.sha1` used for event fingerprints is marked as not for security. `pip-audit` and `npm audit`: no known vulnerabilities.
- Tests: the throttle switch in the test settings no longer depends on the order test modules are imported.

## 1.31.0 — 2026-11-26
- **Three Global Viewers in the initial data**: Waleed Albathe (`waleed.albathe`), Abdulkareem Al-Ayuni (`abdulkareem.alayuni`) and Yousef Almotlaq (`yousef.almotlaq`), created by `load_initial_data` (on every start) with the Global Viewer role: they read every register, the Master Plan and the Management board. Their first password is `INITIAL_USER_PASSWORD` when set; otherwise an administrator gives them one on User access (*Reset password*).
- **Lock after failed sign-ins, on System settings** (new *Failed sign-ins* group, with an on/off switch):
  - **Maximum failed attempts: 5** by default (3, 5 or 10);
  - **Lock duration: 24 hours** by default (15 minutes, 1 hour, 24 hours, or *until an administrator unlocks it*);
  - **What is locked**: the account from anywhere (default), or only from the address the failures came from;
  - the sign-in page says how long the lock lasts; a lock is its own record, lasting from the failure that set it (before, it ended with the counting window).
  These replace `LOGIN_LOCKOUT_ATTEMPTS` / `LOGIN_LOCKOUT_MINUTES` (5 attempts, 15 minutes), which are no longer used.
- **Manual unlock**: User access shows when a lock ends (or that only an administrator can end it) and *Unlock* ends it at once; *See locked accounts* on System settings opens the list.
- **Password complexity, on System settings** (on by default): new passwords need **upper- and lower-case letters, a number and a special character**, with the **12-character minimum** (already the default). The password form shows the rule, and a refused password says exactly what is missing. Current passwords keep working until changed.
- User guide brought up to date (sign-in, account menu, passwords, System settings, the lock), in English and Arabic.
- Tests: the default rules, the 24-hour lock from another address, *until unlocked* and the unlock, the address scope, the switch, the range checks, complexity, temporary passwords, and the three viewers.

## 1.30.0 — 2026-11-26
- **Authenticator app at sign-in** (free multi-factor sign-in, no SMS or email needed): a new switch on **System settings**. When it is on, after the password (and after the email code, when that is on too) people enter the 6-digit code from **Microsoft Authenticator** or **Google Authenticator** (or any standard authenticator app) on their phone.
  - **First sign-in**: someone without an app is shown a QR code (and the key, to type in), with three short steps; the first code the app shows confirms it and signs them in.
  - **Every sign-in after**: only the app's current code. Codes change every 30 seconds; one step early or late is accepted for clock drift; a code once used is refused; five wrong codes end the attempt, and each counts for the account lockout.
  - **Switching it on**: the administrator sets up their own app first (proving the server's clock and the app agree); the card shows how many accounts still have to set theirs up.
  - **Account menu › Authenticator app**: set it up, or move it to a new phone.
  - **User access › Password and sign-in › Reset app**: for a lost phone; the person sets it up again at the next sign-in. The list shows an *Authenticator app* badge.
  - The app's key is stored encrypted (like the SMTP password); set-ups and resets are in the audit trail. People who sign in with Microsoft are not affected.
  - From the server: `python manage.py signin_code off --app`.
  - API: `GET/POST /api/auth/authenticator/`, `POST /api/auth/authenticator/confirm/`, `POST /api/auth/users/{id}/reset-authenticator/`; the sign-in answers `method: email | app | enroll`.
- An email code that could not be sent at sign-in now answers 400 at once (it was 503, which the page retried as a server starting up).
- New dependency: `segno` (QR codes, pure Python). Tests: the RFC 6238 reference codes, set-up at the first sign-in, replay refused, the email code then the app, the switch needing the administrator's own app, the reset. Checked in the browser with codes computed like a phone.

## 1.29.0 — 2026-11-26
- **Outgoing email and the email code at sign-in can be switched on from System settings, and are checked first.**
  - Both switches are always clickable. Before, each stayed greyed out (email until a server was typed, the code until email was on) with no word why; now the page says what to do first.
  - **Outgoing email**: switching it on (and *Check and save* while it is on) first connects to the SMTP server with what is typed, TLS and sign-in included, without sending anything; it turns on only if that works, and otherwise says why in plain words (wrong name, port refused or not answering, TLS choice, user name or password refused, with the Microsoft 365 hint). A password typed but not yet saved is no longer lost when switching on. New **Check connection** button. Switching email off while the code depends on it turns the code off too, after a confirmation.
  - **Email code at sign-in**: switching it on emails a code to the administrator, which must be typed back in a dialog (with *Send a new code*). This proves the codes arrive before anyone depends on them. API: `POST /api/auth/settings/mfa-code/`, then `PATCH /api/auth/settings/` with `mfa_confirm_code`.
- **Fixed: email sent right after a settings change could vanish.** Each server worker kept the settings for 10 seconds, so a test email or sign-in code handled by another worker could be written to the server log while the page said "sent". Email and the sign-in code now always read the saved settings.
- **Fixed: a failed test email made the page wait and retry** as if the server were down (it answered 502, which the page retries while a server starts). It now answers 400 with the reason at once; so does the new connection check.
- **TMO Action Center is now "TMO review"** (`/tmo-review`; the old address still works).
- Tests: the connection check (success, refused sign-in, refused port, no STARTTLS, stored password), the confirmation code (right, wrong, used once, no email address). Checked end to end in the browser against a real local SMTP server with three server workers: email on, test email received, code confirmed, another user signed in with an emailed code, email off.

## 1.28.3 — 2026-11-23
- **Everything on one Azure VM**: new `docker-compose.azure-db.yml`, used together with `docker-compose.azure.yml`, runs PostgreSQL 16 as a container next to the application, reachable only inside the VM, its files in `PG_DATA_DIR` (a data disk, e.g. `/datadisk/postgres`).
- **`deploy/azure/backup-local-db.sh`**: nightly database dump plus the application export, 30 days kept on the VM, copied to an Azure Storage container with azcopy; stops before deleting old copies if a dump comes out empty.
- **Azure Portal guide, Part B**: the one-VM layout step by step: VM size, the data disk (format and mount), a storage account for off-VM backups, `.env`, start, backups and restore, updates, alerts and a go-live checklist.

## 1.28.2 — 2026-11-23
- **TMO Action Center text at the same size as the other pages.** Task titles, IDs, details, waiting days and approvers now use the type scale of the tables on Leader approvals and the Task Register (12.5px titles, 11.5px details, IDs in the usual blue mono without underline), with tighter cards, so more tasks fit on the screen.

## 1.28.1 — 2026-11-21
- **Azure VM deployment brought up to date** (`docker-compose.azure.yml`): every setting the application reads is passed through (`EMAIL_USE_SSL`, `EMAIL_TIMEOUT`, `DJANGO_HSTS_PRELOAD`, `REGISTER_DATE_MIN` / `MAX`, `SEED_DEMO_RESET`); `APP_PUBLIC_URL` defaults to `https://<APP_DOMAIN>`; Caddy starts once the frontend is healthy; comments on what System settings overrides and what the secret key protects.
- **`APP_STAGE`** in `.env` for builds on the VM; the GitHub images take the repository variable `APP_STAGE`. `off` (or empty) hides the *Under development* mark.
- **New guide: [docs/deploy-azure-portal.md](docs/deploy-azure-portal.md)**, the whole Azure setup step by step in the Azure Portal (network, PostgreSQL Flexible Server with private access, VM, DNS, SSH, Defender, budget, alerts). The CLI guide now points to *User access* and *System settings* instead of the Django admin.

## 1.28.0 — 2026-11-20
- **Management board** (was *Management report*; the old address still works): one page with **four reports** for the board, picked from cards at the top, each previewed as A4 pages and saved as PDF in one click, in English or Arabic:
  - **Board summary**: the two pages of 1.27.
  - **Master Plan timeline** (landscape): every task in the Master Plan by work group, with direction, dates, working days and a bar on a month scale, today marked, and coloured by finished / running / still to start.
  - **Work group scorecards**: one page per group, with its leader, figures, readiness, what it needs from other groups and what they need from it (agreed, waiting, rejected), the groups it works with, and its tasks with stage, check and finish date.
  - **Dependencies and decisions**: a matrix of who depends on whom (coloured by how far the links are agreed), the open links (rejected first, with the reviewer's note), and every decision of the last 30 days: leaders on tasks and links, the TMO including or sending back.
- **Board pack**: all four reports in one PDF, after a cover page with the contents.
- Every report follows the work group chosen in the side menu; each download is recorded in the audit trail with the report's name. New endpoint `GET /api/reports/dependencies/`.

## 1.27.0 — 2026-11-20
- **TMO Action Center** (new page for TMO Officers and administrators, with a count in the menu): every task its work group leader approved, the longest waiting first, with its plan dates, direction, partners, activities, who approved it and the days it has waited (amber from 7 days, red from 14). Filter by *Ready to include*, *To fix first* or *Waiting 7+ days*, or search; include a task, send it back with a reason, or tick several tasks whose check is OK and **include them at once**. Below, the TMO's decisions of the last 30 days (included, or sent back with the reason). `GET /api/tmo-desk/`.
- **Management report** (new page for administrators, the TMO and Global Viewers): the board summary on two A4 pages, with headline figures, readiness by stage, the Master Plan (planned progress, running now, plan window), links between groups, what needs attention, every work group (leader, stages, share approved, Not OK, progress) and what finishes in the next 30 days, with a line for the reviewer's signature. **Download PDF** saves it in one click, in English or Arabic as on screen; choosing a work group in the side menu gives that group's own summary. Each download is recorded in the audit trail. `GET /api/reports/board-summary/`.
- *Programme overview* is now **Overview**.
- The *Under development* mark is no longer on the sign-in page (it stays beside the page titles).
- The Master Plan's Gantt timeline no longer has its own full-screen button; the page's *Full screen* button above it shows the whole schedule. The Task Register's Gantt keeps its own.
- **Reference data**: each list now has one short line under its title; the full explanation moved to the (i) beside the title.
- Arabic for all of it, and the user guide covers the two new pages.

## 1.26.0 — 2026-11-20
- **Account menu in the page header.** The signed-in person's name (with initials) now sits at the top right, after *+ New task*. It opens a menu with the full name, email and roles, the four themes, *Change password* and *Sign out*; Esc or a click outside closes it. The bottom of the side menu no longer carries these, so the menu has more room for pages.
- **"Under development" mark**: an amber tag with a pulsing dot beside every page title and on the sign-in page, with a tooltip saying that features may change and the data may be sample data. It comes from `VITE_APP_STAGE` at build time (`APP_STAGE` in Docker Compose): empty hides it, another word (for example *Pilot*) replaces it.
- **Notifications stay until the work is done.** Confirmed in the browser and covered by a new test: opening an item from the bell and leaving without approving, rejecting or changing the status keeps it in the list (and in the count); it leaves the list only once the action is taken (by that person or anyone else who can take it). Opening the bell only clears the *New* marks.
- Arabic for the new texts; the user guide describes the account menu and the mark.

## 1.25.0 — 2026-11-20
- **System settings page** (administrators, *Administration › System settings*), every policy with its own on/off switch, saved at once and recorded in the audit trail:
  - **Outgoing email**: the SMTP server, port, security (STARTTLS / SSL / none), user, password (stored encrypted, never shown again) and sender, with a test message to any address. Off: the server's environment (`EMAIL_HOST` …) is used, if set.
  - **Email code at sign-in** (moved here from Configuration), with the code's validity.
  - **Password expiry** after 60, 90 or 180 days: when it is due, the application shows only a password form until a new one is chosen. The count starts when the rule is switched on, so nobody is asked at once; Microsoft sign-in accounts are not affected.
  - **Minimum password length** (8–16 characters; 12 by default). Common, all-digit and name-like passwords are refused in any case, and a new password must differ from the current one.
  - **Automatic sign-out** after inactivity (15 minutes to 8 hours) and a **maximum session length** (8 hours to 7 days), each switchable.
- **User access page** (*Administration › User access*), instead of the Django admin site: every account with its email, roles and status; search and filters (no email, locked, must change password, by role or work group); create an account (with a temporary password shown once, to be changed at the first sign-in); edit names and email; deactivate; give or remove the programme roles (Admin, TMO Officer, Global Viewer) and one role per work group (Leader, Focal Point, Member), kept in step with the group's member list and leader; reset a password; unlock an account locked by failed sign-ins (from every address). An administrator cannot remove their own Admin role or deactivate themselves, and one active administrator always remains.
- **Clearer page names**, and an *Administration* part in the menu: Overview → **Programme overview**, Activities → **Task activities**, Data Quality → **Data quality check**, Governance → **Leader approvals**, Configuration → **Reference data** (at `/reference-data`; the old address still works), System issues → **System errors & alerts**. The user guide follows (and covers the new pages).

## 1.24.0 — 2026-11-20
- **Email code at sign-in (multi-factor), off by default.** An administrator switches it on in **Configuration › Sign-in security** (with the code's validity, 5–30 minutes, and a test email). After the password, a 6-digit code in English and Arabic goes to the person's email; the sign-in page asks for it, submits it as soon as six digits are in, and can send a new one after 30 seconds. Codes are kept only as a keyed hash, work once, expire, and 5 wrong ones end the attempt (counting towards the lockout). The page refuses to switch it on without outgoing email and names the accounts without an address. `manage.py signin_code off` turns it off from the server. New settings: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`, `APP_PUBLIC_URL`.
- **Delegates for absent leaders.** On the Governance desk a leader (or an administrator) names a person of the group, for up to 90 days. While it runs, the delegate gets the group's approvals in the bell and on the Governance desk, with a banner naming whom they stand in for, and approves or rejects in the leader's place; they read the group's register but do not edit it. One delegation at a time per group; the leader can cancel it at once; the delegate is told by email; the audit trail records it.
- **User guide** in English and Arabic at `/guide`, for everyone (even before signing in): getting started, roles, the way of a task, a part for Focal Points, Team Leaders and the TMO, the pages, notifications, and questions. Searchable, with role shortcuts, a contents list that follows the reading, a phone layout and a clean print (or PDF). Linked from the page header and the sign-in page.
- A group member's email (Configuration › Group members) now becomes the email of their account.

## 1.23.0 — 2026-11-20
- **Full screen for the Gantt timelines:** the Task Register's *Gantt timeline* (and the Master Plan's, which uses the same view) opens full screen with its grouping and stage colours; Esc or *Exit full screen* goes back.
- The **Full screen** button now sits on the same line as the status colours, at the end of the tools, on the Gantt timelines and on the *Activity timeline*, in English and Arabic.

## 1.22.0 — 2026-11-20
- **Leaders approve or reject, nothing else.** The *Remove* button is gone from the Governance desk and the task page: a leader decides on a link from another group (Direct, Enable or Support task) by approving it or rejecting it with a reason, and the other group changes its own task. The `POST …/remove/` API is withdrawn.
- **Links with other groups: the orbit diagram is back**, made clearer: the busiest groups sit at the top; each circle carries its total and a ring split amber (we need from them) / blue (we deliver to them); under each code, ↓ and ↑ give the two numbers; a line above the diagram names the group you point at with its numbers; two headline figures (needed from / delivered to other groups); a legend with the arrow styles. The diagram and the *Links by group* chart sit side by side again. Full screen keeps the card of the picked group (no "Pick a group" prompt).
- **Notification bell:** a round blue medallion with a filled bell and ringing waves while work waits (plain when nothing does); the count is a standard red badge, larger, bold and ringed so it reads on any theme; the bell swings and the badge pulses when something new arrives.

## 1.21.0 — 2026-11-20
- **Action centre (notifications).** A bell in the page header shows how many things wait for the signed-in person; its panel lists them, most urgent first, grouped as *Sent back to you*, *Waiting for your decision* and *To complete*, each with the task, who acted, when, and the reason when work was returned. People with several roles can filter by role (Focal Point, Leader, TMO).
  - **Focal Point:** tasks rejected by the leader or sent back by the TMO (with the reason), links the other group's leader rejected, other tasks in Needs completion.
  - **Team Leader:** the group's tasks Ready to include (approve or reject), links other groups record with the group waiting for review.
  - **TMO Officer:** Leader Approved tasks (include in the Master Plan or send back).
  - Clicking an item opens the task (or the Governance row for a link) with a hint saying what to do there and the place to act highlighted; if someone already did it, the page says so.
  - Items are worked out from the register, so they leave the list by themselves once done. Items that arrived since the list was last opened are marked **New**; the bell rings once for them, a short note appears when new work arrives while the app is open, and the browser tab shows the count. Refreshed every minute, on returning to the window and after every change.
  - New API `GET /api/notifications/` and `POST /api/notifications/seen/`; new table `register_notificationstate` (migration 0013). English and Arabic, right-to-left, phone layout, keyboard (arrows, Esc) and reduced motion supported.

## 1.20.0 — 2026-11-20
- **Leader decisions are Approve or Reject only**, on the group's own tasks and on the links other groups record with it. *Ask to clarify* and *Change the timeline* are gone; the reason is optional for both (still required to remove a link). Older clarification and timeline decisions stay visible and can be decided again; the Governance filter shows them only while some remain.
- **Status workflow on every task:** the task page and the edit form show the readiness flow as an animated stepper — Prepared (Draft / Needs completion) → Ready to include → Leader Approved → In Master Plan — with who took each step, their role and when; the current step pulses, and a task sent back shows who returned it and why. The task page adds the full history of steps with every decision's reason. New API `GET /api/tasks/{id}/workflow/`, built from the audit trail and completed from the task's fields for data loaded before it. Reduced motion, Arabic and right-to-left supported.
- Demo data: old sample decisions are mapped (questions → waiting, new dates → approved with their note).

## 1.19.0 — 2026-11-19
- **New readiness flow:** Draft / Needs completion (the Focal Point prepares) → **Ready to include** (submitted to the leader) → **Leader Approved** (new status, for the TMO) → **In Master Plan**.
  - The **Team Leader** decides on every task of the group once it is Ready to include, whatever its type: approve → *Leader Approved*; reject or ask to clarify → *Needs completion*, with the note. The leader's desk (Governance › *Our tasks to approve*) lists only tasks that are Ready to include.
  - The **TMO** decides on Leader Approved tasks (Master Plan › *TMO decisions*): include → *In Master Plan*, or **send back** → *Needs completion* with a required reason. A task in the plan can also be sent back, with a reason. The reason shows on the task and in its check.
  - The **Focal Point** edits and deletes tasks (and their activities, partners and contributions) only while they are **Draft** or **Needs completion**; it can withdraw a task to Draft until the leader decides. Submitting again resets the leader's decision.
- **"Coordinator" is now "Focal Point"** everywhere: the role *`<CODE>` Team Focal Point* (renamed, users kept), the member type, Entra ID `TaskRegister.FocalPoint.<CODE>` (old names still work), Arabic *نقطة الاتصال*.
- **Overview:** new charts (tasks by readiness, check results, tasks by work group or by type, planned finishes per month); paging for *Coverage by direction* and *Coming up*; *Recent changes* removed (it remains in the audit trail).
- **Task Register:** the *Table* view is named **List**. A task's page and its edit form have **Back to Task Register**, returning to the list as it was left.
- **Deleting a task** says how many activities are deleted with it and takes an optional reason, kept in the audit trail.
- **Activities:** the *Activity timeline* comes right after the figures and opens **full screen**; *Workload by owner* pages its rows; new charts: activities by status, and activities by work group (or by task).
- **Links with other groups:** the diagram is now a standard **flow (Sankey) diagram**, full width: partners on the left, the group in the middle, receivers on the right, ribbons as thick as their rows. Picking a group enlarges and highlights it with its numbers. Full screen shows only the diagram.
- **Check** is renamed **Data Quality**, comes right after Activities in the menu, and every section pages its rows (old links to `/check` still work; `/data-quality` too).
- Confirmation dialogs can ask for a reason (required for the TMO's send back, optional for deleting).
- Migrations `accounts 0004`, `masterdata 0009`, `register 0012`; backup format 9 (older backups restore into the new flow). Demo data covers every stage.

## 1.18.2 — 2026-11-18
- **Fix: sign-in behind Render's forwarding could still fail with *Unexpected token '<'*.** Under `/api/`, every error is now JSON with its reason, never one of Django's HTML pages: a refused security check (CSRF), an address not in `DJANGO_ALLOWED_HOSTS`, an unknown address and a server error. The sign-in page shows the reason and the setting to change, for example *"The address in the browser (https://task-register-elty.onrender.com) is not in DJANGO_CSRF_TRUSTED_ORIGINS of the API"*. Refused checks are written to the security log with the browser's address.
- The web app retries only when the API cannot be reached (502/503/504, no connection, or a "loading" page); any other web page shows its HTTP status instead of a parse error.
- Render guide: the causes of this message and where to fix each.

## 1.18.1 — 2026-11-18
- **Fix: sign-in on Render showed *Unexpected token '<', "<!DOCTYPE"… is not valid JSON*.** When the free API is asleep, Render answers with its own HTML page while the API starts. The app now recognises such a page. Reads and the sign-in steps wait and try again for up to 90 seconds; the sign-in button shows *Starting the server…* with a short note, and signs in on its own once the API is up. If the API still does not answer, a plain message says so. Changes (saves, deletes) are never sent twice.
- Render guide: troubleshooting for this message (sleeping API, a different API address, an API that failed to start).

## 1.18.0 — 2026-11-18
- **A richer demo for the board:** the sample now has **55 tasks in all 13 work groups** (was 20, mostly ICT) and **149 activities**, from the new file `backend/apps/register/fixtures/demo_more.json`.
- **Governance in action:**
  - *Other groups asking ICT:* HR, Finance, Construction, Engineering and Others have tasks that need something from ICT. Eight wait for the ICT Team Leader's decision (`shadi.alghanim`), while others show an approval, a request for clarification, a proposed new date and a rejection with its reason.
  - *ICT asking others:* ICT tasks that need HR, Finance, Supply Chain, Equipment, Support Services or Project Management wait for those leaders, or carry their answer (for example Finance rejects the disaster-recovery budget for 2027; HR proposes a new date for awareness training).
  - *Between other groups:* Project Management, Construction, Finance, Equipment, Production, Supply Chain, Support Services and Bidding & Commercial also link with each other.
  - *Direct tasks:* every approval state: approved, waiting, asked to clarify (PM-T006) and rejected (SS-T011). Each decision names the leader of the group that made it.
- Tasks the ICT register already pointed to (CM-T005, CM-T011, ENG-T007, FIN-T002, FIN-T009, SCM-T003, SCM-T006, SS-T004, SS-T009) now exist, so those links are agreed in both registers.
- Every Ready or Master Plan task in the sample passes the automatic check; a few drafts and tasks that need completion keep their issues, so the Check page has something to show.
- `seed_demo --core-only` loads only the first 20 tasks (used by the tests). New tests cover the whole sample.
- To see it on an existing demo: `python manage.py seed_demo --reset` (on Render: set `SEED_DEMO_RESET=true` for one deploy).
- No database change.

## 1.17.0 — 2026-11-18
- **Links between work groups, redesigned:** circles sized by their number of links, curved arcs that flow, a glowing centre. **Clicking a group enlarges and highlights it** (gold, with a pulsing ring), shows the number of rows on each of its arcs, and fades the others; the tables below follow the pick. Hovering previews the same highlight.
- **Full screen** for the diagram (button above it, Esc to leave), with a card for the picked group (what we need, what we deliver, all links, *Show the rows*) or, with no pick, the groups with the most links.
- **Configuration, every list:** paging (10, 20 or 50 rows), and search across each list's main fields (work groups: code, name, mission, leader; directions: ID, group, title, meaning; members: name, group, type, account, job title, email, phone; lists: value, definition, group). All words typed must match.
- **Add and edit in a dialog** for work groups (code, name, weight, mission, leader), directions, members and every list value. After saving, the table refreshes at once, jumps to the saved row and highlights it.
- **Confirmation before anything that cannot be undone or that others will see**, in one dialog that names what is affected: every delete (tasks, activities, work groups, directions, members, list values), removing a task or a link, rejecting, releasing a task from the Master Plan, sending a task back to draft, going back to a restore point, resolving all issues. **Cancel with unsaved changes** (task form, activity, configuration dialogs) asks before discarding.
- **Sign-in page:** the work groups circling the sign-in card on two slow orbits, a light travelling around the card, *Show password* and a Caps Lock warning. Built so that it draws faster than before (no blur filters while things move; the moving dots are left to the graphics card), and it stands still for people who prefer reduced motion.
- Arabic for all the new text, and for the work-group names of the initial data.
- No database change.

## 1.16.0 — 2026-11-18
- **Initial data of the organisation**, loaded on start (`load_initial_data`, file `backend/apps/masterdata/initial_data/initial_data.json`):
  - the 13 work groups with the names, **mission** and **weight** from *Directions from Leadership – Group-Wise*, and their **103 directions** with what each means;
  - **78 sub-objectives**, each assigned to its work group as in *13 Groups Subobjectives* (Bidding & Commercial has none);
  - **75 group members (69 people)** from *Task Register Group Focal Points* (sheet *Final*), each a **Leader**, **Coordinator** or **Member** as noted in front of the name (no note: Member), and **one sign-in account per person** with the matching role in each of their groups.
- **Roles renamed and extended** (users keep their roles): *Administrator* → **Admin**, *Viewer* → **Global Viewer**, *`<CODE>` Team* → **`<CODE>` Team Coordinator** (adds, edits and removes the group's tasks), *`<CODE>` Group Leader* → **`<CODE>` Team Leader** (full control of the group, including governance: approve, reject, clarification, timeline, remove). New **`<CODE>` Team Member**: reads the group's whole register, changes nothing. All three are created, renamed and removed with the work group.
- **Group members:** new *Type* (Leader, Coordinator, Member) and *Account* columns, a type filter, and the type in the member dialog. The type sets the account's role; one Leader per group, kept in step with the leader in Configuration › Work groups and with the role in the admin site. A Team Leader may edit the contact details of the group's members.
- **Sub-objectives belong to a work group:** the task form offers only the task's own group's; another group's is refused on save. Configuration › Sub-objectives shows and filters by group.
- **Work groups:** mission and weight (%) shown and editable in Configuration.
- **Change password** in the menu, for every user.
- Entra ID: `TaskRegister.Coordinator.<CODE>` and `TaskRegister.Member.<CODE>` (the older `TaskRegister.Team.<CODE>` still gives the Coordinator role).
- Settings `LOAD_INITIAL_DATA` (default true), `INITIAL_USER_PASSWORD`; on Render `SEED_DEMO_RESET=true` reloads everything once. The demo now uses the real groups and people; demo users: `admin`, `tmo.officer`, `committee.viewer`, `ict.team`, `hr.team`, `fin.team` (Coordinators) and `hr.member` (HR Team Member).
- Migrations `accounts 0003` (role renames) and `masterdata 0008`. Backup format version 8; older backups restore with their roles renamed. The Excel export adds the mission, weight, member type and account.

## 1.15.0 — 2026-11-18
- **Group Leader role:** every work group now has its own role, `<CODE> Group Leader` (for example *HR Group Leader*, *FIN Group Leader*), created, renamed and removed with the group like the team role. Give it in the Django admin site like any role, through Microsoft Entra ID (`TaskRegister.Leader.<CODE>`), or by picking the leader in Configuration › Work groups; the two always agree, and each group has one leader (giving the role to someone else moves it).
- A Group Leader does everything the group's team does, plus governance:
  - the group's **own Direct tasks**: approve, reject, ask to clarify, or remove them;
  - **other groups' Direct and Enable / Support tasks that involve the group** (their partner rows naming it, their contributions to it): approve, reject, ask to clarify, change the timeline, or **remove** the link from their task.
- **Remove:** takes the link out of the other group's task, with a required reason; not for tasks already in the Master Plan (the TMO releases them first). The removal is in the audit trail, and the other group sees it, with the reason, in its recent changes.
- Governance page: the second tab is now *Other groups' tasks with us*, shows each task's type (Direct, Enable, Support) and filters by it. The Remove button is also on the task page next to the leader's decisions.
- Team members now also see audit entries about their own work groups' tasks (for example a removal by another group's leader), not only their own actions.
- Migrations `masterdata 0007` (creates the leader roles and gives each one to the group's current leader) and `core 0005`. Backup format version 7; older backups restore and get their leader roles.

## 1.14.1 — 2026-11-18
- **Fix: work group list in the side menu.** The selector had a see-through background, so on some systems (notably Chrome on Windows) the opened list showed white names on a white background. It now has a solid background, and the list shows dark text on white with the current group highlighted, in every theme (contrast 10:1 or better).

## 1.14.0 — 2026-11-18
- **Task description:** an optional description next to the task name (scope, expected result, what partner groups or the TMO should know; up to 3,000 characters, line breaks kept). It shows under the title on the task page, on a line in the Task Register (full text on hover), in the shared view of partner groups, in search, and in the Excel export. Changing it sends an approved Direct task back to its leader, like the other task fields.
- **Group member details:** job title, email and phone (all optional) in Configuration › Group members, edited in a dialog with checks: a complete email address, used by one member only, and a phone number written with digits. Email and phone are links in the list; the job title appears next to the name when choosing an activity owner. Excel export includes them.
- **Audit trail page** (Administrators, the TMO and the committee): everything that happened, with who, when, which record and work group, from which address and browser, and **the values before and after** for every changed field (tasks with their partner rows and contributions, activities, configuration, leader decisions and link reviews, readiness changes). Failed sign-ins and changes made in the Django admin site are included. Filter by user, action, record type, work group, dates and free text (searching the changed values too), open an entry for its details, and download the filtered trail as CSV (formula-safe).
- **System issues page** (Administrators): server errors with their traceback, errors in users' browsers (a page that failed to draw, a script error), and security warnings (failed sign-ins, lockouts, refused requests, rate limits, CSRF failures). The same problem is counted on one row; each row shows when it was first and last seen, the request, user, address and browser. Mark issues resolved with a note, reopen them, or resolve all shown. The menu shows the number of open errors. Events are kept for 90 days (`SYSTEM_EVENT_RETENTION_DAYS`).
- **A page that fails no longer goes blank:** it shows a message with *Reload the page* and *Go to the overview*, and the error reaches the System issues page.
- Dialogs open above the sticky page header.
- Migrations `core 0004` (audit details, system events; existing entries keep their author's user name), `masterdata 0006`, `register 0011`. Backup format version 6 (versions 2 to 5 still restore). The Excel export adds an *Audit trail* sheet (latest 5,000 entries).

## 1.13.0 — 2026-11-18
**Security (OWASP Top 10)** — see SECURITY.md for every control by category.
- **Account lockout** after 5 failed sign-ins (per user name and client; 20 from anywhere), for 15 minutes, also on the Django admin sign-in. Same answer for unknown user names. Settings `LOGIN_LOCKOUT_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`.
- **Session limits:** ends after 60 idle minutes and at the latest 10 hours after sign-in (`SESSION_IDLE_MINUTES`, `SESSION_ABSOLUTE_HOURS`); the app returns to sign-in with a notice. On HTTPS the cookies are `__Host-sessionid` / `__Host-csrftoken`.
- **Passwords** need at least 12 characters (was 10). Existing passwords keep working.
- **Security log** (`security` logger): sign-ins, failures, lockouts, sign-outs, ended sessions, refused requests, rate limits, backups and restores, with user and client address, never secrets. Sign-outs are also in the audit log.
- **Headers:** API answers carry `Cache-Control: no-store`, a deny-all Content-Security-Policy, `Permissions-Policy` and `Cross-Origin-Resource-Policy`. The Render static site now sends the same strict CSP and security headers as the Docker nginx; the Render API redirects to HTTPS with HSTS.
- **Excel export:** text that starts with `=`, `+`, `-` or `@` is written as text, never as a formula (formula injection).
- **API description** (`/api/docs/`, `/api/schema/`) for Administrators only; `API_DOCS_ENABLED=false` removes it.
- Restore accepts `.json` files only. Rate limits and lockouts count real clients behind proxies (`DJANGO_NUM_PROXIES`: 1 for Docker, 2 for Azure with Caddy). Rate-limit and lockout counters live in a shared database cache table (migration `core 0003`).
- **Dependencies:** React Router 7, Vite 7; CI job *Dependencies* runs `pip-audit` and `npm audit` on every push. No known vulnerability in shipped packages.

**Look and feel**
- New palette aligned with the Al-Ayuni logo blue, with survey gold for what is current. The side menu is a drafting sheet with a fine grid and a gold line on the current page. Dark, Desert gold and Aurora night themes are kept.
- The intended fonts are now bundled (Archivo for titles and figures, IBM Plex Sans for text, IBM Plex Mono for codes); before, English fell back to system fonts.
- Sticky page header with one line saying what each page is for; sentence-case labels; calmer panels, tables with row highlight, clearer focus rings on fields.
- **Confirmations:** a short toast after each change (*Task saved.*, *Decision recorded.*, *Changes saved.*, *Removed.*).
- No dead ends: a page the user cannot use explains why and offers the way back (for example *Back to ICT-T030*); a friendlier page-not-found.
- Task Register table fits without cutting the Readiness and Check columns: partner codes wrap and planned dates stack.
- Faster first load: pages load when first opened (the main bundle is 18% smaller). A *Skip to content* link for keyboard users.

## 1.12.0 — 2026-11-18
**Data validation**: the API refuses data that breaks these rules, and the forms show the problem next to the field before saving (in English and Arabic).
- **Task dates:** the planned finish is on or after the planned start (the same day is fine). Both dates fall in the register's range, 2024-01-01 to 2035-12-31 by default (`REGISTER_DATE_MIN` / `REGISTER_DATE_MAX`), which catches typing slips like 0207 for 2027.
- **Task dates hold their activities:** when a task's dates change, every activity must still fit inside them; the message names the activities that would fall outside. A task with activities cannot lose its planned dates.
- **Activity dates:** the finish is on or after the start; the start is on or after the task's planned start and the finish on or before the task's planned finish; an activity starts after its predecessors finish, and an activity cannot be moved to finish on or after the start of an activity that follows it. A task without planned dates gets no activities until its dates are set. Partial edits are checked against the saved values.
- **Text fields:** the task title and the activity name are trimmed and need at least 3 characters with words (not just spaces, digits or dashes).
- **Links:** their task numbers must be written like `HR-T012`; a contribution goes to another work group; a group or member that was made inactive cannot be newly picked (rows already pointing to it keep working).
- **Proposed dates** in a leader's *Change timeline* decision fall in the same range.
- The date pickers only offer allowed dates (the task's dates in the activity form; the start before the finish). The task form's live check shows the date rules as errors and Save goes to the step with the problem.
- `/api/auth/me/` returns `date_range`. Error messages from the API now read as sentences instead of starting with the field's code.

## 1.11.0 — 2026-11-18
Governance by **work group leaders**, a Gantt view of the register, and up to twenty partners and contributions per task.
- **Work group leader (new role):** each work group has one leader (Configuration › Work groups › *Leader*, picked from active users) and one or more team members. The leader is also a member of the group's team and shows as *`<CODE>` Leader* in the user's roles. Migration `masterdata 0005` adds `WorkGroup.leader`.
- **Leader approval of Direct tasks:** every Direct task carries the leader's decision: *Waiting for review*, *Approved*, *Needs clarification* or *Rejected*, with a note, who decided and when. A Direct task cannot go into the Master Plan until its leader approves it. When a team member changes what was approved (title, direction, workstream, sub-objective, owner role, dates), the approval goes back to *Waiting for review*. The leader can also remove a task that is not valid.
- **Leader review of dependencies:** the leader sees every link other groups record with the group, partner rows that name it (*they need from us*) and contributions to it (*they deliver to us*), and answers each with *Approve*, *Reject*, *Needs clarification* or *Change timeline* (with a proposed date). The other group sees the answer on its task, on the Links page and in its check: a rejection is an error, a question or a new date a warning. A row that is saved unchanged keeps its review; a changed row is reviewed again.
- **Governance page:** the leader's desk, with two tabs: *Direct tasks* and *Dependencies from other groups*, each with the number waiting and a filter by decision. The menu item shows the count waiting for the leader. The TMO, administrators and the committee see every group's decisions, read-only.
- **Register: Table or Gantt timeline.** The Register page has two tabs: the table as before, and a Gantt timeline of the same tasks (the same filters apply), grouped by direction, workstream, lifecycle stage or work group. The tab is kept in the address (`?view=gantt`).
- **Up to twenty** partner groups and twenty contributions per task (was five), in the form, the API and the check.
- API: `GET /api/tasks/governance/?work_group=`, `POST /api/tasks/{id}/approval/`, `POST /api/partners/{id}/review/`, `POST /api/contributions/{id}/review/`, `GET /api/tasks/timeline/`, `GET /api/work-groups/leader-candidates/`. Migration `register 0010` adds the decision fields.
- **Backup:** format version 5 (with leaders and decisions); versions 2 to 4 still restore. The Excel export adds the leader's approval and the review of each partner row and contribution.
- Trial users `ict.leader`, `hr.leader` and `fin.leader`; the sample data carries approved tasks and links, one question and one proposed new date.

## 1.10.0 — 2026-11-16
- **Links page charts:** *Links between work groups*, a diagram with the selected group (or ALL) in the centre, amber arrows for what our tasks need from each group and teal arrows for what we deliver to it (arrow width = number of rows); click a group to filter both tables to it. *Links by group* counts the same links per group as bars; click a bar to see its tasks. The summary API returns them as `links_by_group`, with drill sets `need_from:<code>` and `deliver_to:<code>`.
- **Master Plan Gantt grouped your way:** group the timeline by **Direction**, **Workstream**, **Lifecycle** stage or **Work group**, and show all tasks or only those in the Master Plan. Bars are coloured by lifecycle stage, with a legend; the choice is remembered per browser. The master-plan API accepts `?all=1` and returns each task's direction title and workstream.
- **Sign-in page:** renamed *TMO Task Register*, with a moving background (soft lights and a faint grid), the Al-Ayuni logo, what the register is for, the road to 2027, and a glass sign-in card. Works in Arabic and on phones.
- **No version numbers on the pages:** the side menu shows *TMO Task Register* instead of a version badge. The browser tab reads *TMO Task Register*.
- **Smoother pages:** pages fade in; data stays fresh for 30 seconds so going back shows it at once; loading places keep the page's shape.
- **A calmer task form (new and edit):** a progress bar over the steps; each step slides in and starts at the top; the steps and the live check stay in view while a long step scrolls; the Cancel / Back / Next / Save bar stays at the bottom of the screen; larger inputs with a clear focus ring; partner and contribution rows ease in; the live check shows when it is checking, with each problem's label above its message; an *Unsaved changes* marker, a warning before leaving with unsaved changes, and **Ctrl + S** to save from any step.

## 1.9.1 — 2026-11-16
- **Render Blueprint:** `render.yaml` creates a free Postgres database, the Django API (native Python runtime) and the React static site in one step, without Docker. The static site forwards `/api`, `/admin` and `/static` to the API, so sign-in cookies and the CSRF check work as on one address. Guide in `docs/render.md`.
- Settings: on Render the API's public host name (`RENDER_EXTERNAL_HOSTNAME`) is added to the allowed hosts automatically.

## 1.9.0 — 2026-11-16
Brings the application in line with the TMO Task Register prototype v1.9.
- **Right-to-left timelines in Arabic:** the Master Plan Gantt and the Activities timeline start on the right with the first month and run leftwards; the task column sits on the right and bars grow from the right. The month bar charts are mirrored too, with their value axis on the right. English task names in the Gantt are cut at their end, not their start.
- **Two new themes:** the side menu now has a theme picker with four swatches: Light, Dark, **Desert gold** (warm sand and copper, gradient menu, soft dunes behind the page) and **Aurora night** (deep indigo with green and violet lights, glass-like panels). The choice is kept per browser; without one the app follows the device's light or dark setting.
- **Menu icons:** each menu item has a line icon instead of a number; the current page's icon is highlighted in gold. The collapsed menu shows the icons alone, and phones show them in the scrolling menu.
- The Gantt opens near today only when today is well into the plan, so the start of the plan stays in view otherwise.

## 1.8.0 — 2026-11-16
Brings the application in line with the TMO Task Register prototype v1.8.
- **Partners, up to five:** in the task form (step 2, Who it involves) partner rows are added with *+ Add partner* and removed with *✕ Remove*, up to five per task, with an "N of 5" counter. A group already named on another row is not offered again; a row without a group stops the save and is flagged by the live check.
- **Contributions, up to five:** an Enable or Support task records its contributions with *+ Add contribution*, each with the group it helps, what it delivers, when they need it and their task number. The check asks for at least one. `Contribution` is now a list per task (`contributions` in the API, with a `slot` number); migration 0009 keeps every existing contribution as contribution 1.
- **No more "table A / table B":** the app, the check messages, the Excel export (sheets *Partners* and *Contributions*, partner groups 1 to 5 and a contributions count) and the docs say Partners and Contributions. The task's Links tab shows "N / 5" for each list.
- **Brand:** the Al-Ayuni logo in the side menu and on the sign-in page, and an animated **Final Mile to 2027** strip: a shining title over a road that fills to today's share of the program (1 Sep 2026 to 31 Oct 2027), with a runner, the 2027 flag and a tooltip with the days to go. Animations stop when reduced motion is requested; the collapsed menu shows a small logo only.
- **Backup:** format version 4. Version 3 (1.7) and version 2 (1.5) backups still restore.
- Arabic: the interface strings follow the prototype v1.8; saved times (audit log, last change, backups) use Arabic month names too.

## 1.7.0 — 2026-11-15
Brings the application in line with the TMO Task Register prototype v1.7 (the version number follows the prototype).
- **English / العربية:** a language switch in the header and on the sign-in page. Arabic shows the whole interface right to left, with Arabic month names and a self-hosted Arabic font (the strict content security policy is unchanged).
- **Group members belong to a work group** (new `GroupMember` model, `/api/members/`, Configuration › Group members). Activity owners are picked from the task's own group; the API refuses an owner from another group and the check flags an owner moved to another group. Migrations 0006 to 0008 (register) and 0003 to 0004 (masterdata) convert the old list of names.
- **Activities page** (sheet 4): counts, activities finishing per month, workload by owner, a timeline grouped by task, and the activity register with filters. Activities can now be **edited** (here and on the task page), not only added and removed.
- **Clickable numbers:** counts on the Overview, Check, Activities, Master Plan and Configuration pages, and the bars and segments of charts, open the tasks or activities behind them. The summary API returns these lists (`drill`).
- **Master Plan:** planned progress by today, running tasks, progress rings, plan by work group, next finishes, active tasks per month and activities finishing per month; Gantt bars have full tooltips. Short entrance animations (bars grow, numbers count up), off when reduced motion is requested.
- **Check page:** readiness donut; every summary figure opens its tasks.
- **Backup:** format version 3 (with group members); version 2 backups (v1.5) are upgraded while restoring. A **restore point** of the current data is kept on the server before every restore; the last five can be downloaded or restored. The restore check shows the backup's figures next to the current ones. The Excel export adds the owner's work group, the activity check and a Group members sheet.
- Fix: lists of work groups, directions and members are sorted again (an aggregate query ignored the default order).

## 1.5.0 — 2026-11-15
- **Simplified Task Register v1.7.** The task form has the template's four steps and its columns only: task, direction, main workstream, sub-objective, owner role, partner groups 1 to 3 with their role, planned start and finish, readiness. Duration and activity counts are calculated.
- **Table A:** each partner row carries what we need, when, and their task number. **Table B:** an Enable or Support task records the group it helps, what it delivers, when, and their task number (one row per task). Both are saved with the task; the Links page lists them, with "agreed both sides" when the registers point to each other.
- Check rules and messages from the template (sheet 5), including link rows and activities; the Check page shows the template's summary counts, direction gaps, workstreams and sub-objectives.
- Master Plan: the schedule sits under the stats and opens in **full screen**; "waits for" comes from table A. Cost and milestones are gone.
- Removed: milestones, separate dependencies, and the task type, output type, target, guidelines, acceptance, oversight, responsible person, profile, capability, control, cost, effort, capacity and requirements fields, with their lists. Migrations 0002 to 0005 convert existing data (see README, Upgrading from 1.4).
- Backup format version 2; the Excel export follows the template's sheets.
- Fix: a team user's new task could not be marked Ready in the form (it still looked for the retired Group Lead role).

## 1.4.0 — 2026-11-14
- **Team visibility.** A `<CODE> Team` user sees only their own work group's register in full. Of other groups they see only the shared part: links on either side (dependencies, contributions, partnerships), and a short **shared view** of a linked task (identity, status, dates and the links with their group). Unlinked tasks of other groups are hidden. This is enforced by the API in `apps/register/visibility.py`.
- **Master Plan** is limited to Administrators, the TMO and the committee (Viewer): it is hidden from the menu, its route redirects, and the API answers 403 for teams.
- Teams add, edit and delete links only on their own tasks; links can point to another group's task, picked from a list of codes and titles (`/api/tasks/directory/`).
- The Links page shows both directions for the selected group (`?involves=`).
- Summaries, directions and task counts are limited to the team's own groups.
- A task that is not available to the user shows a clear message, without retrying.

## 1.3.1 — 2026-11-14
- Fix: Docker Compose now passes the database settings as separate variables (`DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`) instead of building a URL. Passwords with special characters (`@ : / # % ?`) previously broke the connection.
- New `wait_for_db` startup step: waits for PostgreSQL and, on `password authentication failed`, explains the cause (the database volume keeps its first password) and the fix.
- Azure: the same separate variables (`DB_SSLMODE=require`); `DATABASE_URL` still works.

## 1.3.0 — 2026-11-14
- **Backup & restore** (Administrators only): download a full backup (JSON, with a checksum), download an Excel copy (one sheet per table), and restore from a backup after a check and a typed confirmation. Downloads and restores are audited.
- Command-line `export_data` / `import_data` for scheduled backups (files or standard input/output).
- Adding a task is refused with 403 for users without a team role, before their data is checked.
- Azure guide: nightly backup job.

## 1.2.0
- One role per work group: **`<CODE> Team`** (for example ICT Team, HR Team), created, renamed and removed with the work group. A user may hold several. Replaces Group Lead and Group Editor (migrated automatically).

## 1.1.0
- Azure VM deployment with Azure Database for PostgreSQL (`docker-compose.azure.yml`, Caddy HTTPS).
- Group Editor merged into Group Lead.

## 1.0.0
- First release: registers per work group, links and dependencies, automatic check, Master Plan, configuration, roles, Docker and CI.
