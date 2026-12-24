import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api, qs } from './client';
import type {
  WorkMap,
  ExtraField,
  ExtraFields,
  Approvals,
  ProgressBoard,
  ProgressState,
  ProgressUpdate,
  Activity,
  TmoDesk,
  AuditEntry,
  AuditFacets,
  Decision,
  Direction,
  Governance,
  GroupMember,
  Lookup,
  MasterPlanRow,
  Paged,
  PartnerLink,
  RestorePoint,
  SharedTask,
  Status,
  Summary,
  SystemEvent,
  SystemSummary,
  Task,
  TaskDirectoryEntry,
  TaskFields,
  TaskListItem,
  WorkGroup,
} from './types';
import type { Message } from '../components/Toasts';
import { STATUS_LABEL } from '../lib/fields';
import { fmtDate } from '../lib/format';

type Params = Record<string, string | number | null | undefined>;

export const keys = {
  workGroups: ['work-groups'] as const,
  directions: ['directions'] as const,
  lookups: ['lookups'] as const,
  tasks: (p: Params) => ['tasks', p] as const,
  task: (id: number) => ['task', id] as const,
  summary: (wg: number | null) => ['summary', wg] as const,
  masterPlan: (wg: number | null, all = false) => ['master-plan', wg, all] as const,
};

export const useWorkGroups = () =>
  useQuery({ queryKey: keys.workGroups, queryFn: () => api<WorkGroup[]>('/api/work-groups/'), staleTime: 60_000 });
export const useDirections = () =>
  useQuery({ queryKey: keys.directions, queryFn: () => api<Direction[]>('/api/directions/'), staleTime: 60_000 });
export const useLookups = () =>
  useQuery({ queryKey: keys.lookups, queryFn: () => api<Lookup[]>('/api/lookups/'), staleTime: 60_000 });

/** Members of one work group (the people who can own its activities), or every member you may see. */
export const useMembers = (workGroup?: number | null) =>
  useQuery({
    queryKey: ['members', workGroup ?? null],
    queryFn: () => api<GroupMember[]>(`/api/members/${qs({ work_group: workGroup ?? null })}`),
    staleTime: 60_000,
  });

export const useTasks = (params: Params) =>
  useQuery({
    queryKey: keys.tasks(params),
    queryFn: () => api<Paged<TaskListItem>>(`/api/tasks/${qs(params)}`),
    placeholderData: (prev) => prev,
  });

/** A task in full, or (for a team user looking at another group's linked task) its shared part. */
export const useTask = (id: number | null) =>
  useQuery({ queryKey: keys.task(id ?? 0), queryFn: () => api<Task | SharedTask>(`/api/tasks/${id}/`), enabled: !!id });

export const isShared = (t: Task | SharedTask | undefined): t is SharedTask => !!t && 'limited' in t && t.limited === true;

/** Code and title of tasks (any group), to choose "their task" for a link. */
export const useTaskDirectory = (workGroup: number | null) =>
  useQuery({
    queryKey: ['task-directory', workGroup],
    queryFn: () => api<TaskDirectoryEntry[]>(`/api/tasks/directory/${qs({ work_group: workGroup })}`),
    enabled: !!workGroup,
  });

export const useSummary = (wg: number | null) =>
  useQuery({ queryKey: keys.summary(wg), queryFn: () => api<Summary>(`/api/tasks/summary/${qs({ work_group: wg })}`) });

/** The Master Plan rows (Ready and included tasks); `all` adds every other stage, for the Gantt timeline. */
export const useMasterPlan = (wg: number | null, all = false, enabled = true) =>
  useQuery({
    queryKey: keys.masterPlan(wg, all),
    queryFn: () => api<MasterPlanRow[]>(`/api/tasks/master-plan/${qs({ work_group: wg, all: all ? 1 : null })}`),
    enabled,
    placeholderData: (prev) => prev,
  });

export const usePaged = <T,>(resource: string, params: Params, enabled = true) =>
  useQuery({
    queryKey: [resource, params],
    queryFn: () => api<Paged<T>>(`/api/${resource}/${qs(params)}`),
    enabled,
    placeholderData: (prev) => prev,
  });

