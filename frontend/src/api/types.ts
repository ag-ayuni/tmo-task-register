export type Status = 'draft' | 'needs_completion' | 'ready' | 'leader_approved' | 'in_master_plan';
/** How much a task matters to the programme (1.38). */
export type Priority = 'critical' | 'high' | 'medium' | 'low';

export type OwnerMode = 'none' | 'person' | 'people' | 'group';

export type ListKey = 'workstream' | 'sub_objective' | 'owner_role' | 'partner_role' | 'needed' | 'progress_status';

/** A person of a work group; activity owners are members of the task's own group. */
export interface GroupMember {
  id: number;
  name: string;
  work_group: number;
  work_group_code: string;
  /** Optional contact details. */
  job_title?: string;
  email?: string;
  phone?: string;
  is_active: boolean;
  activity_count: number;
  /** Leader, Focal Point ('coordinator') or Member: sets the person's role for this group when they have an account. */
  member_type?: MemberType;
  member_type_label?: string;
  /** The sign-in account of this person (a user id), and its user name. */
  user?: number | null;
  username?: string;
}

export type MemberType = 'leader' | 'coordinator' | 'member';

/** What a team role allows in its group. */
export type GroupRole = 'leader' | 'coordinator' | 'member' | 'delegate';

export interface Paged<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Me {
  id: number;
  username: string;
  full_name: string;
  email: string;
  roles: string[];
  /** Work groups whose register the user maintains (from their "<CODE> Team" roles, and the groups they lead). */
  work_groups: { id: number; code: string; name: string; leader?: boolean }[];
  /** Every group the user belongs to (Leader, Focal Point or Member): they read these registers. */
  view_groups?: { id: number; code: string; name: string; role: GroupRole }[];
  /** Must the password be changed now (expired, or set by an administrator)? And the length rule (0: none). */
  /** The project stage shown beside the page titles (System settings). */
  app_stage?: import('../lib/stage').AppStage;
  /** 1.53: seconds a message after an action stays on screen (System settings). */
  message_seconds?: number;
  password?: { required: boolean; reason: 'reset' | 'expired' | ''; expires_in_days: number | null; min_length: number; complexity?: boolean };
  permissions: {
    manage_master_data: boolean;
    admin: boolean;
    tmo: boolean;
    create_tasks: boolean;
    /** Reads every register (Administrator, TMO, Viewer). Teams see their own register and the shared part only. */
    view_all: boolean;
    master_plan: boolean;
    /** The governance desk: work group leaders, the TMO, administrators and viewers. */
    governance: boolean;
    /** Decides for at least one work group: leads it, or stands in for its leader today (delegate). */
    leader: boolean;
    /** Leads a work group themselves, so may name a delegate. */
    lead_own?: boolean;
    /** The Audit trail page: Administrators, the TMO and the committee. */
    audit?: boolean;
    /** The System issues page: Administrators. */
    system?: boolean;
  };
  /** The first and last date the register accepts (YYYY-MM-DD). */
  date_range?: { min: string; max: string };
}

/** A work group leader's decision on a Direct task or on a link with another group. */
export type Decision = 'pending' | 'approved' | 'clarification' | 'timeline' | 'rejected';

/** The leader's review of a partner row (by the partner group's leader). */
export interface Review {
  review?: Decision;
  review_note?: string;
  review_date?: string | null;
  reviewed_by_name?: string;
  reviewed_at?: string | null;
  can_review?: boolean;
}

export interface GovernanceDirect {
  id: number;
  code: string;
  title: string;
  work_group_code: string;
  direction_code: string;
  /** Direct, Enable or Support: every task goes to the leader once Ready to include. */
  owner_role?: string;
  check_summary?: CheckSummary;
  status: Status;
  planned_start: string | null;
  planned_finish: string | null;
  approval: Decision;
  approval_note: string;
  approval_by_name: string;
  approval_at: string | null;
  can_decide: boolean;
  can_remove: boolean;
  waiting_since?: string | null;
  waiting_days?: number;
  escalated?: boolean;
}

export interface GovernanceLink {
  kind: 'partner';
  id: number;
  task: number;
  task_code: string;
  task_title: string;
  from_group: string;
  group: string;
  role: string;
  /** The other group's task type: Direct, Enable or Support. */
  owner_role?: string;
  what: string;
  needed_when: string;
  their_task_ref: string;
  /** The task taken off the link when the leader rejected it (1.58). */
  rejected_task_ref: string;
  planned_start: string | null;
  planned_finish: string | null;
  review: Decision;
  review_note: string;
  review_date: string | null;
  reviewed_by_name: string;
  reviewed_at: string | null;
  can_review: boolean;
  /** How long the review has waited (1.40), working days; escalated past the TMO escalation days. */
  waiting_since?: string | null;
  waiting_days?: number;
  escalated?: boolean;
}

