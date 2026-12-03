import { useEffect } from 'react';

/**
 * Wide tables (1.47): every table wrapper (.tw) on the page is watched.
 * - When the table is wider than its box, a shadow on the side(s) with more columns shows it can scroll.
 * - When its last column holds actions (Approve, Reject, Update progress…), that column stays pinned on
 *   the right while the rest scrolls, so the actions are always in sight.
 * One watcher for the whole app: tables that appear later (a tab, a page, a dialog) are picked up too.
 */
export default function TableHints() {
  useEffect(() => {
    const seen = new WeakSet<HTMLElement>();
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver((entries) => entries.forEach((e) => update(e.target as HTMLElement)));

    function update(el: HTMLElement) {
      const table = el.querySelector(':scope > table');
      if (!table) return;
      const max = el.scrollWidth - el.clientWidth;
      const scrolls = max > 2;
      el.classList.toggle('tw-scrolls', scrolls);
      el.classList.toggle('can-left', scrolls && el.scrollLeft > 2);
      el.classList.toggle('can-right', scrolls && el.scrollLeft < max - 2);
      // Actions in the last column: buttons or button-like links in most of its body cells.
      const cells = table.querySelectorAll(':scope > tbody > tr > td:last-child');
      let withActions = 0;
      cells.forEach((c) => { if (c.querySelector('button, a.btn')) withActions += 1; });
      el.classList.toggle('tw-actions', scrolls && cells.length > 0 && withActions / cells.length >= 0.5);
    }

    function watch(el: HTMLElement) {
      if (seen.has(el)) { update(el); return; }
      seen.add(el);
      el.addEventListener('scroll', () => update(el), { passive: true });
      resize?.observe(el);
      const table = el.querySelector(':scope > table');
      if (table) resize?.observe(table);
      update(el);
    }

    let queued = false;
    const scan = () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        document.querySelectorAll<HTMLElement>('.tw').forEach(watch);
      });
    };
    scan();
    const mo = new MutationObserver(scan);
    mo.observe(document.body, { childList: true, subtree: true });
    window.addEventListener('resize', scan);
    return () => {
      mo.disconnect();
      resize?.disconnect();
      window.removeEventListener('resize', scan);
    };
  }, []);
  return null;
}