export const useActivities = (task: number, enabled = true) =>
  useQuery({ queryKey: ['activities', { task }], queryFn: () => api<Activity[]>(`/api/activities/?task=${task}`), enabled: enabled && task > 0 });
/** Every activity of the registers you can see (optionally one work group). */
export const useAllActivities = (wg: number | null) =>
  useQuery({
    queryKey: ['activities', { wg }],
    queryFn: () => api<Activity[]>(`/api/activities/${qs({ task__work_group: wg })}`),
  });
export const useRestorePoints = (enabled: boolean) =>
  useQuery({ queryKey: ['restore-points'], queryFn: () => api<RestorePoint[]>('/api/backup/restore-points/'), enabled });
/** Partner rows of other tasks that name this task as their partner's task. */
export const useNeededBy = (task: number) => usePaged<PartnerLink>('partners', { their_task: task, page_size: 50 });
export const useAudit = (params: Params) => usePaged<AuditEntry>('audit', params);

/** Refresh everything that a change to tasks or links can affect. */
function useInvalidateRegister() {
  const client = useQueryClient();
  return () =>
    Promise.all(
      ['tasks', 'task', 'summary', 'master-plan', 'activities', 'partners', 'audit', 'task-directory', 'members', 'governance', 'timeline', 'audit-trail', 'notifications', 'tmo-desk', 'board-summary', 'approvals', 'work-map'].map(
        (k) => client.invalidateQueries({ queryKey: [k] }),
      ),
    );
}

export function useSaveTask() {
  const invalidate = useInvalidateRegister();
  return useMutation({
    mutationFn: ({ id, data }: { id?: number; data: Partial<TaskFields> }) =>
      id ? api<Task>(`/api/tasks/${id}/`, { method: 'PATCH', body: data }) : api<Task>('/api/tasks/', { method: 'POST', body: data }),
    onSuccess: invalidate,
    meta: {
      toast: (d: unknown, v: unknown): Message => {
        const t = d as Task;
        if ((v as { id?: number }).id) return { title: `${t.code} saved`, text: `Your changes to “${t.title}” are saved.` };
        if (t.status === 'in_master_plan') return { title: `${t.code} added to the Master Plan`, text: `“${t.title}” is in the Master Plan now.` };
        const asked = (t.partners ?? []).length;
        return {
          title: `${t.code} created`,
          text: `“${t.title}” is saved as ${STATUS_LABEL[t.status]}.${asked ? ` ${asked === 1 ? 'The partner group’s leader is' : `The leaders of ${asked} partner groups are`} asked to approve the link.` : ''}`,
        };
      },
      errorTitle: (v: unknown) => ((v as { id?: number }).id ? 'Task not saved' : 'Task not created'),
    },
  });
}

/** The leader's desk: Direct tasks to approve and links other groups recorded with the group. */
export const useGovernance = (wg: number | null, enabled = true) =>
  useQuery({
    queryKey: ['governance', wg],
    queryFn: () => api<Governance>(`/api/tasks/governance/${qs({ work_group: wg })}`),
    enabled,
    placeholderData: (prev) => prev,
  });

/** Work Map (1.56): a group's own work and the requests of other groups. */
export const useWorkMap = (wg: number | null) =>
  useQuery({
    queryKey: ['work-map', wg],
    queryFn: () => api<WorkMap>(`/api/work-map/${qs({ work_group: wg })}`),
    enabled: wg !== null,
  });

export function useSaveRequestDates() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { id: number; start: string | null; finish: string | null }) =>
      api<{ code: string; start: string | null; finish: string | null }>('/api/work-map/dates/', { method: 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['work-map'] }),
    meta: {
      toast: (d: unknown): Message => {
        const { code, start, finish } = d as { code: string; start: string | null; finish: string | null };
        return { title: `Dates for ${code} saved`, text: start ? `On your map it runs from ${fmtDate(start)} to ${fmtDate(finish)}.` : 'It is back on the dates of the group that asks.' };
      },
      errorTitle: 'Dates not saved',
    },
  });
}

