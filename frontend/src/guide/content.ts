/**
 * The user guide (/guide): sections with a table of contents, role shortcuts, search and questions.
 */

export interface Block {
  h?: string;
  p?: string;
  list?: string[];
  steps?: string[];
  tip?: string;
}
export interface Section {
  id: string;
  icon: 'start' | 'roles' | 'flow' | 'focal' | 'leader' | 'tmo' | 'pages' | 'bell' | 'faq';
  title: string;
  summary: string;
  blocks: Block[];
}
export interface Faq {
  q: string;
  a: string;
}
export interface Guide {
  title: string;
  lead: string;
  back: string;
  print: string;
  search: string;
  contents: string;
  iam: string;
  roles: { label: string; to: string }[];
  flowTitle: string;
  flow: { name: string; who: string }[];
  flowBack: string;
  faqTitle: string;
  noMatch: string;
  updated: string;
  sections: Section[];
  faq: Faq[];
}

const en: Guide = {
  title: 'User guide',
  lead: 'How to use the TMO Task Register: one shared register for every work group, from each group’s tasks to the consolidated Master Plan.',
  back: 'Back to the application',
  print: 'Print or save as PDF',
  search: 'Search the guide',
  contents: 'Contents',
  iam: 'I am a…',
  roles: [
    { label: 'Focal Point', to: 'focal' },
    { label: 'Team Leader', to: 'leader' },
    { label: 'TMO Officer', to: 'tmo' },
    { label: 'Viewer or member', to: 'pages' },
  ],
  flowTitle: 'The way of a task',
  flow: [
    { name: 'Draft / Needs completion', who: 'Focal Point prepares' },
    { name: 'Ready to include', who: 'Focal Point submits' },
    { name: 'Leader Approved', who: 'Leader approves' },
    { name: 'In Master Plan', who: 'TMO includes' },
  ],
  flowBack: 'Rejected by the leader or sent back by the TMO: back to the Focal Point as Needs completion, with the reason.',
  faqTitle: 'Questions',
  noMatch: 'Nothing in the guide matches your search.',
  updated: 'Guide for version 1.25',
  sections: [
    {
      id: 'start',
      icon: 'start',
      title: 'Getting started',
      summary: 'Sign in and find your way around.',
      blocks: [
        {
          h: 'Sign in',
          steps: [
            'Open the application and enter your user name and password.',
            'The first time, use the initial password your administrator gives you: the application then asks you to choose your own strong password (at least 12 characters with upper- and lower-case letters, a number and a special character) before anything else.',
            'If the email code is switched on, check your email: enter the 6-digit sign-in code you receive. It is valid for a few minutes and works once. No email? Wait 30 seconds and choose “Send a new code”.',
            'If the authenticator app is switched on: the first time, install Microsoft Authenticator or Google Authenticator on your phone, scan the QR code shown after your password, and enter the code the app shows. After that, enter the app’s current code at each sign-in (it changes every 30 seconds). New phone? Use “Authenticator app” in your account menu, or ask an administrator to reset it.',
            'Once you have set up an authenticator app (from your account menu or, for an administrator, System settings), every sign-in to your account asks for its code after the password, even when the authenticator app at sign-in is switched off for everyone.',
            'You land on the Overview. The menu on the side shows only the pages your role uses.',
          ],
          tip: 'After 5 wrong passwords or codes the account is locked for 24 hours (the administrators set the number and the time); an administrator can unlock it at once. You are signed out automatically after a time without activity, and your password may have to be changed every few months.',
        },
        {
          h: 'Language and look',
          list: [
            'Your name at the top right opens your account menu: choose a theme (Light, Dark, Desert gold, Aurora night), change your password, set up your authenticator app or sign out.',
            'A new password needs at least 12 characters, with upper- and lower-case letters, a number and a special character (such as ! # % @). The form says what is missing.',
            'The amber “Under development” mark beside the page title reminds everyone that the application is still being built: features may change, and the data may be sample data.',
            'Pages work on a phone and a tablet as well as on a computer.',
          ],
        },
        {
          h: 'Your work group',
          p: 'Each person belongs to one or more work groups. The selector at the top of the menu shows the group you are looking at: a team chooses only among the groups assigned to it; the TMO, administrators and viewers choose any group, or All work groups (except on Links with other groups, which always looks at one group). You see your own group’s register in full, and of other groups only what is linked to yours.',
        },
      ],
    },
    {
      id: 'roles',
      icon: 'roles',
      title: 'Who does what',
      summary: 'The roles in each work group and across the programme.',
      blocks: [
        {
          h: 'In each work group',
          list: [
            'Focal Point: adds the group’s tasks and their activities, keeps them complete, and submits them to the leader. Edits and deletes a task only while it is Draft or Needs completion.',
            'Team Leader: approves or rejects the tasks the Focal Point submits, and the links other groups record with the group. Has full control of the group’s register and can name a delegate while away.',
            'Team Member: reads the group’s register; changes nothing.',
            'Delegate: someone the leader named for a period. Approves or rejects in the leader’s place, and does not edit.',
          ],
        },
        {
          h: 'Across the programme',
          list: [
            'TMO Officer: reads every register, includes approved tasks in the Master Plan or sends them back, and maintains the lists in Reference data.',
            'Global Viewer (for example the committee): reads every register and the Master Plan.',
            'Administrator: everything, including users, sign-in settings, backups and system issues.',
          ],
        },
      ],
    },
    {
      id: 'flow',
      icon: 'flow',
      title: 'How a task reaches the Master Plan',
      summary: 'Five statuses, three people, and a reason whenever work is returned.',
      blocks: [
        {
          steps: [
            'Draft: the Focal Point creates the task and fills it in.',
            'Needs completion: something is missing or the task was returned. The Focal Point completes it.',
            'Ready to include: the Focal Point submitted it. It waits for the leader; the Focal Point may still withdraw it to Draft.',
            'Leader Approved: the leader approved it. It waits for the TMO.',
            'In Master Plan: the TMO included it in the consolidated plan.',
          ],
        },
        {
          p: 'When the leader rejects a task, or the TMO sends it back, it returns to the Focal Point as Needs completion with the reason. Every task page shows this way as a status workflow: each step, who took it and when.',
        },
      ],
    },
    {
      id: 'focal',
      icon: 'focal',
      title: 'For Focal Points',
      summary: 'Create tasks, keep them complete, and submit them to the leader.',
      blocks: [
        {
          h: 'Add a task',
          steps: [
            'Choose “+ New task” at the top of the page.',
            'Describe the task: title, priority (Critical, High, Medium or Low; Medium until you choose), direction, main workstream and sub-objective, and its type (Direct, Enable or Support).',
            'Who it involves: the owner role, and up to 20 partner groups with what you need from each and when. Their task (search the other group’s tasks by number or name and pick one; anything not in the list is cleared) is optional: leave it empty and, when that group’s leader approves the link, a Draft task is created in their register, linked both ways, so the link is agreed at once. Either way, picked or empty, each partner group’s leader gets one link request (Governance desk), and every one of them approves before the TMO can include the task in the Master Plan.',
            'The leader of each partner group is asked once to approve the link, when you add it; saving the task again does not ask again. If the leader rejects it, their task is unlinked from yours by itself while your task is Draft or Needs completion, and the partner row shows the reason. Then choose another task, change what you need, or remove the partner.',
            'Plan: planned start and finish. A big task gets its activities, with dates, predecessors and an owner if you like: no owner yet, one person, several people, or the whole work group. An activity always shows the task it belongs to (its ID and name, with a link to the task).',
            'Readiness: a new task starts as Draft. Go through the steps with Next; “Add to register” is on the last step. The automatic check runs at once: on a Draft it lists what is still to complete (amber), never “not OK”.',
          ],
        },
        {
          h: 'Submit to the leader',
          list: [
            'Open the task and fix everything the check marks as not OK (the Task Register’s “Check: not OK” filter lists them for the whole group). Every partner needs its task number before submitting.',
            'Choose “Submit to the leader”. The task becomes Ready to include and the leader is notified by the bell.',
            'Changed your mind before the leader decides? Choose “Withdraw to draft”.',
          ],
        },
        {
          h: 'When work comes back',
          p: 'A task rejected by the leader or sent back by the TMO appears under “Sent back to you” in the bell, with the reason. Open it, choose Edit, make the change and submit it again. A task in the Master Plan stays locked until the TMO sends it back; once its work has started only an administrator can change it. A link the other group’s leader rejected is fixed the same way, under Edit › Who it involves.',
        },
        {
          h: 'Update the progress of a task in the plan',
          list: [
            'Once the TMO includes a task in the Master Plan it appears on the Execution tracker page as Not started, and so does each of its activities.',
            'The task itself is locked, but its activities stay open for progress. Choose “Update progress” on the Execution tracker (or open the task): its first tab, Activities progress, lists every activity. For each one pick a status, move the % done slider (or type the number), and give the actual start (and the actual finish once finished). Add a note and choose “Send to the TMO”.',
            'The statuses come from Reference data › Activity / Task statuses: Not started; under way: In progress, At risk, Delayed, On hold, Blocked; finished: Completed. Administrators and the TMO can rename them or add new ones. A status that asks for a reason (At risk, Delayed, On hold, Blocked) needs a note for the TMO. The dates are checked: the start is given once work starts, nothing in the future, the finish not before the start, and a start more than a year before the planned start is refused.',
            'The task’s progress follows its activities and cannot be typed in: its % is weighted by each activity’s duration (its planned working days), not by the number of activities, so a 40-day activity counts twenty times more than a 2-day one; the tab shows each activity’s weight; it is finished when all its activities are, not started while none has started, otherwise it takes the most serious status of its activities under way (the one lowest in the Reference data list). The tab shows it as you type. A task without activities is updated as a whole.',
            'The plan keeps showing the last approved values until the TMO approves your change. A rejected change shows the TMO’s reason; a new change replaces one still waiting, and “Withdraw” takes it back.',
          ],
        },
        {
          h: 'Delete a task',
          p: 'Only while it is Draft or Needs completion. Its activities are deleted with it, and you can give a reason; the audit trail keeps a record.',
        },
      ],
    },
    {
      id: 'leader',
      icon: 'leader',
      title: 'For Team Leaders',
      summary: 'Decide on your group’s tasks and on the links with other groups.',
      blocks: [
        {
          h: 'The Leader approvals page',
          list: [
            '“Our tasks to approve”: your group’s tasks that are Ready to include. Open a task to read it and its check, then Approve or Reject.',
            '“Other groups’ tasks with us”: what other groups need from your group, or deliver to it. Approve, or Reject with a reason.',
            '“What our tasks depend on”: the links your group’s tasks recorded with other groups, with each group’s answer (approved, pending or rejected), their task and where it stands, and how long a pending one has waited.',
            'Approve goes straight through. Reject asks for a reason (optional but helpful) and a confirmation. Once decided, the item shows ✓ Approved or ✕ Rejected instead of the buttons. The decision is final: it cannot be changed or cancelled, so check before you click. You are asked once for each link: when the other group saves its task again, or rewords what it needs, a link you approved stays approved. Naming another task of yours is a new request. After a rejection your task is taken off the link; the group can ask again only with a changed request.',
            'After every action (a save, a submission, an approval, a rejection, a deletion, a download, a setting) a message at the top right says what was done and what happens next (green), or what was not done and why (red). It names the task or link concerned, and stays while the pointer is on it. It shows for 3 seconds (an administrator can change this on System settings, Messages); click ✕ to close it sooner.',
            'Approving a link that names no task of your group creates one: a Draft task in your register with the requesting task’s title and priority, the owner role Enable or Support (as the link), a description of what is needed and when, and planned dates from “When needed” (Before start: to finish the day before the requesting task starts; During execution: its planned dates). Both tasks then point at each other, so the link is agreed. Your Focal Point completes the Draft and submits it as usual; it shows “Created when … approved the link from …”.',
            'Each waiting decision shows how many working days it has waited. Past the TMO escalation days (5 unless the administrator changes it) it turns red and the TMO sees it in the escalation zone.',
          ],
          tip: 'The bell shows the same items: one click opens the task with the decision buttons highlighted.',
        },
        {
          h: 'Work Map: see what runs at the same time, then decide',
          steps: [
            'Open Work Map. “To decide” lists what waits for you, the most important first: your group’s submitted tasks and the requests of other groups.',
            'Choose a task. “Runs at the same time” shows your other work in the same dates, each with its priority and its place in time. Blue is your group’s work, gold is work for another group.',
            'Approve or Reject at the top right. The next task to decide opens by itself. When you reject a request, you can give the date from which your group can do it.',
            '“All work” shows every open task of the group in the same way. For a request, “Change” next to the dates sets when your group would do it.',
          ],
        },
        {
          h: 'Going on leave: name a delegate',
          steps: [
            'On the Leader approvals page choose “Name a delegate”.',
            'Pick a person of your group, the first and last day (at most 90 days) and, if you like, a note.',
            'Save. The delegate is told by email and, from the first day, sees your group’s approvals in their bell and on the Leader approvals page.',
            'Back early? Choose Cancel next to the delegation: it ends at once.',
          ],
          tip: 'You keep your own rights during the delegation. Prefer someone who did not prepare the tasks.',
        },
      ],
    },
    {
      id: 'tmo',
      icon: 'tmo',
      title: 'For the TMO',
      summary: 'Build the Master Plan and keep the programme’s data in order.',
      blocks: [
        {
          h: 'TMO review',
          list: [
            'Your own page in the menu, with a count beside it: every task its work group leader approved, the longest waiting first. Each shows its plan dates, direction, partners, activities, who approved it and how many days it has waited.',
            'Filter by Ready to include, To fix first or Waiting 7+ days, or search. Include a task, send it back with a reason, or tick several tasks whose check is OK and include them at once. A task whose partner links are not all approved by the partner groups’ leaders shows “Link approval pending” with those groups, and cannot be included until they approve.',
            'Below, the decisions of the last 30 days: what was included, what was sent back and why.',
          ],
        },
        {
          h: 'TMO Escalation',
          list: [
            'Open to every work group: a Focal Point or a leader sees the decisions of their groups that wait too long (escalated to the TMO) and their Master Plan tasks that are late (not started after the planned start, not finished after the planned finish, or with late activities), with “Update progress”. The menu badge counts both, and the action centre (the bell) lists late tasks first.',
            'Every leader decision still to come, in one place: tasks set to Ready to include, waiting for their own group’s leader (Direct, Enable or Support), and links waiting for the other group’s leader. Each shows the leader it waits for and the working days waited.',
            'The escalation zone lists what has waited longer than the TMO escalation days (System settings), the longest first, so you can chase those leaders. The menu shows how many are escalated.',
            'Filters at the top apply to the whole page (figures, escalation zone, charts and tables): a search (task ID or name, what is needed, their task, group or leader), the deciding group, the task’s group, priority, on time or escalated, and a minimum number of working days waited. They stay in the page address, so a filtered view can be shared; “Clear filters” shows everything again.',
            'A chart of what waits for each deciding group (on time and escalated), and below, every waiting decision, page by page.',
            'Export to Excel: each table (the escalation zone, leader decisions, link reviews) has its own Excel button, and “Export everything to Excel” puts them all in one workbook, ready to send to a leader you are chasing. With filters set, the exports hold only what the filters show, and the workbook lists the filters used.',
          ],
        },
        {
          h: 'Additional fields',
          list: [
            'Every task has an “Additional fields” tab that only the TMO officer role and administrators see (private to them): your own fields, like tags, each a name and a text (for example Contract reference, Board item, Budget line).',
            'The fields show as coloured tags (name, then its text). “+ Add field” or “Edit fields” turns them into coloured name chips with their text beside them: type the name (names already used on other tasks are suggested, so the same field keeps the same name and the same colour on every task) and its text, then Save fields. Up to 10 per task; each name once per task.',
            'They can be changed whatever the task’s status, even when it is locked in the Master Plan, and every change is kept in the audit trail. Others do not see the tab or the fields.',
            'Search on them: the Master Plan and the Execution tracker have an “Additional fields” box in their filters (yours only). Type words found in a field name or its text (“board 2027”), or “name: text” to look in one field only (“contract: PO-44”; “contract:” alone finds every task that has such a field). The matching fields show as small tags under each task; the box works with the other filters, in both views of each page, and on the Master Plan it is kept in the page address.',
          ],
        },
        {
          h: 'Execution tracker',
          list: [
            'Every task in the Master Plan with its progress: Not started (the start), In progress or Completed, the % done, and the planned and actual dates. Tasks past their planned start or finish are marked late. A task’s progress comes from its activities.',
            'The Focal Points update the progress of the activities; each change (every activity it touches, before → after, and the task’s resulting progress) waits for you under “Changes waiting for the TMO” (the menu shows how many). Approve it and it shows in the plan; reject it with a reason and the plan keeps what it showed.',
            'History on each task lists every change asked for, who asked, and your decision.',
            'Planned against actual (both views): from the planned dates the tracker works out how much of each task should be done by today (the share of its planned working days already past, weighted by the duration of its activities) and compares it with the actual % done. Green “On track”: at or ahead of the plan, or up to 5 points behind, and every finished task. Amber “Slightly behind”: 5 to 15 points behind. Red “Behind plan”: more than 15 points behind. The Standard view shows a “Planned vs actual” column (the two bars and the gap), a filter on the three colours and the figures “Actual vs planned” and “On track · watch · behind”; the plan and group averages are weighted by task duration.',
            'Two views of the tasks: Standard (the table) and Visual, a time line of every task by work group or by status: the light bar is the planned period, the filled part the % done coloured green, amber or red by planned against actual, the dark tick the % planned by today (the label reads actual % / planned %), the thin line the actual start and the blue rule today; a dot marks a change waiting for you. Click a status chip or a colour chip (Behind plan, Slightly behind, On track) to show only it, fold a group, hover a bar for the details, click it to open the task. “Full screen” shows either view over the whole window (Esc to leave).',
          ],
        },
        {
          h: 'The Master Plan',
          list: [
            'The Master Plan page lists the Leader Approved tasks waiting for you and the tasks already in the plan, as a schedule or a Gantt timeline.',
            'Filter both views by direction, workstream, work group, lifecycle stage and priority. The lifecycle is “In Master Plan” unless you choose another stage or “All stages”; “Clear filters” shows the whole plan again. The filters are kept in the page address, so a filtered plan can be shared.',
            'Include a task, or send it back to the group with a reason (required).',
            'Add to Master Plan (top right of the Master Plan page): add a task straight into the plan, without the leader’s review. Pick the work group and fill in the task as usual (its partners too); the form has an extra step, Additional fields, before Readiness, to tag the task straight away (optional, up to 10). It is saved as In Master Plan once its check is OK. It shows “Added by the TMO”. Its group updates its progress like any task in the plan (each change waits for your approval), and you can keep editing it (and its activities) until its work starts.',
            'A task in the Master Plan is locked: its group and its leader can no longer change it. Only the TMO can unlock it and send it back to the group (“Unlock and send back to the group”, with a reason).',
            'Once the work on a task has started (In progress or Completed on Execution tracker), the task is locked for everyone but the administrators: it can no longer be edited or sent back. Its progress is still updated on Execution tracker.',
          ],
        },
        {
          h: 'Following the programme',
          list: [
            'Overview: readiness of every register, data quality, coverage of directions and what is coming up.',
            'Task Register with “Check: not OK”: every task the automatic check finds a problem in.',
            'Execution tracker: how far each Master Plan task is, with the changes waiting for your approval.',
            'Links with other groups: who needs what from whom, and what is agreed.',
            'Reference data: work groups and their leaders, directions, group members and every list.',
          ],
        },
      ],
    },
    {
      id: 'pages',
      icon: 'pages',
      title: 'The pages at a glance',
      summary: 'What each page in the menu is for.',
      blocks: [
        {
          list: [
            'Overview: where the registers stand today, with charts you can click for the rows behind them, including tasks by work group, by workstream and by priority.',
            'Task Register: every task, as a list with filters (including priority) and search, or as a Gantt timeline (also full screen).',
            'Task activities: the detailed plans of big tasks, with a timeline and the workload by owner.',
            'TMO Escalation: every leader decision still waiting and the escalated ones, and the Master Plan tasks late against their plan (everyone; a work group sees its own).',
            'Workload by owner: how the activities are spread over the people who own them. An activity owned by several people counts for each of them (marked shared); a whole-group activity has a row of its own, or counts for every member if you choose. Filter by person, work group, role in the group, ownership, activity state, task priority, lifecycle stage and dates; see activities per owner, the monthly load (who is busy when) and the people without activities. Open a person to see their activities, or download the table as CSV. The filters are kept in the page address.',
            'Work Map: choose a task and see what runs at the same time, with priorities, to approve or reject it; see “For Team Leaders”.',
            'Execution tracker: how far each task in the Master Plan is (its status, % done, actual dates), from the progress of its activities; the Focal Point updates the activities and the TMO approves each change.',
            'Links with other groups: a diagram of the groups around yours, and the tables of partner rows: what we need from other groups (they enable or support our tasks), and what other groups need from us.',
            'Leader approvals: the leader’s desk (leaders, delegates, the TMO and administrators).',
            'TMO review: the Leader Approved tasks waiting for the TMO, to include or send back (the TMO and administrators).',
            'Master Plan: the consolidated plan (the TMO, administrators and viewers).',
            'Audit trail: every change and decision, who, when, from where, with the values before and after.',
            'Reference data: work groups, directions, group members and the dropdown lists (the TMO and administrators).',
            'User access: accounts, their email and roles; reset a password or unlock an account (administrators). "Require new passwords…" makes everyone, or the accounts in the filtered list, choose a new password at their next sign-in (people signed in now are asked at their next action); it can be cancelled for those who have not changed yet.',
            'Usage & adoption (administrators): who is signed in now, each account\'s last sign-in and last activity, the adoption rate (end users who have signed in at least once; administrators are not counted), the people active in the last 7 and 30 days, adoption by work group and by role, and daily active people. Filter the people (signed in now, never signed in, not active for 30 days) and download the list as CSV.',
            'Project stage (System settings): Under development, Under testing, UAT, Go live or Hypercare. Everyone sees it beside the page titles.',
            'System settings, in sections you open and close: project stage, the authenticator app at sign-in, password expiry, length and complexity, the lock after failed sign-ins, automatic sign-out, the TMO escalation days, the Django admin site, sample data and task data; each with its own switch (administrators). Outgoing email is set on the server (EMAIL_HOST and the other email settings).',
            'Lock after failed sign-ins: how many failures lock (5 by default), for how long (24 hours by default, or until an administrator unlocks it), and whether the whole account or only the address the failures came from is locked. Locked accounts are listed on User access (filter Locked); open one, then Password and sign-in, then Unlock.',
            'To turn on the authenticator app at sign-in (free, no messages): you first set up your own app (scan the QR code, enter its code); then everyone else sets theirs up at their next sign-in. A lost phone: User access › Password and sign-in › Reset app (on the server: python manage.py signin_code status --reset-app USER). Switched off, only the people who set up an app themselves are asked for its code.',
            'TMO escalation (System settings; administrators): after how many working days (Friday and Saturday off) a waiting leader decision is escalated to the TMO Escalation page. 5 by default.',
            'Django admin site (System settings; administrators): the technical administration site at /admin/. Off by default, so no extra sign-in page is open to the internet; switch it on only while you need it. The server can fix it on or off (DJANGO_ADMIN_ENABLED), and the switch then shows it as locked.',
            'Sample data (System settings; administrators): "Load sample data" adds the sample register (about 55 tasks of all work groups, with activities, links and decisions) to an empty register, for trials and training. "Remove sample data" deletes only the sample tasks; real tasks stay. A restore point is kept first. No user accounts are created or changed.',
            'Reset task data (System settings, at the end; administrators): starts the register afresh, for example for the official launch after a trial. Every task is deleted with its activities, partner rows and progress history; work groups, lists, members, users, settings and the audit trail stay. A restore point is kept first, and you type RESET TASKS and your password to confirm. Task numbers start again from 001.',
            'Backup & restore, System health: for administrators.',
            'API access (administrators): lets another system (Power BI, an ERP, a script) use the REST API. “+ New API client”: a name, the account it acts as (its rights; never an administrator), read only or read and write, how long it is valid (up to a year) and, if you like, the IP addresses allowed. The client ID and secret are shown once: copy them and send them safely to the system’s owner. The system asks POST /api/integrations/token/ for a one-hour access token and sends it as “Authorization: Bearer …”. Extend, New secret and Revoke act at once.',
            'Clear filters: every page with filters has the same “Clear filters” button at the end of the filter bar; it shows everything again.',
            'Wide tables: a shadow on the side means there are more columns to scroll to; when the last column holds actions (Approve, Reject, Update progress…) it stays pinned on the right so they are always in sight.',
          ],
        },
      ],
    },
    {
      id: 'bell',
      icon: 'bell',
      title: 'Notifications and the status workflow',
      summary: 'The bell tells you what waits for you; each task shows its history.',
      blocks: [
        {
          list: [
            'The bell at the top counts the things waiting for you, grouped as “Sent back to you”, “Waiting for your decision” and “To complete”. New items are marked New.',
            'Click an item: the task opens with a note on what to do, and the button to use is highlighted.',
            'Items leave the list by themselves once the work is done, by you or by someone else.',
            'On each task, the status workflow shows the four stages, who took each step and when, and the full history with every reason.',
          ],
        },
      ],
    },
  ],
  faq: [
    { q: 'I did not receive the sign-in code.', a: 'Check your junk folder, wait 30 seconds and choose “Send a new code”. Use the latest email: an earlier code no longer works. If your account has no email address, ask an administrator to add it.' },
    { q: 'Why can I not edit a task?', a: 'A task can be changed only while it is Draft or Needs completion, by its group’s Focal Point or leader. Once submitted, withdraw it to Draft first (before the leader decides).' },
    { q: 'Why does the leader not see my task?', a: 'The leader sees tasks that are Ready to include. Choose “Submit to the leader” on the task.' },
    { q: 'The leader is on leave and nothing moves.', a: 'The leader can name a delegate on the Leader approvals page; an administrator can do it for them.' },
    { q: 'Where do I see why a task came back?', a: 'In the bell, on the task’s page (at the top and in the status workflow), and in the audit trail.' },
    { q: 'Can I see other groups’ tasks?', a: 'Only those linked to your group, in a short form. The TMO, administrators and viewers see every register.' },
    { q: 'The application only shows a password form.', a: 'Your password expired, or an administrator set a temporary one. Enter the current (or temporary) password and choose a new one: the application opens again at once.' },
    { q: 'I forgot my password or my account is locked.', a: 'Ask an administrator: on the User access page they can unlock your account or give you a temporary password, which you then change.' },
  ],
};

export const GUIDE = en;
