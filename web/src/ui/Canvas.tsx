// The tree canvas: plain SVG, pan/zoom, only visible nodes are rendered, text is hidden when
// zoomed out, positions animate after edits.

import { memo, useCallback, useEffect, useLayoutEffect, useReducer, useRef, useState } from 'react';
import { getCcf, getLayout, getProblems, nodeOf } from '../derived';
import { BOX_H, Layout, LEVEL_H, NODE_W, SYM_H, SYM_TOP, VNode } from '../layout/layout';
import { exprText } from '../model/expr';
import { checkNewId, patch, renameId } from '../model/ops';
import type { Element as MElement, Gate } from '../model/types';
import { GATE_LABEL } from '../model/types';
import type { Severity } from '../model/validate';
import { useEditor } from '../store';
import { addRootGate, goToPrimary, loadExample } from '../commands';
import { BasicShape, GateShape, HouseShape, MissingShape, TransferShape } from './symbols';
import { ellipsize, wrap } from './text';

interface View { x: number; y: number; k: number }
type Pos = { x: number; y: number };

const MIN_K = 0.004;
const MAX_K = 2.5;
const FOOT_H = 17;

// ------------------------------------------------------------------ animation of positions

function useAnimatedPositions(layout: Layout): { at: (v: VNode) => Pos; running: boolean } {
  const st = useRef<{ layout: Layout | null; from: Map<string, Pos>; start: number; dur: number }>(
    { layout: null, from: new Map(), start: 0, dur: 0 });
  const [, tick] = useReducer((x: number) => x + 1, 0);
  const now = performance.now();
  const s = st.current;
  const ease = (t: number) => 1 - Math.pow(1 - t, 3);
  const posAt = (v: VNode, t: number): Pos => {
    const f = s.from.get(v.key);
    if (!f || t >= 1) return v;
    const e = ease(t);
    return { x: f.x + (v.x - f.x) * e, y: f.y + (v.y - f.y) * e };
  };

  if (s.layout !== layout) {
    const prev = s.layout;
    const tPrev = s.dur ? Math.min(1, (now - s.start) / s.dur) : 1;
    const from = new Map<string, Pos>();
    let dur = 0;
    const reduced = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prev && !reduced && layout.nodes.length < 2500) {
      let shared = 0;
      for (const v of layout.nodes) {
        const p = prev.byKey.get(v.key);
        if (p) { from.set(v.key, posAt(p, tPrev)); shared++; }
      }
      if (shared >= 0.3 * layout.nodes.length) {
        for (const v of layout.nodes) {
          if (from.has(v.key)) continue;
          let a = v.parent;
          while (a && !from.has(a.key)) a = a.parent;
          from.set(v.key, a ? from.get(a.key)! : v);
        }
        dur = 280;
      }
    }
    s.from = dur ? from : new Map();
    s.start = now;
    s.dur = dur;
    s.layout = layout;
  }
  const t = s.dur ? Math.min(1, (now - s.start) / s.dur) : 1;
  useEffect(() => {
    if (t < 1) {
      const id = requestAnimationFrame(tick);
      return () => cancelAnimationFrame(id);
    }
  });
  return { at: (v) => posAt(v, t), running: t < 1 };
}

// ------------------------------------------------------------------ node

interface NodeProps {
  v: VNode;
  x: number;
  y: number;
  el: MElement | undefined;
  selected: boolean;
  linked: boolean;
  marked: boolean;
  sev?: Severity;
  lod: 0 | 1 | 2;
  ccf?: string;
  gateP?: number;
  editing: boolean;
}

function quantText(el: MElement | undefined, ccf?: string): { text: string; warn?: boolean } {
  if (!el) return { text: 'undefined', warn: true };
  if (el.kind === 'house') return { text: el.state ? 'TRUE' : 'FALSE' };
  if (el.kind !== 'basic') return { text: '' };
  if (el.probability !== undefined) return { text: `p = ${exprText(el.probability)}` };
  if (el.rate !== undefined) {
    return { text: `λ = ${exprText(el.rate)}${el.repairRate !== undefined ? `  μ = ${exprText(el.repairRate)}` : ''}` };
  }
  if (ccf) return { text: `CCF ${ccf}` };
  return { text: 'not quantified', warn: true };
}