/** The register as a timeline (same filters as the table). */
export const useTimeline = (params: Params, enabled = true) =>
  useQuery({
    queryKey: ['timeline', params],
    queryFn: () => api<MasterPlanRow[]>(`/api/tasks/timeline/${qs(params)}`),
    enabled,
    placeholderData: (prev) => prev,
  });

export interface DecisionBody {
  decision: Exclude<Decision, 'pending'>;
  note?: string;
  proposed_date?: string | null;
}

/** What a leader's decision did, and what happens next (1.52; it names the task or the link since 1.54). */
function decisionText(kind: 'task' | 'partner', body: DecisionBody, data: unknown): Message {
  if (kind === 'task') {
    const t = data as Task;
    if (body.decision === 'approved') return { title: `${t.code} approved`, text: `“${t.title}” goes to the TMO now, to be included in the Master Plan.` };
    if (body.decision === 'rejected') return { title: `${t.code} rejected`, text: `“${t.title}” goes back to its Focal Point to complete${body.note ? ', with your reason' : ''}.` };
    return { title: `Decision on ${t.code} saved` };
  }
  const link = data as PartnerLink & { created_task?: { code: string; work_group_code: string }; unlinked_task?: string };
  const asker = link.task_ref;
  if (body.decision === 'approved') {
    return {
      title: `Link with ${asker.code} approved`,
      text: link.created_task
        ? `${link.created_task.code} was added to ${link.created_task.work_group_code}’s register as a Draft, linked to it.`
        : `${asker.work_group_code} sees that your group agreed.`,
    };
  }
  if (body.decision === 'rejected') {
    const off = link.unlinked_task ? `${link.unlinked_task} is taken off ${asker.code}. ` : '';
    return {
      title: `Link with ${asker.code} rejected`,
      text: off + (body.proposed_date
        ? `${asker.work_group_code} sees that you can do it from ${fmtDate(body.proposed_date)}. New dates come back to you as a new request.`
        : `${asker.work_group_code} sees the rejection${body.note ? ' and your reason' : ''}, and changes its task.`),
    };
  }
  return { title: `Decision on the link with ${asker.code} saved` };
}

/** A leader decides: on a task (kind "task") or on a partner row. */
export function useDecide() {
  const invalidate = useInvalidateRegister();
  return useMutation({
    mutationFn: ({ kind, id, body }: { kind: 'task' | 'partner'; id: number; body: DecisionBody }) =>
      api(kind === 'task' ? `/api/tasks/${id}/approval/` : `/api/partners/${id}/review/`, {
        method: 'POST',
        body,
      }),
    onSuccess: invalidate,
    // 1.50: approving a link with no task of the group creates it as a Draft in the group's register.
    meta: {
      toast: (data: unknown, v: unknown): Message => {
        const { kind, body } = v as { kind: 'task' | 'partner'; body: DecisionBody };
        return decisionText(kind, body, data);
      },
      errorTitle: (v: unknown) => {
        const { kind, body } = v as { kind: 'task' | 'partner'; body: DecisionBody };
        return `${kind === 'task' ? 'Task' : 'Link'} not ${body.decision === 'approved' ? 'approved' : body.decision === 'rejected' ? 'rejected' : 'decided'}`;
      },
    },
  });
}

/** 1.50.3: every additional field name used on any task (the TMO's new-task form). */
export const useExtraFieldNames = (enabled: boolean) =>
  useQuery({
    queryKey: ['extra-field-names'],
    queryFn: () => api<{ names: string[] }>('/api/tasks/extra-field-names/'),
    enabled,
    staleTime: 60_000,
  });

/** 1.50: the TMO's additional fields on a task. */
export const useExtraFields = (taskId: number, enabled: boolean) =>
  useQuery({
    queryKey: ['extra-fields', taskId],
    queryFn: () => api<ExtraFields>(`/api/tasks/${taskId}/extra-fields/`),
    enabled,
  });