/** A link of one of our tasks with another group, and its answer (1.40). */
export interface ApprovalLink {
  kind: 'partner';
  id: number;
  task: number;
  task_code: string;
  task_title: string;
  task_status: Status;
  priority: Priority;
  role?: string;
  from_group: string;
  from_group_id: number;
  group: string;
  group_id: number | null;
  group_leader: string;
  what: string;
  their_task_ref: string;
  their_task: number | null;
  their_task_status: Status | '';
  review: Decision;
  review_note: string;
  reviewed_by_name: string;
  reviewed_at: string | null;
  /** The task went to its leader: only then does a pending review wait. */
  submitted: boolean;
  waiting_since: string | null;
  waiting_days: number;
  escalated: boolean;
  can_review: boolean;
}

/** A task waiting for its own group's leader (1.40). */
export interface ApprovalTask {
  id: number;
  code: string;
  title: string;
  work_group: number;
  work_group_code: string;
  leader: string;
  owner_role: string;
  priority: Priority;
  status: Status;
  approval: Decision;
  check_summary: CheckSummary;
  planned_start: string | null;
  waiting_since: string | null;
  waiting_days: number;
  escalated: boolean;
  can_decide: boolean;
}

export interface Approvals {
  escalation_days: number;
  generated_at: string;
  leader: ApprovalTask[];
  links: ApprovalLink[];
  summary: { leader_pending: number; links_pending: number; escalated: number; escalated_leader: number; escalated_links: number; oldest_days: number; late?: number; mine_escalated?: number };
  /** 1.46: Master Plan tasks late to start or finish (or with late activities), for the groups the person sees. */
  late?: LateTask[];
}

export interface LateTask {
  id: number;
  code: string;
  title: string;
  work_group: number;
  work_group_code: string;
  leader: string;
  priority: Priority;
  planned_start: string | null;
  planned_finish: string | null;
  progress: ProgressState;
  status_label: string;
  progress_percent: number;
  late: 'start' | 'finish' | 'activities';
  days_late: number;
  late_activities: number;
  activities: number;
  can_update: boolean;
}

export interface Governance {
  groups: { id: number; code: string; name: string; leader: string }[];
  direct: GovernanceDirect[];
  links: GovernanceLink[];
  /** What the groups' own tasks depend on: their links with other groups, whatever the answer (1.40). */
  dependencies?: ApprovalLink[];
  escalation_days?: number;
  pending: { direct: number; links: number; dependencies?: number; escalated?: number };
}

export interface WorkGroup {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  task_count: number | null;
  /** The work group leader (a user id), and their name. */
  leader?: number | null;
  leader_name?: string;
  /** The group's mission and its weight in the programme (per cent). */
  mission?: string;
  weight?: number;
}

export interface Direction {
  id: number;
  code: string;
  work_group: number;
  work_group_code: string;
  title: string;
  meaning: string;
  task_count: number | null;
}

export interface Lookup {
  id: number;
  list_key: ListKey;
  value: string;
  definition: string;
  sort_order: number;
  semantic: string;
  is_core: boolean;
  usage: number;
  /** Sub-objectives belong to one work group. */
  work_group?: number | null;
  work_group_code?: string;
  /** Activity / Task statuses (1.44): the phase the status belongs to, and whether it needs a reason. */
  phase?: '' | 'not_started' | 'in_progress' | 'completed';
  needs_reason?: boolean;
}

export interface CheckIssue {
  field: string;
  label: string;
  message: string;
  level: 'error' | 'warning';
  /** On a Draft task every point is "to complete", never a problem (1.40). */
  draft?: boolean;
}

export interface CheckSummary {
  errors: number;
  warnings: number;
  /** Points to complete on a Draft task. */
  todo?: number;
  ok: boolean;
}

type Id = number | null;

export interface TaskRef {
  id: number;
  code: string;
  title: string;
  status: Status;
  work_group_code: string;
}

/** A partner row: a partner group, its role, and what we need from it, when, and their task number. */
export interface PartnerRow extends Review {
  id?: number;
  slot?: number;
  work_group: number;
  work_group_code?: string;
  role: Id;
  need: string;
  needed_when: Id;
  their_task_ref: string;
  their_task_info?: TaskRef | null;
  /** The task taken off the link when the leader rejected it (1.58). */
  rejected_task_ref?: string;
  agreed?: boolean;
  issues?: string[];
}