const NodeView = memo(function NodeView(p: NodeProps) {
  const { v, el, lod } = p;
  const W = NODE_W;
  const cls = `node k-${v.kind}${p.selected ? ' selected' : ''}${p.linked ? ' linked' : ''}${p.marked ? ' marked' : ''}`;
  const gate = el?.kind === 'gate' ? (el as Gate) : undefined;
  if (lod === 2) {
    return (
      <g className={cls} data-key={v.key} transform={`translate(${p.x - W / 2},${p.y})`}>
        <rect className="box" width={W} height={SYM_TOP + SYM_H} rx={10} />
      </g>
    );
  }
  const symbol = (() => {
    switch (v.kind) {
      case 'gate': return gate ? <GateShape type={gate.type} k={gate.k} n={gate.inputs.length} /> : null;
      case 'basic': return <BasicShape ccf={!!p.ccf} />;
      case 'house': return <HouseShape />;
      case 'transfer': return <TransferShape />;
      case 'cycle': return <TransferShape />;
      default: return <MissingShape />;
    }
  })();

  let lines: string[] = [];
  let big = '';
  let foot = '';
  let footMono = true;
  let labelled = false;
  if (lod === 0) {
    const label = el && 'label' in el ? el.label : undefined;
    if (label) {
      labelled = true;
      lines = wrap(label, W - 16, 12, 3);
      foot = gate?.inline ? 'nested gate' : v.id;
      footMono = !gate?.inline;
    } else if (gate?.inline) {
      lines = [`${GATE_LABEL[gate.type]}`];
      foot = 'nested gate';
      footMono = false;
    } else {
      lines = wrap(v.id, W - 16, 12.5, 2, 600);
      foot = v.kind === 'gate' && gate ? `${GATE_LABEL[gate.type]} gate` : v.kind === 'basic' ? 'basic event'
        : v.kind === 'house' ? 'house event' : v.kind === 'transfer' ? 'transfer' : v.kind === 'cycle' ? 'cycle!' : 'undefined';
      footMono = false;
    }
    if (v.kind === 'transfer') foot = `⤴ ${foot}`;
  } else {
    // zoomed out: one large line, readable down to ~25 %
    const label = el && 'label' in el ? el.label : undefined;
    big = ellipsize(gate?.inline ? GATE_LABEL[gate.type] : label || v.id, W - 14, 24, 600);
  }
  const areaH = BOX_H - FOOT_H;
  const lh = 14.5;
  const y0 = (areaH - lines.length * lh) / 2 + 11;
  const q = v.kind === 'basic' || v.kind === 'house' || v.kind === 'missing' ? quantText(el, p.ccf) : null;

  return (
    <g className={cls} data-key={v.key} transform={`translate(${p.x - W / 2},${p.y})`}>
      {p.selected && <rect className="sel-ring" x={-5} y={-5} width={W + 10} height={BOX_H + 10} rx={11} />}
      <line className="stem" x1={W / 2} y1={BOX_H} x2={W / 2} y2={SYM_TOP + 2} />
      <rect className="box" width={W} height={BOX_H} rx={7} />
      {lod === 0 && (
        <>
          <line className="foot-sep" x1={1} x2={W - 1} y1={areaH} y2={areaH} />
          {lines.map((l, i) => (
            <text key={i} className={labelled ? 'label' : 'label strong'} x={W / 2} y={y0 + i * lh} textAnchor="middle">{l}</text>
          ))}
          <text className={footMono ? 'foot mono' : 'foot'} x={W / 2} y={BOX_H - 5} textAnchor="middle">
            {ellipsize(foot, W - 30, 10.5)}
          </text>
        </>
      )}
      {lod === 1 && <text className="big-label" x={W / 2} y={BOX_H / 2 + 8.5} textAnchor="middle">{big}</text>}
      <g className="symbol" transform={`translate(${W / 2},${SYM_TOP})`} data-action={v.kind === 'transfer' ? 'goto' : undefined}>
        {symbol}
      </g>
      {lod === 0 && q && q.text && (
        <text className={q.warn ? 'quant warn' : 'quant'} x={W / 2} y={SYM_TOP + SYM_H + 13} textAnchor="middle">
          {ellipsize(q.text, W + 10, 10.5)}
        </text>
      )}
      {lod === 0 && p.gateP !== undefined && (
        <text className="gate-p" x={W / 2 + 25} y={SYM_TOP + 24}>{exprText(p.gateP)}</text>
      )}
      {v.occurrences > 1 && v.kind !== 'cycle' && (
        <g className="link-badge" transform="translate(-6,-8)">
          <rect width={30} height={16} rx={8} />
          <text x={15} y={11.5} textAnchor="middle">{`⧉${v.occurrences}`}</text>
        </g>
      )}
      {p.sev && p.sev !== 'info' && (
        <g className={`sev-badge ${p.sev}`} transform={`translate(${W - 3},3)`}>
          <circle r={8} />
          <text y={4} textAnchor="middle">!</text>
        </g>
      )}
      {v.hidden !== undefined && (
        <g className="collapsed-badge" data-action="expand" transform={`translate(${W / 2 - 18},${SYM_TOP + SYM_H + 4})`}>
          <rect width={36} height={17} rx={8.5} />
          <text x={18} y={12.5} textAnchor="middle">{`+${v.hidden}`}</text>
        </g>
      )}
      {p.selected && v.kind === 'gate' && v.children.length > 0 && lod === 0 && (
        <g className="collapse-btn" data-action="collapse" transform={`translate(${W / 2 + 28},${SYM_TOP + SYM_H - 4})`}>
          <circle r={8} />
          <path d="M -4 0 H 4" />
        </g>
      )}
    </g>
  );
});