export function useSaveExtraFields(taskId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fields: ExtraField[]) =>
      api<ExtraFields>(`/api/tasks/${taskId}/extra-fields/`, { method: 'PUT', body: { fields } }),
    onSuccess: (data) => {
      qc.setQueryData(['extra-fields', taskId], data);
      void qc.invalidateQueries({ queryKey: ['extra-field-names'] });
      void qc.invalidateQueries({ queryKey: ['audit'] });
    },
    meta: { toast: { title: 'Additional fields saved', text: 'Only the TMO and administrators see them.' }, errorTitle: 'Additional fields not saved' },
  });
}

/** A leader takes a link that names their group out of another group's task, with a reason. */
export const useLeaderCandidates = (enabled: boolean) =>
  useQuery({
    queryKey: ['leader-candidates'],
    queryFn: () => api<{ id: number; username: string; name: string; teams: string[] }[]>('/api/work-groups/leader-candidates/'),
    enabled,
    staleTime: 60_000,
  });

/** What each move of a task did, and what happens next (1.52; it names the task since 1.54). */
function transitionText(t: Task, status: Status): Message {
  switch (status) {
    case 'draft': return { title: `${t.code} is back in Draft`, text: 'You can edit it, and submit it again when it is ready.' };
    case 'ready': return { title: `${t.code} submitted`, text: 'It waits for your work group leader’s approval now.' };
    case 'needs_completion': return { title: `${t.code} sent back`, text: 'Its Focal Point sees your reason, completes it and submits it again.' };
    case 'leader_approved': return { title: `${t.code} approved`, text: 'It goes to the TMO now, to be included in the Master Plan.' };
    case 'in_master_plan': return { title: `${t.code} included in the Master Plan`, text: `“${t.title}” is in the plan and locked for its group.` };
    default: return { title: `${t.code} updated` };
  }
}
const TRANSITION_ERROR: Partial<Record<Status, string>> = {
  draft: 'Task not moved to Draft', ready: 'Task not submitted', needs_completion: 'Task not sent back',
  leader_approved: 'Task not approved', in_master_plan: 'Task not included in the Master Plan',
};

export function useTransition() {
  const invalidate = useInvalidateRegister();
  return useMutation({
    mutationFn: ({ id, status, note }: { id: number; status: Status; note?: string }) =>
      api<Task>(`/api/tasks/${id}/transition/`, { method: 'POST', body: { status, ...(note ? { note } : {}) } }),
    onSuccess: invalidate,
    meta: {
      toast: (d: unknown, v: unknown): Message => transitionText(d as Task, (v as { status: Status }).status),
      errorTitle: (v: unknown) => TRANSITION_ERROR[(v as { status: Status }).status] ?? 'Status not changed',
    },
  });
}

/** Create, update or delete any resource under /api/<resource>/. */
/** 1.52: the name of one item of each resource, for the confirmations ("Activity added."). */
const RESOURCE_NAME: Record<string, string> = {
  tasks: 'Task', activities: 'Activity', partners: 'Partner', directions: 'Direction', lookups: 'List value',
  members: 'Member', 'work-groups': 'Work group',
};

/** What a saved record is called in its message: "ICT-T031-A02 – Train the pilot teams". */
function recordName(d: unknown): string {
  const x = (d ?? {}) as Record<string, unknown>;
  const label = [x.name, x.title, x.value].find((v) => typeof v === 'string' && v) as string | undefined;
  return [typeof x.code === 'string' ? x.code : '', label ?? ''].filter(Boolean).join(' – ');
}

