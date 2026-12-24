import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { usePaged, useSummary, useWorkGroups } from '../api/queries';
import type { PartnerLink, Review, TaskRef } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { BarChart } from '../components/charts';
import LinkNetwork, { type GroupLinks } from '../components/LinkNetwork';
import { useScope } from '../components/WorkGroupScope';
import { ApprovalBadge, Empty, ErrorText, Pager, Panel, Tip, usePaging, Unlinked } from '../components/ui';
import { drillOf } from '../lib/drill';
import { fmtDate } from '../lib/format';
import { useRefs } from '../lib/useRefs';

function Their({ info, code, rejected }: { info: TaskRef | null; code: string; rejected?: string }) {
  if (info) return <Link to={`/tasks/${info.id}`}><span className="mono nowrap">{info.code}</span><div className="t2">{info.title}</div></Link>;
  return code ? <span className="mono nowrap">{code}</span> : rejected ? <Unlinked code={rejected} /> : <span className="t2">—</span>;
}

function LeaderReview({ row }: { row: Review }) {
  if (!row.review) return null;
  const note = [row.review_note, row.review_date ? `Proposed date: ${fmtDate(row.review_date)}` : '', row.reviewed_by_name].filter(Boolean).join('\n');
  return <ApprovalBadge decision={row.review} note={note} />;
}

function Status({ issues, agreed, linked }: { issues: string[]; agreed: boolean; linked: boolean }) {
  return (
    <>
      {issues.length ? <span className="chk bad" data-tip={issues.join('\n')}>{issues.length} to fix</span> : <span className="chk ok">OK</span>}{' '}
      {agreed ? <span className="chk ok">Agreed both sides</span> : linked ? <span className="chk warn">Waiting for their side</span> : null}
    </>
  );
}

const dash = (v: string | undefined | null) => v || <span className="t2">—</span>;