/** Partner row as listed on the Links page. */
export interface PartnerLink extends Required<Omit<PartnerRow, 'their_task_info'>> {
  task: number;
  task_ref: TaskRef;
  their_task_info: TaskRef | null;
}

export interface TaskListItem {
  id: number;
  code: string;
  title: string;
  priority?: Priority;
  description?: string;
  work_group: number;
  work_group_code: string;
  status: Status;
  direction: Id;
  workstream: Id;
  sub_objective: Id;
  owner_role: Id;
  planned_start: string | null;
  planned_finish: string | null;
  duration_days: number | null;
  partner_codes: string[];
  activity_count: number;
  check_summary: CheckSummary;
  /** Direct tasks: the leader's approval; null for Enable and Support tasks. */
  approval?: Decision | null;
}

/** The columns of sheet 2 (Task Register) that a group fills in. */
export interface TaskFields {
  work_group: number;
  title: string;
  /** Optional: scope and expected result, in a few sentences. */
  description: string;
  priority: Priority;
  direction: Id;
  workstream: Id;
  sub_objective: Id;
  owner_role: Id;
  planned_start: string | null;
  planned_finish: string | null;
  status: Status;
  partners: PartnerRow[];
  /** 1.50.3: written only, by the TMO, with a new task ("Add to Master Plan"). */
  extra_fields?: ExtraField[];
}

export interface Task extends TaskFields {
  id: number;
  progress?: ProgressState;
  progress_status?: number | null;
  status_label?: string;
  progress_percent?: number;
  actual_start?: string | null;
  actual_finish?: string | null;
  code: string;
  work_group_code: string;
  duration_days: number | null;
  activity_count: number;
  checks: CheckIssue[];
  check_summary: CheckSummary;
  access: { can_edit: boolean; can_delete: boolean; transitions: Status[]; can_approve?: boolean; locked?: '' | 'in_master_plan' | 'started'; can_progress?: boolean; can_decide_progress?: boolean; can_extra_fields?: boolean };
  /** 1.50: added by the TMO straight into the Master Plan. */
  added_by_tmo?: boolean;
  /** 1.50: created when this group's leader approved a link from that task. */
  created_from_info?: TaskRef | null;
  /** The work group leader's decision, made when the task is Ready to include. */
  approval: Decision;
  approval_note: string;
  approval_by_name: string;
  approval_at: string | null;
  approval_needed: boolean;
  /** The TMO's latest decision: its reason when it sent the task back to the group. */
  tmo_note: string;
  tmo_by_name: string;
  tmo_at: string | null;
  created_at: string;
  updated_at: string;
  updated_by_name: string;
}

export interface Activity {
  id: number;
  progress?: ProgressState;
  progress_status?: number | null;
  status_label?: string;
  progress_percent?: number;
  actual_start?: string | null;
  actual_finish?: string | null;
  task: number;
  code: string;
  order: number;
  name: string;
  owner: Id;
  /** Who owns it (1.40): nobody, one person, several people, or every member of the task's work group. */
  owner_mode?: OwnerMode;
  /** The named owners, the first being `owner` (one person or several people). */
  owner_ids?: number[];
  owner_names?: string[];
  /** "Name", "Name + 2 more", "All of ICT", or "". */
  owner_name: string;
  owner_group: string;
  task_code: string;
  task_title: string;
  task_status: Status;
  /** The task's priority, workstream and direction code, and the owner's place in the group (1.39). */
  task_priority?: Priority;
  task_workstream?: string;
  task_direction?: string;
  owner_type?: MemberType | '';
  owner_job_title?: string;
  work_group: number;
  work_group_code: string;
  start_date: string;
  finish_date: string;
  duration_days: number | null;
  predecessors: number[];
  issues: string[];
}

export interface Summary {
  total: number;
  by_status: Partial<Record<Status, number>>;
  with_sub_objective: number;
  ready_ok: number;
  ready_not_ok: number;
  needs_completion: number;
  readiness_not_set: number;
  not_ok: number;
  without_dates: number;
  by_owner_role: { id: number; value: string; count: number }[];
  shared_with_partners: number;
  partner_rows: number;
  partner_rows_not_complete: number;
  with_activities: number;
  activities: number;
  activities_not_ok: number;
  by_direction: { id: number; code: string; title: string; count: number }[];
  by_workstream: { id: number; value: string; definition: string; count: number }[];
  sub_objectives: { id: number; value: string; count: number }[];
  problems_by_field: { label: string; errors: number; warnings: number }[];
  coming_up: { task_id: number; code: string; title: string; status: Status; what: string; date: string }[];
  /** Per other work group: our partner rows naming it (what we need) and its partner rows naming us (what it needs from us). */
  links_by_group: { id: number; code: string; name: string; need: number; deliver: number }[];
  /** The tasks behind each count: "sets" maps a count (e.g. "not_ok", "direction:3") to task ids. */
  drill: { rows: SummaryTask[]; sets: Record<string, number[]> };
}