export function useResource(resource: string, extraInvalidate: string[] = []) {
  const name = RESOURCE_NAME[resource] ?? 'Item';
  const invalidateRegister = useInvalidateRegister();
  const client = useQueryClient();
  const done = async () => {
    await invalidateRegister();
    await Promise.all(extraInvalidate.map((k) => client.invalidateQueries({ queryKey: [k] })));
  };
  const create = useMutation({
    mutationFn: (body: unknown) => api(`/api/${resource}/`, { method: 'POST', body }),
    onSuccess: done,
    meta: { toast: (d: unknown): Message => ({ title: `${name} added`, text: recordName(d) }), errorTitle: `${name} not added` },
  });
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: unknown }) => api(`/api/${resource}/${id}/`, { method: 'PATCH', body }),
    onSuccess: done,
    meta: { toast: (d: unknown): Message => ({ title: `${name} saved`, text: recordName(d) }), errorTitle: `${name} not saved` },
  });
  const remove = useMutation({
    // The label only names the record in the message. A reason, when given, is kept in the audit trail (for example why a task was deleted).
    mutationFn: (id: number | { id: number; reason?: string; label?: string }) =>
      typeof id === 'number'
        ? api(`/api/${resource}/${id}/`, { method: 'DELETE' })
        : api(`/api/${resource}/${id.id}/`, { method: 'DELETE', body: id.reason ? { reason: id.reason } : undefined }),
    // A deleted task's own page closes first; refreshing at once would ask the server for the task just deleted.
    onSuccess: resource === 'tasks' ? () => { window.setTimeout(() => void done(), 300); } : done,
    meta: { toast: (_d: unknown, v: unknown): Message => ({ title: `${name} deleted`, text: typeof v === 'object' && v ? (v as { label?: string }).label : undefined }), errorTitle: `${name} not deleted` },
  });
  return { create, update, remove };
}

/** The audit trail with its filters, and the values the filters offer. */
export const useAuditTrail = (params: Params) =>
  useQuery({
    queryKey: ['audit-trail', params],
    queryFn: () => api<Paged<AuditEntry>>(`/api/audit/${qs(params)}`),
    placeholderData: (prev) => prev,
  });

export const useAuditFacets = (enabled = true) =>
  useQuery({ queryKey: ['audit-trail', 'facets'], queryFn: () => api<AuditFacets>('/api/audit/facets/'), enabled, staleTime: 60_000 });

/** Errors and warnings for administrators (System issues). */
export const useSystemEvents = (params: Params, enabled = true) =>
  useQuery({
    queryKey: ['system-events', params],
    queryFn: () => api<Paged<SystemEvent>>(`/api/system-events/${qs(params)}`),
    placeholderData: (prev) => prev,
    enabled,
  });

export const useSystemSummary = (enabled = true) =>
  useQuery({
    queryKey: ['system-events', 'summary'],
    queryFn: () => api<SystemSummary>('/api/system-events/summary/'),
    enabled,
    refetchInterval: enabled ? 60_000 : false,
  });

export function useSystemAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => api(`/api/system-events/${path}`, { method: 'POST', body: body ?? {} }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['system-events'] }),
    meta: {
      toast: (_d: unknown, v: unknown): Message => {
        const { path } = v as { path: string };
        if (path.startsWith('resolve-all')) return { title: 'Issues marked as resolved', text: 'They are kept under “Resolved”, where you can reopen them.' };
        return path.includes('reopen') ? { title: 'Issue reopened', text: 'It counts as open again.' } : { title: 'Issue marked as resolved', text: 'It is kept under “Resolved”, where you can reopen it.' };
      },
      errorTitle: 'Issue not updated',
    },
  });
}

/** One thing the signed-in person has to do now (GET /api/notifications/). */
export interface ActionItem {
  key: string;
  kind: 'late' | 'returned_tmo' | 'returned_leader' | 'link_rejected' | 'complete' | 'decide' | 'review_link' | 'include';
  role: 'Focal Point' | 'Leader' | 'TMO';
  task: { id: number; code: string; title: string; status: string; work_group_code: string };
  at: string | null;
  by: string;
  note: string;
  url: string;
  link: { kind: 'partner'; id: number; group_code: string } | null;
  new: boolean;
  /** 1.46: escalated to the TMO (a decision waiting too long) or late in the Master Plan. */
  escalated?: boolean;
  days_late?: number;
}