// ------------------------------------------------------------------ inline editor

function InlineEditor({ v, pos, view }: { v: VNode; pos: Pos; view: View }) {
  const editing = useEditor((s) => s.editing)!;
  const model = useEditor((s) => s.model);
  const el = model.elements[v.id];
  const initial = editing.field === 'label' ? (el && 'label' in el ? el.label ?? '' : '') : v.id;
  const [value, setValue] = useState(initial);
  const [error, setError] = useState<string | undefined>();
  const done = useRef(false);
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    ref.current?.focus();
    ref.current?.select();
  }, []);
  const commit = () => {
    if (done.current) return;
    const s = useEditor.getState();
    if (editing.field === 'label') {
      done.current = true;
      if (value !== initial) s.run('Edit label', (m) => patch(m, v.id, { label: value.trim() || undefined }));
      s.setEditing(null);
    } else {
      const to = value.trim();
      if (to === v.id) { done.current = true; s.setEditing(null); return; }
      const err = checkNewId(s.model, to, v.id);
      if (err) { setError(err); ref.current?.focus(); return; }
      done.current = true;
      s.run(`Rename ${v.id} → ${to}`, (m) => renameId(m, v.id, to));
      const key = v.parent ? `${v.key.slice(0, v.key.length - v.key.split('/').pop()!.length)}${to}` : to;
      s.select({ id: to, key });
      s.setEditing(null);
    }
  };
  const k = Math.max(view.k, 0.6);
  const left = view.x + (pos.x - NODE_W / 2) * view.k;
  const top = view.y + pos.y * view.k;
  return (
    <div className="inline-editor" style={{ left, top, width: Math.max(NODE_W * view.k, 180) }}>
      <input
        ref={ref}
        value={value}
        spellCheck={false}
        placeholder={editing.field === 'label' ? 'Describe the event…' : 'name'}
        className={editing.field === 'id' ? 'mono' : ''}
        style={{ fontSize: Math.max(12, 12.5 * k) }}
        onChange={(e) => { setValue(e.target.value); setError(undefined); }}
        onKeyDown={(e) => {
          e.stopPropagation();
          if (e.key === 'Enter') { e.preventDefault(); commit(); }
          if (e.key === 'Escape') { done.current = true; useEditor.getState().setEditing(null); }
          if (e.key === 'Tab') { e.preventDefault(); commit(); }
        }}
        onBlur={commit}
      />
      <div className={error ? 'hint error' : 'hint'}>
        {error ?? (editing.field === 'label' ? 'Enter to save · Esc to cancel' : 'Rename everywhere · Enter')}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ minimap

function Minimap({ layout, view, size, onMove }: { layout: Layout; view: View; size: { w: number; h: number }; onMove: (x: number, y: number) => void }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const W = 168, H = 100;
  const b = layout.bounds;
  const bw = Math.max(1, b.x1 - b.x0), bh = Math.max(1, b.y1 - b.y0);
  const s = Math.min((W - 12) / bw, (H - 12) / bh);
  const ox = (W - bw * s) / 2 - b.x0 * s, oy = (H - bh * s) / 2 - b.y0 * s;
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    c.width = W * dpr;
    c.height = H * dpr;
    const g = c.getContext('2d')!;
    g.scale(dpr, dpr);
    const css = getComputedStyle(c);
    const col: Record<string, string> = {
      gate: css.getPropertyValue('--gate'), basic: css.getPropertyValue('--basic'), house: css.getPropertyValue('--house'),
      transfer: css.getPropertyValue('--transfer'), missing: css.getPropertyValue('--error'), cycle: css.getPropertyValue('--error'),
    };
    g.clearRect(0, 0, W, H);
    const nw = Math.max(1.5, NODE_W * s * 0.8), nh = Math.max(1.5, 60 * s);
    for (const v of layout.nodes) {
      g.fillStyle = col[v.kind];
      g.fillRect(ox + v.x * s - nw / 2, oy + v.y * s, nw, nh);
    }
    g.strokeStyle = css.getPropertyValue('--accent');
    g.lineWidth = 1.5;
    const vx = (-view.x / view.k) * s + ox, vy = (-view.y / view.k) * s + oy;
    g.strokeRect(vx, vy, (size.w / view.k) * s, (size.h / view.k) * s);
  });
  const drag = (e: React.PointerEvent) => {
    if (e.buttons !== 1) return;
    const r = (e.currentTarget as HTMLCanvasElement).getBoundingClientRect();
    onMove((e.clientX - r.left - ox) / s, (e.clientY - r.top - oy) / s);
  };
  return (
    <canvas
      ref={ref}
      className="minimap"
      style={{ width: W, height: H }}
      onPointerDown={(e) => { (e.target as HTMLElement).setPointerCapture(e.pointerId); drag(e); }}
      onPointerMove={drag}
      aria-label="Minimap"
    />
  );
}

