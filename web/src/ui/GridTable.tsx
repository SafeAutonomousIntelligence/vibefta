// A small spreadsheet-like table: windowed rows, sortable columns, editable cells,
// paste of TSV/CSV blocks from Excel or a text editor (one undo step).

import { useEffect, useMemo, useRef, useState } from 'react';
import type { Element, Model } from '../model/types';
import { useEditor } from '../store';

export interface Column {
  key: string;
  title: string;
  width: number;
  get: (e: Element) => string;
  /** returns the new model; throws an Error with a message for invalid input */
  set?: (m: Model, id: string, value: string) => Model;
  mono?: boolean;
  numeric?: boolean;
  /** custom cell (e.g. a checkbox) instead of a text input */
  render?: (e: Element) => React.ReactNode;
  title2?: string;
}

const ROW = 28;

function parseClipboard(text: string): string[][] {
  const lines = text.replace(/\r\n?/g, '\n').replace(/\n$/, '').split('\n');
  const tab = lines.some((l) => l.includes('\t'));
  return lines.map((l) => {
    if (tab) return l.split('\t');
    // simple CSV with optional double quotes
    const out: string[] = [];
    let cur = '', q = false;
    for (let i = 0; i < l.length; i++) {
      const c = l[i];
      if (q) {
        if (c === '"' && l[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c;
      } else if (c === '"') q = true;
      else if (c === ',' || c === ';') { out.push(cur); cur = ''; } else cur += c;
    }
    out.push(cur);
    return out;
  }).map((r) => r.map((c) => c.trim()));
}

interface Props {
  ids: string[];
  columns: Column[];
  /** create a new element; returns the model and the new id */
  create: (m: Model, id?: string) => { model: Model; id: string };
  remove: (m: Model, id: string) => Model;
  addLabel: string;
  empty: string;
}

export function GridTable({ ids, columns, create, remove, addLabel, empty }: Props) {
  const model = useEditor((s) => s.model);
  const selection = useEditor((s) => s.selection);
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [scroll, setScroll] = useState(0);
  const [height, setHeight] = useState(300);
  const bodyRef = useRef<HTMLDivElement>(null);
  const focusAfter = useRef<{ row: number; col: number } | null>(null);

  const rows = useMemo(() => {
    if (!sort) return ids;
    const col = columns.find((c) => c.key === sort.key)!;
    const val = (id: string) => col.get(model.elements[id]);
    return [...ids].sort((a, b) => {
      const x = val(a), y = val(b);
      const nx = Number(x), ny = Number(y);
      const r = x !== '' && y !== '' && !isNaN(nx) && !isNaN(ny) ? nx - ny : x.localeCompare(y, undefined, { numeric: true });
      return r * sort.dir;
    });
  }, [ids, sort, columns, model]);

  useEffect(() => {
    const el = bodyRef.current!;
    const ro = new ResizeObserver(() => setHeight(el.clientHeight));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    const f = focusAfter.current;
    if (!f) return;
    const input = bodyRef.current?.querySelector<HTMLInputElement>(`[data-cell="${f.row}:${f.col}"]`);
    if (input) { input.focus(); input.select(); focusAfter.current = null; }
  });

  const first = Math.max(0, Math.floor(scroll / ROW) - 4);
  const last = Math.min(rows.length, Math.ceil((scroll + height) / ROW) + 4);
  const width = columns.reduce((a, c) => a + c.width, 0) + 36;

  const moveFocus = (row: number, col: number) => {
    if (row < 0 || row >= rows.length) return;
    const el = bodyRef.current!;
    if (row * ROW < el.scrollTop) el.scrollTop = row * ROW;
    if ((row + 1) * ROW > el.scrollTop + el.clientHeight) el.scrollTop = (row + 1) * ROW - el.clientHeight;
    focusAfter.current = { row, col };
    setScroll(el.scrollTop);
  };

  const commit = (id: string, col: Column, value: string): boolean => {
    if (!col.set) return true;
    const e = useEditor.getState().model.elements[id];
    if (!e || col.get(e) === value) return true;
    return useEditor.getState().run(`Edit ${col.title.toLowerCase()} of ${id}`, (m) => col.set!(m, id, value));
  };

  const paste = (ev: React.ClipboardEvent, row: number, colIndex: number) => {
    const text = ev.clipboardData.getData('text/plain');
    if (!text.includes('\t') && !text.includes('\n')) return; // a single value: normal paste
    ev.preventDefault();
    let grid = parseClipboard(text);
    // a header row maps columns by name ("id", "probability", ...)
    const norm = (s: string) => s.toLowerCase().replace(/[^a-z]/g, '');
    const byName = (h: string) => columns.findIndex((c) => norm(c.title) === norm(h) || norm(c.key) === norm(h));
    let cols = grid[0].map((_, i) => colIndex + i);
    if (grid[0].filter((h) => byName(h) >= 0).length >= Math.min(2, grid[0].length)) {
      cols = grid[0].map(byName);
      grid = grid.slice(1);
    }
    const idCol = cols.findIndex((c) => columns[c]?.key === 'id');
    let errors = 0, created = 0, changed = 0;
    useEditor.getState().run(`Paste ${grid.length} row${grid.length === 1 ? '' : 's'}`, (m0) => {
      let m = m0;
      grid.forEach((cells, r) => {
        let id: string | undefined;
        if (idCol >= 0) {
          id = cells[idCol];
          if (!id) return;
          if (!m.elements[id]) { try { const c = create(m, id); m = c.model; id = c.id; created++; } catch { errors++; return; } }
        } else {
          id = rows[row + r];
          if (!id) { const c = create(m); m = c.model; id = c.id; created++; }
        }
        cells.forEach((v, j) => {
          const col = columns[cols[j]];
          if (!col || !col.set || col.key === 'id') return;
          try { m = col.set(m, id!, v); changed++; } catch { errors++; }
        });
      });
      return m;
    });
    useEditor.getState().notify(`Pasted: ${changed} cells${created ? `, ${created} new rows` : ''}${errors ? `, ${errors} skipped (invalid)` : ''}`, errors ? 'error' : 'info');
  };

  return (
    <div className="grid">
      <div className="grid-scroll-x">
        <div style={{ minWidth: width }}>
          <div className="grid-head">
            {columns.map((c) => (
              <button key={c.key} className={`gh${c.numeric ? ' num' : ''}`} style={{ width: c.width }} title={c.title2 ?? `Sort by ${c.title}`}
                onClick={() => setSort(sort?.key === c.key ? (sort.dir === 1 ? { key: c.key, dir: -1 } : null) : { key: c.key, dir: 1 })}>
                {c.title}{sort?.key === c.key ? (sort.dir === 1 ? ' ▲' : ' ▼') : ''}
              </button>
            ))}
            <span style={{ width: 36 }} />
          </div>
          <div className="grid-body" ref={bodyRef} onScroll={(e) => setScroll((e.target as HTMLElement).scrollTop)}>
            <div style={{ height: rows.length * ROW + ROW + 8, position: 'relative' }}>
              {rows.slice(first, last).map((id, j) => {
                const r = first + j;
                const e = model.elements[id];
                if (!e) return null;
                return (
                  <div key={id} className={`gr${selection?.id === id ? ' sel' : ''}`} style={{ top: r * ROW }}
                    onFocus={() => { if (useEditor.getState().selection?.id !== id) useEditor.getState().select({ id }); }}>
                    {columns.map((c, ci) => (
                      <div key={c.key} className={`gc${c.numeric ? ' num' : ''}`} style={{ width: c.width }}>
                        {c.render ? c.render(e) : (
                          <Cell
                            value={c.get(e)}
                            readOnly={!c.set}
                            mono={c.mono}
                            dataCell={`${r}:${ci}`}
                            onCommit={(v) => commit(id, c, v)}
                            onMove={(dr, dc) => moveFocus(r + dr, Math.max(0, Math.min(columns.length - 1, ci + dc)))}
                            onPaste={(ev) => paste(ev, r, ci)}
                          />
                        )}
                      </div>
                    ))}
                    <button className="icon-btn tiny danger row-del" title={`Delete ${id}`} tabIndex={-1}
                      onClick={() => useEditor.getState().run(`Delete ${id}`, (m) => remove(m, id))}>×</button>
                  </div>
                );
              })}
              <div className="gr add-row" style={{ top: rows.length * ROW }}>
                <button className="btn ghost small" onClick={() => {
                  let nid = '';
                  useEditor.getState().run(addLabel, (m) => { const c = create(m); nid = c.id; return c.model; });
                  useEditor.getState().select({ id: nid });
                  moveFocus(rows.length, columns.findIndex((c) => c.key === 'id'));
                }}>+ {addLabel}</button>
                {!rows.length && <span className="muted small">{empty}</span>}
                <span className="muted small paste-hint">Tip: paste rows from Excel or CSV (with a header row like <code>id, probability</code> to match by name).</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function Cell({ value, readOnly, mono, dataCell, onCommit, onMove, onPaste }: {
  value: string; readOnly: boolean; mono?: boolean; dataCell: string;
  onCommit: (v: string) => boolean; onMove: (dr: number, dc: number) => void; onPaste: (e: React.ClipboardEvent) => void;
}) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const commit = () => { if (draft !== value && !onCommit(draft)) setDraft(value); };
  return (
    <input
      className={`cell${mono ? ' mono' : ''}`}
      value={draft}
      readOnly={readOnly}
      data-cell={dataCell}
      spellCheck={false}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onPaste={onPaste}
      onKeyDown={(e) => {
        if (e.key === 'Enter') { e.preventDefault(); commit(); onMove(e.shiftKey ? -1 : 1, 0); }
        else if (e.key === 'Escape') { setDraft(value); (e.target as HTMLElement).blur(); }
        else if (e.key === 'ArrowDown') { e.preventDefault(); commit(); onMove(1, 0); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); commit(); onMove(-1, 0); }
      }}
    />
  );
}