/** The action centre: refreshed every minute, when the window gets focus, and after every change. */
export const useNotifications = (enabled: boolean) =>
  useQuery({
    queryKey: ['notifications'],
    queryFn: () => api<{ count: number; new: number; seen_at: string | null; items: ActionItem[] }>('/api/notifications/'),
    enabled,
    refetchInterval: enabled ? 60_000 : false,
    refetchOnWindowFocus: true,
  });

export function useMarkNotificationsSeen() {
  return useMutation({ mutationFn: () => api<void>('/api/notifications/seen/', { method: 'POST' }), meta: { silent: true } });
}

/** The pending approvals page (1.40): every leader decision still waiting, and the escalated ones. */
export const useApprovals = (wg: number | null, enabled = true) =>
  useQuery({
    queryKey: ['approvals', wg],
    queryFn: () => api<Approvals>(`/api/tasks/approvals/${qs({ work_group: wg })}`),
    enabled,
    placeholderData: (prev) => prev,
  });

export const useTmoDesk = (wg: number | null, enabled = true) =>
  useQuery({
    queryKey: ['tmo-desk', wg],
    queryFn: () => api<TmoDesk>(`/api/tmo-desk/${qs({ work_group: wg })}`),
    enabled,
    placeholderData: (prev) => prev,
  });

// ---- Execution tracker (1.41) --------------------------------------------------------------------------
export const useProgress = (wg: number | null, enabled = true) =>
  useQuery({
    queryKey: ['progress', wg],
    queryFn: () => api<ProgressBoard>(`/api/progress/${qs({ work_group: wg })}`),
    enabled,
    placeholderData: (prev) => prev,
  });

export const useProgressHistory = (taskId: number | null) =>
  useQuery({
    queryKey: ['progress-history', taskId],
    queryFn: () => api<ProgressUpdate[]>(`/api/progress/${taskId}/history/`),
    enabled: !!taskId,
  });

export interface ProgressValues {
  status?: number;
  progress?: ProgressState;
  progress_percent: number;
  actual_start: string | null;
  actual_finish: string | null;
}
/** A task with activities sends `activities` (its own values are worked out from them); one without, its values. */
export type ProgressRequestBody = { note: string } & (Partial<ProgressValues> & { activities?: (ProgressValues & { activity: number })[] });

function useInvalidateProgress() {
  const client = useQueryClient();
  return () => Promise.all(['progress', 'progress-history', 'audit', 'audit-trail', 'task', 'activities', 'tasks', 'master-plan'].map((k) => client.invalidateQueries({ queryKey: [k] })));
}

export function useProgressRequest() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: ({ taskId, body }: { taskId: number; body: ProgressRequestBody }) =>
      api<ProgressUpdate>(`/api/progress/${taskId}/request/`, { method: 'POST', body }),
    onSuccess: invalidate,
    meta: { toast: { title: 'Progress sent to the TMO', text: 'The Master Plan shows it once the TMO approves it.' }, errorTitle: 'Progress update not sent' },
  });
}

export function useProgressDecide() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: ({ id, decision, note }: { id: number; decision: 'approved' | 'rejected'; note?: string }) =>
      api<ProgressUpdate>(`/api/progress/requests/${id}/decide/`, { method: 'POST', body: { decision, note: note ?? '' } }),
    onSuccess: invalidate,
    meta: {
      toast: (d: unknown, v: unknown): Message => {
        const code = (d as ProgressUpdate).task_code ?? 'the task';
        return (v as { decision: string }).decision === 'approved'
          ? { title: `Progress of ${code} approved`, text: 'The Master Plan and the Execution tracker show it now.' }
          : { title: `Progress of ${code} rejected`, text: 'The plan stays as it was; the group sees your reason.' };
      },
      errorTitle: (v: unknown) => `Progress not ${(v as { decision: string }).decision}`,
    },
  });
}

export function useProgressWithdraw() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: (id: number) => api<ProgressUpdate>(`/api/progress/requests/${id}/withdraw/`, { method: 'POST' }),
    onSuccess: invalidate,
    meta: { toast: { title: 'Progress request withdrawn', text: 'The TMO no longer sees it. You can send a new one.' }, errorTitle: 'Request not withdrawn' },
  });
}
