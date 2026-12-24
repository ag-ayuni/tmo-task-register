import type { ExtraField } from '../api/types';
import { matchingFields } from '../lib/extraSearch';
import { tagColour } from './ExtraFields';

/** The additional fields a search matched, as small coloured tags under the task (1.50.2). */
export default function ExtraTags({ fields, query }: { fields?: ExtraField[]; query: string }) {
  const hits = matchingFields(fields, query);
  if (!hits.length) return null;
  return (
    <span className="xf-mini" aria-label="Matching additional fields">
      {hits.slice(0, 4).map((f) => (
        <span key={f.name} className={`xf-tag sm xc${tagColour(f.name)}`}>
          <span className="xf-tag-name">{f.name}</span>
          <span className={`xf-tag-val${f.value ? '' : ' empty'}`}>{f.value || 'no text'}</span>
        </span>
      ))}
      {hits.length > 4 && <span className="t2 small">{`+${hits.length - 4}`}</span>}
    </span>
  );
}

/** The filter box for the additional fields (the TMO role and administrators). */
export function ExtraSearch({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <span className="xf-search">
      <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
        <path d="M2 2.8v4.4l6.6 6.6a1 1 0 0 0 1.4 0l3.8-3.8a1 1 0 0 0 0-1.4L7.2 2H2.8a.8.8 0 0 0-.8.8z" />
        <circle cx="5" cy="5" r="1" fill="currentColor" stroke="none" />
      </svg>
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} aria-label="Search the additional fields"
        placeholder="Additional fields, e.g. board: BI-7"
        data-tip="Searches the TMO's additional fields: words in a field name or its text, or “name: text” for one field (e.g. contract: PO-44)." />
    </span>
  );
}