export interface SummaryTask {
  id: number;
  code: string;
  title: string;
  work_group_code: string;
  status: Status;
  owner_role: string;
  priority?: Priority;
  workstream_id?: number | null;
  workstream?: string;
  planned_start: string | null;
  planned_finish: string | null;
  duration_days: number | null;
  check_summary: CheckSummary;
  problem: string;
  partner_codes: string[];
  activity_count: number;
}

export interface MasterPlanRow {
  /** 1.50.2: the TMO's additional fields (only for the TMO and administrators). */
  extra_fields?: ExtraField[];
  id: number;
  code: string;
  title: string;
  priority: Priority;
  status: Status;
  work_group: number;
  work_group_code: string;
  direction: Id;
  direction_code: string | null;
  direction_title: string;
  workstream: Id;
  workstream_value: string;
  owner_role: string;
  partner_codes: string[];
  planned_start: string | null;
  planned_finish: string | null;
  duration_days: number | null;
  check_summary: CheckSummary;
  /** The leader's decision (Leader Approved tasks wait for the TMO). */
  approval?: Decision | null;
  approval_by_name?: string;
  approval_at?: string | null;
  /** The TMO may include it in the Master Plan, or send it back to the group (with a reason). */
  can_include: boolean;
  /** 1.51: partner groups whose leader has not approved the link yet. */
  links_waiting: string[];
  can_return?: boolean;
  can_release: boolean;
  activities: {
    id: number;
    code: string;
    name: string;
    owner: Id;
    owner_name: string;
    start_date: string;
    finish_date: string;
    duration_days: number | null;
    predecessors: string[];
  }[];
  waits_for: string[];
}

export interface AuditEntry {
  id: number;
  actor: string;
  actor_name?: string;
  action: string;
  action_label?: string;
  entity: string;
  entity_id: string;
  entity_label: string;
  work_group?: string;
  summary: string;
  /** {field: [before, after]} */
  changes?: Record<string, [string | null, string | null]>;
  ip?: string;
  user_agent?: string;
  method?: string;
  path?: string;
  created_at: string;
}

export interface AuditFacets {
  actors: string[];
  actions: { value: string; label: string }[];
  entities: string[];
  work_groups: string[];
}

export interface SystemEvent {
  id: number;
  level: 'error' | 'warning';
  level_label: string;
  source: 'server' | 'browser' | 'security';
  source_label: string;
  kind: string;
  message: string;
  detail: string;
  path: string;
  method: string;
  status_code: number | null;
  username: string;
  ip: string;
  user_agent: string;
  count: number;
  first_seen: string;
  last_seen: string;
  resolved: boolean;
  resolved_by_name: string;
  resolved_at: string | null;
  resolution_note: string;
}

export interface SystemSummary {
  open_errors: number;
  open_warnings: number;
  errors_24h: number;
  failed_signins_24h: number;
  browser_open: number;
  retention_days: number;
}

export interface BackupSummary {
  restored: boolean;
  app_version: string | null;
  schema_version: number | null;
  created_at: string | null;
  created_by: string | null;
  counts: Record<string, number>;
  current_counts: Record<string, number>;
  notes: string[];
  restore_point?: number;
}

/** A full backup kept automatically before every restore. */
export interface RestorePoint {
  id: number;
  created_at: string;
  created_by: string;
  reason: string;
  /** "daily": the nightly backup (the last seven kept); "manual": before a restore or reset (the last five). */
  kind?: 'manual' | 'daily';
  counts: Record<string, number>;
}

/** Code and title of a task, to pick "their task" when recording a link. */
export interface TaskDirectoryEntry {
  id: number;
  code: string;
  title: string;
  work_group: number;
  work_group_code: string;
}

/** Another work group's task as a team user sees it: identity, dates and the links with their own group. */
export interface SharedTask {
  id: number;
  code: string;
  title: string;
  description?: string;
  status: Status;
  work_group: number;
  work_group_code: string;
  planned_start: string | null;
  planned_finish: string | null;
  limited: true;
  shared: { partners: PartnerLink[] };
}