// ------------------------------------------------------------------ canvas

export function Canvas() {
  const model = useEditor((s) => s.model);
  const collapsed = useEditor((s) => s.collapsed);
  const selection = useEditor((s) => s.selection);
  const editing = useEditor((s) => s.editing);
  const hover = useEditor((s) => s.hover);
  const highlight = useEditor((s) => s.highlight);
  const fitRequest = useEditor((s) => s.fitRequest);
  const focusRequest = useEditor((s) => s.focusRequest);
  const results = useEditor((s) => s.results);
  const layout = getLayout(model, collapsed);
  const problems = getProblems(model, null);
  const ccf = getCcf(model, null);

  const wrapRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [view, setViewState] = useState<View>({ x: 0, y: 40, k: 1 });
  const [showMap, setShowMap] = useState(true);
  const viewRef = useRef(view);
  const setView = useCallback((v: View) => { viewRef.current = v; setViewState(v); }, []);
  const anim = useAnimatedPositions(layout);
  const layoutRef = useRef(layout);
  layoutRef.current = layout;

  useLayoutEffect(() => {
    const el = wrapRef.current!;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    setSize({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  // smooth view changes
  const viewAnim = useRef(0);
  const animateView = useCallback((to: View) => {
    cancelAnimationFrame(viewAnim.current);
    const from = viewRef.current;
    const t0 = performance.now();
    const step = () => {
      const t = Math.min(1, (performance.now() - t0) / 260);
      const e = 1 - Math.pow(1 - t, 3);
      setView({ x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, k: from.k + (to.k - from.k) * e });
      if (t < 1) viewAnim.current = requestAnimationFrame(step);
    };
    viewAnim.current = requestAnimationFrame(step);
  }, [setView]);

  const fitView = useCallback((): View | null => {
    const l = layoutRef.current;
    if (!l.nodes.length || !size.w) return null;
    const b = l.bounds;
    // leave room for the zoom toolbar at the bottom
    const bw = b.x1 - b.x0 + 64, bh = b.y1 - b.y0 + 110;
    const k = Math.max(MIN_K, Math.min(size.w / bw, size.h / bh, 1.1));
    return { k, x: (size.w - (b.x1 - b.x0) * k) / 2 - b.x0 * k, y: Math.max(32, (size.h - 56 - (b.y1 - b.y0) * k) / 2) - b.y0 * k };
  }, [size]);

  // fit after loading a model (and once the size is known)
  const fitDone = useRef(-1);
  useEffect(() => {
    if (!size.w || fitDone.current === fitRequest) return;
    fitDone.current = fitRequest;
    const v = fitView();
    const root = layoutRef.current.roots[0];
    // a large tree would be unreadable when fitted: start at the top at a readable zoom instead
    if (v && v.k < 0.25 && root) setView({ k: 0.6, x: size.w / 2 - root.x * 0.6, y: 40 - root.y * 0.6 });
    else if (v) setView(v);
  }, [fitRequest, size, fitView, setView]);

  // keep the selection visible; center it on explicit focus requests
  const sel = nodeOf(layout, selection);
  const focusDone = useRef(focusRequest);
  useEffect(() => {
    if (!sel || !size.w) return;
    const v = viewRef.current;
    const center = focusDone.current !== focusRequest;
    focusDone.current = focusRequest;
    const k = center && v.k < 0.45 ? 0.8 : v.k;
    const sx = v.x + sel.x * v.k, sy = v.y + sel.y * v.k;
    const m = 60;
    if (center) {
      animateView({ k, x: size.w / 2 - sel.x * k, y: size.h / 3 - sel.y * k });
    } else if (sx < m || sx > size.w - m || sy < m || sy + (SYM_TOP + SYM_H) * v.k > size.h - m) {
      animateView({ k, x: sx < m || sx > size.w - m ? size.w / 2 - sel.x * k : v.x, y: sy < m || sy + 100 * v.k > size.h - m ? size.h / 3 - sel.y * k : v.y });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sel?.key, focusRequest, size.w > 0]);

  // editing needs a readable zoom
  useEffect(() => {
    if (!editing || !sel) return;
    const v = viewRef.current;
    if (v.k < 0.7) animateView({ k: 1, x: size.w / 2 - sel.x, y: size.h / 3 - sel.y });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editing?.key]);

  // wheel: pinch / ctrl+wheel / mouse wheel zoom; trackpad two-finger scroll pans
  useEffect(() => {
    const el = wrapRef.current!;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      cancelAnimationFrame(viewAnim.current);
      const v = viewRef.current;
      const r = el.getBoundingClientRect();
      const px = e.clientX - r.left, py = e.clientY - r.top;
      const mouseWheel = e.deltaMode === 1 || (e.deltaX === 0 && Number.isInteger(e.deltaY) && Math.abs(e.deltaY) >= 50);
      if (e.ctrlKey || e.metaKey || mouseWheel) {
        const f = Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.05 : e.ctrlKey ? 0.01 : 0.0018));
        const k = Math.max(MIN_K, Math.min(MAX_K, v.k * f));
        setView({ k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k });
      } else {
        setView({ ...v, x: v.x - e.deltaX, y: v.y - e.deltaY });
      }
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [setView]);

  // pointer: drag to pan; a click selects
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean; id: number } | null>(null);
  const onPointerDown = (e: React.PointerEvent) => {
    if (e.button !== 0 && e.button !== 1) return;
    const a = document.activeElement as HTMLElement | null;
    if (a && a !== wrapRef.current && a.tagName !== 'BODY' && !a.closest('.inline-editor')) a.blur();
    wrapRef.current?.focus({ preventScroll: true });
    cancelAnimationFrame(viewAnim.current);
    drag.current = { x: e.clientX, y: e.clientY, vx: viewRef.current.x, vy: viewRef.current.y, moved: false, id: e.pointerId };
  };
  const onPointerMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (d) {
      const dx = e.clientX - d.x, dy = e.clientY - d.y;
      if (!d.moved && Math.hypot(dx, dy) > 4) {
        d.moved = true;
        (e.currentTarget as Element).setPointerCapture(d.id);
      }
      if (d.moved) setView({ ...viewRef.current, x: d.vx + dx, y: d.vy + dy });
      return;
    }
    const g = (e.target as Element).closest('[data-key]');
    const key = g?.getAttribute('data-key');
    useEditor.getState().setHover(key ? layout.byKey.get(key)?.id ?? null : null);
  };
  const onPointerUp = (e: React.PointerEvent) => {
    const d = drag.current;
    drag.current = null;
    if (!d || d.moved) return;
    const s = useEditor.getState();
    const target = e.target as Element;
    const g = target.closest('[data-key]');
    const key = g?.getAttribute('data-key');
    const v = key ? layout.byKey.get(key) : undefined;
    if (!v) {
      s.select(null);
      s.setEditing(null);
      return;
    }
    const action = target.closest('[data-action]')?.getAttribute('data-action');
    if (action === 'expand') s.toggleCollapsed(v.id, false);
    else if (action === 'collapse') s.toggleCollapsed(v.id, true);
    if (action === 'goto' || (v.kind === 'transfer' && e.detail >= 2)) { goToPrimary(v.id); return; }
    s.select({ id: v.id, key: v.key });
  };
  const onDoubleClick = (e: React.MouseEvent) => {
    const key = (e.target as Element).closest('[data-key]')?.getAttribute('data-key');
    const v = key ? layout.byKey.get(key) : undefined;
    if (!v) { const f = fitView(); if (f) animateView(f); return; }
    if (v.kind === 'transfer') return;
    if (v.kind === 'gate' || v.kind === 'basic' || v.kind === 'house') useEditor.getState().setEditing({ key: v.key, id: v.id, field: 'label' });
  };

  const zoomBy = (f: number) => {
    const v = viewRef.current;
    const k = Math.max(MIN_K, Math.min(MAX_K, v.k * f));
    const cx = size.w / 2, cy = size.h / 2;
    animateView({ k, x: cx - ((cx - v.x) * k) / v.k, y: cy - ((cy - v.y) * k) / v.k });
  };
  useEffect(() => {
    const h = (e: Event) => {
      const what = (e as CustomEvent).detail;
      if (what === 'fit') { const f = fitView(); if (f) animateView(f); }
      if (what === 'in') zoomBy(1.25);
      if (what === 'out') zoomBy(0.8);
      if (what === 'reset') zoomBy(1 / viewRef.current.k);
    };
    window.addEventListener('fta-view', h);
    return () => window.removeEventListener('fta-view', h);
  });

  // ---- visible set
  const { k } = view;
  const lod: 0 | 1 | 2 = k < 0.14 ? 2 : k < 0.5 ? 1 : 0;
  const x0 = -view.x / k - NODE_W, x1 = (size.w - view.x) / k + NODE_W;
  const y0 = -view.y / k - LEVEL_H, y1 = (size.h - view.y) / k + 20;
  const visible: { v: VNode; p: Pos }[] = [];
  const posOf = new Map<string, Pos>();
  for (const v of layout.nodes) {
    const p = anim.running ? anim.at(v) : v;
    posOf.set(v.key, p);
    if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1) visible.push({ v, p });
  }
  // connectors: one orthogonal "bus" per parent
  const edges: string[] = [];
  for (const v of layout.nodes) {
    if (!v.children.length) continue;
    const pp = posOf.get(v.key)!;
    let minX = pp.x, minY = Infinity;
    for (const c of v.children) {
      const cp = posOf.get(c.key)!;
      minX = Math.min(minX, cp.x);
      minY = Math.min(minY, cp.y);
    }
    const top = pp.y + SYM_TOP + 26;
    // leaves in a stacked column hang from a spine on the column's left
    let spine: number | undefined, colTop = Infinity, colBottom = -Infinity;
    let busFrom = pp.x, busTo = pp.x, busY = Infinity;
    for (const c of v.children) {
      const cp = posOf.get(c.key)!;
      if (c.stackIdx !== undefined) {
        spine = cp.x - NODE_W / 2 - 12;
        colTop = Math.min(colTop, cp.y);
        colBottom = Math.max(colBottom, cp.y);
      } else busY = Math.min(busY, cp.y - 24);
    }
    if (spine !== undefined) busY = Math.min(busY, colTop - 18);
    for (const c of v.children) {
      const cp = posOf.get(c.key)!;
      const x = c.stackIdx !== undefined ? spine! : cp.x;
      busFrom = Math.min(busFrom, x);
      busTo = Math.max(busTo, x);
    }
    const bottom = Math.max(minY, colBottom);
    if (busTo < x0 || Math.min(busFrom, minX) > x1 || bottom < y0 - LEVEL_H || top > y1) continue;
    let d = `M${pp.x} ${top}V${busY}`;
    if (busFrom !== busTo) d += `M${busFrom} ${busY}H${busTo}`;
    if (spine !== undefined) d += `M${spine} ${busY}V${colBottom + BOX_H / 2}`;
    for (const c of v.children) {
      const cp = posOf.get(c.key)!;
      if (c.stackIdx !== undefined) d += `M${spine} ${cp.y + BOX_H / 2}H${cp.x - NODE_W / 2}`;
      else d += `M${cp.x} ${busY}V${cp.y}`;
    }
    edges.push(d);
  }

  const hl = new Set(highlight);
  const editNode = editing ? layout.byKey.get(editing.key) : undefined;
  const isEmpty = layout.nodes.length === 0;
  // the minimap is only useful when the tree does not fit in the view
  const b = layout.bounds;
  const allVisible = view.x + b.x0 * k >= -4 && view.x + b.x1 * k <= size.w + 4 && view.y + b.y0 * k >= -4 && view.y + b.y1 * k <= size.h + 4;

  return (
    <div
      className="canvas"
      ref={wrapRef}
      tabIndex={0}
      aria-label="Fault tree canvas"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerLeave={() => useEditor.getState().setHover(null)}
      onDoubleClick={onDoubleClick}
    >
      <svg width={size.w} height={size.h} className={`lod-${lod}`}>
        <g transform={`translate(${view.x},${view.y}) scale(${k})`}>
          <path className="edges" d={edges.join('')} />
          {visible.map(({ v, p }) => {
            const el = model.elements[v.id];
            return (
              <NodeView
                key={v.key}
                v={v}
                x={p.x}
                y={p.y}
                el={el}
                selected={!!sel && sel.key === v.key}
                linked={hover === v.id && v.occurrences > 1 || (!!sel && sel.id === v.id && sel.key !== v.key)}
                marked={hl.has(v.id)}
                sev={problems.byId[v.id]}
                lod={lod}
                ccf={ccf[v.id]?.[0]}
                gateP={results?.gates?.[v.id]}
                editing={editing?.key === v.key}
              />
            );
          })}
        </g>
      </svg>
      {editNode && editing && (
        <InlineEditor key={editing.key + editing.field} v={editNode} pos={posOf.get(editNode.key)!} view={view} />
      )}
      {isEmpty && (
        <div className="empty">
          <div className="empty-card">
            <h2>Start a fault tree</h2>
            <p>Press <kbd>O</kbd> for an OR top gate or <kbd>A</kbd> for AND, then keep typing: <kbd>B</kbd> adds a basic event, <kbd>Enter</kbd> a sibling.</p>
            <div className="row">
              <button className="btn primary" onClick={() => addRootGate('or')}>Add top gate</button>
              <button className="btn" onClick={() => loadExample('robot.json')}>Open an example</button>
            </div>
          </div>
        </div>
      )}
      <div className="canvas-tools" onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
        <button className="icon-btn" title="Zoom out (−)" onClick={() => zoomBy(0.8)}>−</button>
        <button className="zoom-label" title="Reset zoom to 100%" onClick={() => zoomBy(1 / k)}>{Math.round(k * 100)}%</button>
        <button className="icon-btn" title="Zoom in (+)" onClick={() => zoomBy(1.25)}>+</button>
        <span className="sep" />
        <button className="btn ghost small" title="Fit to screen (F)" onClick={() => { const f = fitView(); if (f) animateView(f); }}>Fit</button>
        <button className="btn ghost small" title="Expand all collapsed gates" disabled={!Object.keys(collapsed).length}
          onClick={() => useEditor.getState().set({ collapsed: {} })}>Expand all</button>
        <button className={`btn ghost small${showMap ? ' on' : ''}`} title="Show or hide the minimap" onClick={() => setShowMap(!showMap)}>Map</button>
      </div>
      {showMap && !isEmpty && !allVisible && size.w > 420 && (
        <div className="minimap-wrap" onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
          <Minimap layout={layout} view={view} size={size} onMove={(x, y) => setView({ ...viewRef.current, x: size.w / 2 - x * viewRef.current.k, y: size.h / 2 - y * viewRef.current.k })} />
        </div>
      )}
    </div>
  );
}