export default function LinksPage() {
  const { wg } = useScope();
  const refs = useRefs();
  const navigate = useNavigate();
  const { canEditGroup } = useAuth();
  const aPaging = usePaging(50);
  const bPaging = usePaging(50);
  const summary = useSummary(wg);
  const groups = useWorkGroups();
  // A group picked in the diagram filters both tables to the rows with that group on the other side.
  const [picked, setPicked] = useState<number | null>(null);
  const pick = (id: number | null) => {
    setPicked(id);
    aPaging.setPage(1);
    bPaging.setPage(1);
  };
  // Links are partner rows (1.41): our tasks' rows (what we need from a group, which enables or supports us),
  // and other groups' rows that name ours (what they need from us: we enable or support them).
  const a = usePaged<PartnerLink>('partners', { task__work_group: wg, work_group: picked, page: aPaging.page, page_size: aPaging.size });
  const b = usePaged<PartnerLink>('partners', { work_group: wg, task__work_group: picked, page: bPaging.page, page_size: bPaging.size }, !!wg);
  const s = summary.data;
  const links: GroupLinks[] = s?.links_by_group ?? [];
  const set = s ? drillOf(s) : null;
  const center = wg ? groups.data?.find((g) => g.id === wg)?.code ?? '' : 'ALL';
  const pickedCode = links.find((g) => g.id === picked)?.code;
  const edit = (task: TaskRef) =>
    canEditGroup(task.work_group_code, task.status) ? (
      (label: string) => <button type="button" className="btn sm" onClick={() => navigate(`/tasks/${task.id}/edit?section=1`)}>{label}</button>
    ) : null;

  // The same links counted per group: its own panel, and beside the diagram in full screen.
  const byGroup = (height: number) => (
    <>
      <BarChart
        labels={links.map((g) => g.code)}
        height={height}
        unit="rows"
        fullLabel={(i) => `${links[i].code} – ${links[i].name}`}
        series={[
          { name: 'We need from them', color: 'var(--amber)', values: links.map((g) => g.need) },
          { name: 'They need from us', color: 'var(--accent)', values: links.map((g) => g.deliver) },
        ]}
        drill={(i, si) => set?.(
          `${si ? 'deliver_to' : 'need_from'}:${links[i].code}`,
          `${links[i].code} · ${si ? 'They need from us' : 'We need from them'}`,
        ) ?? null}
      />
    </>
  );

  return (
    <div className="stack">
      <p className="intro">
        Links are partner rows: a task names the groups that enable or support it, with what it needs from each, when, and
        their task number. They fill themselves from the register; a link is agreed once the partner
        group&apos;s leader approves it and both tasks name each other.
      </p>
      <div className="grid g-ov">
        <Panel title="Links between work groups"
          tip="Our group in the centre, every other group around it, the busiest at the top. Amber arrows into the centre: what our tasks need from that group (it enables or supports us). Blue arrows out: what its tasks need from us (we enable or support it). The number on a group is its total links; its ring shows the share of each. Click a group to filter the tables; double-click it for its rows."
          actions={picked ? <button type="button" className="btn sm" onClick={() => pick(null)}>Show all groups</button> : undefined}>
          {s ? (
            <LinkNetwork center={center} groups={links} selected={picked} onSelect={pick}
              drill={(g) => set?.(`need_from:${g.code}`, `${g.code} · We need from them`) ?? null}
              side={byGroup(300)} />
          ) : <div className="skel" style={{ height: 300 }} />}
        </Panel>
        <Panel title="Links by group" tip="The same links as the diagram, counted per group.">
          {s ? byGroup(230) : <div className="skel" style={{ height: 230 }} />}
        </Panel>
      </div>
      {pickedCode && <p className="t2 filter-note">Showing the rows with {pickedCode} on the other side.</p>}
      <Panel title={wg ? 'What we need from other groups' : 'Every partner row'} tip="One row per partner group named on a task (up to twenty per task): the group enables or supports the task. Fill in what we need and when. Their task is optional: when it is empty, the partner leader's approval creates a Draft task in their register, linked both ways.">
        <ErrorText error={a.error} />
        <div className="tw"><table>
          <thead><tr><th>Our task</th><th>Partner group</th><th>Role</th><th>What we need</th><th>When needed</th><th>Their task</th><th>Check</th><th>Leader review <Tip text="The partner group's leader approves or rejects, with a reason when needed." /></th><th /></tr></thead>
          <tbody>
            {a.data?.results.map((p) => (
              <tr key={p.id}>
                <td className="id"><Link to={`/tasks/${p.task}`}>{p.task_ref.code}</Link><div className="t2">{p.task_ref.title}</div></td>
                <td><span className="tag wg">{p.work_group_code}</span></td>
                <td>{dash(refs.value(p.role))}</td>
                <td>{dash(p.need)}</td>
                <td className="nowrap">{dash(refs.value(p.needed_when))}</td>
                <td className="small"><Their info={p.their_task_info} code={p.their_task_ref} rejected={p.rejected_task_ref} /></td>
                <td><Status issues={p.issues} agreed={p.agreed} linked={!!p.their_task_info} /></td>
                <td><LeaderReview row={p} /></td>
                <td className="r">{edit(p.task_ref)?.(p.issues.length ? 'Fill in' : 'Edit')}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
        {a.data && !a.data.count && <Empty>No partner groups named on these tasks.</Empty>}
        {a.data && <Pager count={a.data.count} page={aPaging.page} size={aPaging.size} onPage={aPaging.setPage} onSize={aPaging.setSize} />}
      </Panel>
      {wg && (
        <Panel title="What other groups need from us" tip="Other groups' tasks that named ours as their partner: we enable or support them. Our group's leader approves or rejects each one on Leader approvals.">
          <ErrorText error={b.error} />
          <div className="tw"><table>
            <thead><tr><th>Their task</th><th>Their group</th><th>We</th><th>What they need</th><th>When needed</th><th>Our task</th><th>Check</th><th>Our leader&apos;s review</th></tr></thead>
            <tbody>
              {b.data?.results.map((p) => (
                <tr key={p.id}>
                  <td className="id"><Link to={`/tasks/${p.task}`}>{p.task_ref.code}</Link><div className="t2">{p.task_ref.title}</div></td>
                  <td><span className="tag wg">{p.task_ref.work_group_code}</span></td>
                  <td>{refs.value(p.role) ? `${refs.value(p.role)} them` : dash('')}</td>
                  <td>{dash(p.need)}</td>
                  <td className="nowrap">{dash(refs.value(p.needed_when))}</td>
                  <td className="small"><Their info={p.their_task_info} code={p.their_task_ref} rejected={p.rejected_task_ref} /></td>
                  <td><Status issues={p.issues} agreed={p.agreed} linked={!!p.their_task_info} /></td>
                  <td><LeaderReview row={p} /></td>
                </tr>
              ))}
            </tbody>
          </table></div>
          {b.data && !b.data.count && <Empty>No other group has named ours as a partner yet.</Empty>}
          {b.data && <Pager count={b.data.count} page={bPaging.page} size={bPaging.size} onPage={bPaging.setPage} onSize={bPaging.setSize} />}
        </Panel>
      )}
    </div>
  );
}