/** TMO review (1.27, named TMO Action Center until 1.28): Leader Approved tasks and the TMO's recent decisions. */
export interface TmoDesk {
  waiting: (MasterPlanRow & { waiting_days: number | null })[];
  decided: { id: number; code: string; title: string; work_group_code: string; outcome: 'included' | 'returned'; note: string; by: string; at: string; status: Status }[];
  decided_days: number;
}

/** The management report (1.27): one summary of the registers for the board. */

/** The management board's dependencies report (1.28): links between work groups and recent decisions. */

/** Progress of a task in the Master Plan (1.41): changes are asked for by the Focal Point, approved by the TMO. */
export type ProgressState = 'not_started' | 'in_progress' | 'completed';

export interface ProgressUpdate {
  id: number;
  task_code?: string;
  progress: ProgressState;
  progress_status?: number | null;
  status_label?: string;
  progress_percent: number;
  actual_start: string | null;
  actual_finish: string | null;
  note: string;
  requested_by: string;
  requested_at: string;
  decision: 'pending' | 'approved' | 'rejected' | 'withdrawn';
  decided_by: string;
  decided_at: string | null;
  decision_note: string;
  can_withdraw?: boolean;
  /** 1.43: the activities this change updates; `before` (while it waits) is what the plan shows now. */
  activities?: ProgressActivityRow[];
}

export interface ProgressValuesOf {
  progress: ProgressState;
  progress_status?: number | null;
  status_label?: string;
  progress_percent: number;
  actual_start: string | null;
  actual_finish: string | null;
}

export interface ProgressActivityRow extends ProgressValuesOf {
  activity: number;
  code: string;
  name: string;
  before?: ProgressValuesOf;
}

export interface ProgressRow {
  /** 1.50.2: the TMO's additional fields (only for the TMO and administrators). */
  extra_fields?: ExtraField[];
  id: number;
  code: string;
  title: string;
  work_group: number;
  work_group_code: string;
  priority: Priority;
  planned_start: string | null;
  planned_finish: string | null;
  progress: ProgressState;
  progress_status?: number | null;
  status_label?: string;
  progress_percent: number;
  actual_start: string | null;
  actual_finish: string | null;
  progress_note: string;
  progress_at: string | null;
  late_start: boolean;
  late_finish: boolean;
  /** 1.49: planned % by today, actual − planned (points), its colour, and the task's weight (planned working days). */
  planned_percent: number | null;
  variance: number | null;
  schedule: '' | 'green' | 'amber' | 'red';
  weight: number;
  duration_days: number | null;
  pending: ProgressUpdate | null;
  last_decision: ProgressUpdate | null;
  can_request: boolean;
}

export interface ProgressBoard {
  can_decide: boolean;
  tasks: ProgressRow[];
  summary: { total: number; not_started: number; in_progress: number; completed: number; average_percent: number; pending: number; late_start: number; late_finish: number;
    planned_percent: number; on_track: number; watch: number; behind: number; amber_gap: number; red_gap: number };
}

/** 1.50: the TMO's additional fields on a task (name and text pairs). */
export interface ExtraField { name: string; value: string }
export interface ExtraFields { fields: ExtraField[]; names: string[] }

/** Work Map (1.56): one piece of work of a group, its own task or another group's request. */
export interface WorkItem {
  key: string;
  kind: 'task' | 'partner';
  /** The task's id, or the link's. */
  id: number;
  /** The task it opens. */
  task: number;
  code: string;
  title: string;
  description: string;
  source: 'own' | 'request';
  from_group: string;
  asked_by: { link: number; task: number; code: string; title: string; group: string; review: Decision; can_review: boolean }[];
  /** The task of the group that already carries this request: it adds no work of its own. */
  covered_by: { id: number; code: string } | null;
  priority: Priority;
  owner_role: string;
  status: Status;
  stage: 'decide' | 'preparing' | 'committed' | 'declined';
  start: string | null;
  finish: string | null;
  /** The start is a guess (four weeks): the work is needed before the asking task starts. */
  dates_assumed: boolean;
  /** False: a request planned on the asking group's dates, not on ours. */
  own_dates: boolean;
  progress_percent: number;
  what: string;
  needed_when: string;
  note: string;
  proposed_date: string | null;
  decided_by: string;
  decided_at: string | null;
  can_decide: boolean;
}

export interface WorkMap {
  group: { id: number; code: string; name: string };
  can_plan: boolean;
  items: WorkItem[];
}
