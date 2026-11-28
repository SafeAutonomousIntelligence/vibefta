// Left panel: the tree as an indented outline (windowed), with search over every element.

import { useEffect, useMemo, useRef, useState } from 'react';
import { getLayout, getProblems, nodeOf } from '../derived';
import type { VNode } from '../layout/layout';
import { useEditor } from '../store';
import { focusElement } from '../commands';
import type { Element, Gate } from '../model/types';
import { KIND_LABEL } from '../model/types';
import { MiniIcon } from './symbols';

const ROW = 26;

function useWindow(count: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [scroll, setScroll] = useState(0);
  const [h, setH] = useState(400);
  useEffect(() => {
    const el = ref.current!;
    const ro = new ResizeObserver(() => setH(el.clientHeight));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const first = Math.max(0, Math.floor(scroll / ROW) - 5);
  const last = Math.min(count, Math.ceil((scroll + h) / ROW) + 5);
  return { ref, first, last, onScroll: (e: React.UIEvent) => setScroll((e.target as HTMLElement).scrollTop), h };
}

const labelOf = (e: Element | undefined) => (e && 'label' in e ? e.label : undefined);

export function Outline() {
  const model = useEditor((s) => s.model);
  const collapsed = useEditor((s) => s.collapsed);
  const selection = useEditor((s) => s.selection);
  const layout = getLayout(model, collapsed);
  const problems = getProblems(model, null);
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const isOpen = (v: VNode) => open[v.key] ?? v.depth < 2;
  const sel = nodeOf(layout, selection);

  // reveal the selection
  useEffect(() => {
    if (!sel) return;
    const add: Record<string, boolean> = {};
    for (let a = sel.parent; a; a = a.parent) if (!isOpen(a)) add[a.key] = true;
    if (Object.keys(add).length) setOpen((o) => ({ ...o, ...add }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sel?.key]);

  const rows = useMemo(() => {
    const out: VNode[] = [];
    const stack = [...layout.roots].reverse();
    while (stack.length) {
      const v = stack.pop()!;
      out.push(v);
      if (v.children.length && (open[v.key] ?? v.depth < 2)) for (let i = v.children.length - 1; i >= 0; i--) stack.push(v.children[i]);
    }
    return out;
  }, [layout, open]);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return null;
    const out: Element[] = [];
    for (const e of Object.values(model.elements)) {
      if (e.kind === 'gate' && e.inline) continue;
      if (e.id.toLowerCase().includes(q) || labelOf(e)?.toLowerCase().includes(q)) out.push(e);
      if (out.length >= 500) break;
    }
    return out.sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }));
  }, [model, query]);

  const count = results ? results.length : rows.length;
  const w = useWindow(count);

  // keep the selected row in view
  useEffect(() => {
    if (results || !sel) return;
    const i = rows.findIndex((r) => r.key === sel.key);
    const el = w.ref.current;
    if (i < 0 || !el) return;
    if (i * ROW < el.scrollTop || (i + 1) * ROW > el.scrollTop + el.clientHeight) el.scrollTop = i * ROW - el.clientHeight / 3;
  }, [sel?.key, rows, results]); // eslint-disable-line react-hooks/exhaustive-deps

  const stats = useMemo(() => {
    const c = { gate: 0, basic: 0, house: 0, param: 0, ccf: 0 };
    for (const e of Object.values(model.elements)) c[e.kind]++;
    return c;
  }, [model]);

  return (
    <div className="outline">
      <div className="panel-head">
        <span className="panel-title">Outline</span>
        <span className="muted small">{stats.gate} gates · {stats.basic} events</span>
      </div>
      <div className="search">
        <input
          id="outline-search"
          type="search"
          placeholder="Search names and labels…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Escape') { setQuery(''); (e.target as HTMLElement).blur(); }
            if (e.key === 'Enter' && results?.[0]) focusElement(results[0].id);
          }}
        />
      </div>
      <div className="outline-list" ref={w.ref} onScroll={w.onScroll}>
        <div style={{ height: count * ROW, position: 'relative' }}>
          {results
            ? results.slice(w.first, w.last).map((e, j) => {
                const i = w.first + j;
                return (
                  <div key={e.id} className={`orow${selection?.id === e.id ? ' sel' : ''}`} style={{ top: i * ROW }}
                    onClick={() => focusElement(e.id)} title={labelOf(e) ?? e.id}>
                    <MiniIcon kind={e.kind} type={(e as Gate).type} />
                    <span className="oid mono">{e.id}</span>
                    <span className="olabel">{labelOf(e) ?? KIND_LABEL[e.kind]}</span>
                  </div>
                );
              })
            : rows.slice(w.first, w.last).map((v, j) => {
                const i = w.first + j;
                const e = model.elements[v.id];
                const sev = problems.byId[v.id];
                return (
                  <div key={v.key} className={`orow${sel?.key === v.key ? ' sel' : selection?.id === v.id ? ' alt' : ''}`}
                    style={{ top: i * ROW, paddingLeft: 6 + v.depth * 14 }}
                    onClick={() => useEditor.getState().select({ id: v.id, key: v.key }, true)}
                    title={labelOf(e) ?? v.id}>
                    <button
                      className={`twisty${v.children.length ? '' : ' none'}`}
                      onClick={(ev) => { ev.stopPropagation(); setOpen({ ...open, [v.key]: !isOpen(v) }); }}
                      tabIndex={-1}
                      aria-label={isOpen(v) ? 'Collapse' : 'Expand'}
                    >{v.children.length ? (isOpen(v) ? '▾' : '▸') : ''}</button>
                    <MiniIcon kind={v.kind === 'cycle' || v.kind === 'missing' ? 'transfer' : v.kind} type={(e as Gate | undefined)?.type} />
                    <span className="oid mono">{(e as Gate | undefined)?.inline ? `(${(e as Gate).type})` : v.id}</span>
                    <span className="olabel">{labelOf(e) ?? ''}</span>
                    {v.hidden !== undefined && <span className="pill">+{v.hidden}</span>}
                    {sev && sev !== 'info' && <span className={`dot ${sev}`} />}
                  </div>
                );
              })}
        </div>
        {results && results.length === 0 && <div className="empty-note">No element matches “{query}”.</div>}
      </div>
    </div>
  );
}
