// Automatic layout. Two steps:
//  1. build the drawn tree from the model graph: a shared gate is expanded once (first occurrence in
//     depth-first order) and drawn as a transfer elsewhere; basic/house events are drawn as copies;
//  2. a tidy tree (Reingold–Tilford / Buchheim, via d3-hierarchy) places it top-down.

import { hierarchy, tree } from 'd3-hierarchy';
import { parentsOf, topIds } from '../model/graph';
import type { Gate, Model } from '../model/types';

export const NODE_W = 156;
export const BOX_H = 60;
export const SYM_TOP = BOX_H + 8; // y of the top of the symbol, relative to the node
export const SYM_H = 36;
export const NODE_H = SYM_TOP + SYM_H + 16; // incl. the quantification text below events
export const GAP_X = 20;
export const LEVEL_H = 156;
/** vertical pitch of stacked leaves */
export const STACK_H = NODE_H + 18;
/** gates whose children are all leaves stack them vertically: 3+ leaves, or 2+ in large trees */
export const STACK_MIN = 3;
const STACK_MIN_LARGE = 2;
const LARGE_TREE = 60;

export type VKind = 'gate' | 'basic' | 'house' | 'transfer' | 'missing' | 'cycle';

export interface VNode {
  key: string;
  id: string;
  kind: VKind;
  parent: VNode | null;
  children: VNode[];
  depth: number;
  /** index among the parent's children */
  index: number;
  x: number; // centre of the node
  y: number; // top of the description box
  /** number of drawn occurrences of this element (events) or of transfers to it (gates) */
  occurrences: number;
  /** collapsed gate: number of distinct elements hidden below it */
  hidden?: number;
  /** some children (the leaves) are drawn as a vertical stack ("column") below this gate */
  stacked?: boolean;
  /** position of this leaf in its parent's stacked column */
  stackIdx?: number;
  /** tree number (several tops give several trees) */
  root: number;
}

export interface Layout {
  nodes: VNode[];
  byKey: Map<string, VNode>;
  byId: Map<string, VNode[]>;
  /** key of the primary (expanded) occurrence of every drawn gate */
  primary: Map<string, string>;
  bounds: { x0: number; y0: number; x1: number; y1: number };
  roots: VNode[];
}

function countHidden(m: Model, id: string): number {
  const seen = new Set<string>([id]);
  const stack = [id];
  while (stack.length) {
    const e = m.elements[stack.pop()!];
    if (e?.kind !== 'gate') continue;
    for (const i of e.inputs) if (!seen.has(i)) { seen.add(i); stack.push(i); }
  }
  return seen.size - 1;
}

/** Roots of the drawing: the tops, then named gates that nothing uses (detached trees). */
export function drawingRoots(m: Model): string[] {
  const parents = parentsOf(m);
  const tops = topIds(m, parents).filter((t) => m.elements[t]?.kind === 'gate');
  const extra = m.order.filter((id) => m.elements[id]?.kind === 'gate' && !parents[id]?.length && !tops.includes(id));
  const roots = [...tops, ...extra];
  if (!roots.length) {
    const first = m.order.find((id) => m.elements[id]?.kind === 'gate');
    if (first) roots.push(first);
  }
  return roots;
}

export function buildTree(m: Model, collapsed: Record<string, true> = {}): VNode[] {
  const expanded = new Set<string>();
  const roots: VNode[] = [];
  const all: VNode[] = [];
  const mk = (id: string, key: string, parent: VNode | null, index: number, root: number): VNode => {
    const e = m.elements[id];
    const kind: VKind = !e || e.kind === 'param' || e.kind === 'ccf' ? 'missing' : e.kind;
    const v: VNode = { key, id, kind, parent, children: [], depth: parent ? parent.depth + 1 : 0, index, x: 0, y: 0, occurrences: 1, root };
    all.push(v);
    return v;
  };

  drawingRoots(m).forEach((rid, r) => {
    const root = mk(rid, rid, null, 0, r);
    roots.push(root);
    // iterative pre-order DFS: the first occurrence of a gate is the one that gets expanded
    const stack: VNode[] = [root];
    while (stack.length) {
      const v = stack.pop()!;
      if (v.kind !== 'gate') continue;
      if (expanded.has(v.id)) {
        // drawn already: a transfer to the first occurrence, or a cycle back to an ancestor
        let a = v.parent;
        while (a && a.id !== v.id) a = a.parent;
        v.kind = a ? 'cycle' : 'transfer';
        continue;
      }
      expanded.add(v.id);
      if (collapsed[v.id]) {
        v.hidden = countHidden(m, v.id);
        continue;
      }
      const g = m.elements[v.id] as Gate;
      const seen: Record<string, number> = {};
      v.children = g.inputs.map((cid, i) => {
        const n = (seen[cid] = (seen[cid] ?? 0) + 1);
        return mk(cid, `${v.key}/${cid}${n > 1 ? '~' + n : ''}`, v, i, r);
      });
      for (let i = v.children.length - 1; i >= 0; i--) stack.push(v.children[i]);
    }
  });

  // occurrences: copies of events, transfers of gates
  const count = new Map<string, number>();
  for (const v of all) if (v.kind !== 'cycle') count.set(v.id, (count.get(v.id) ?? 0) + 1);
  for (const v of all) v.occurrences = count.get(v.id) ?? 1;
  return roots;
}

export function layoutModel(m: Model, collapsed: Record<string, true> = {}): Layout {
  const roots = buildTree(m, collapsed);
  const nodes: VNode[] = [];
  const byKey = new Map<string, VNode>();
  const byId = new Map<string, VNode[]>();
  const primary = new Map<string, string>();
  if (!roots.length) return { nodes, byKey, byId, primary, bounds: { x0: 0, y0: 0, x1: 0, y1: 0 }, roots };

  // Leaf-only children of a gate are stacked vertically: in the tidy tree they become a chain
  // (each one the only child of the previous), which reserves one column at every depth they
  // span. They are then drawn closer together (STACK_H < LEVEL_H) inside that reserved space.
  type H = { v: VNode | null; children: H[] };
  let count = 0;
  for (const r of roots) { const st = [r]; while (st.length) { const x = st.pop()!; count++; st.push(...x.children); } }
  const minStack = count > LARGE_TREE ? STACK_MIN_LARGE : STACK_MIN;
  const wrap = (v: VNode): H => {
    const leaves = v.children.filter((c) => !c.children.length);
    if (leaves.length < minStack) return { v, children: v.children.map(wrap) };
    v.stacked = true;
    let chain: H[] = [];
    for (let i = leaves.length - 1; i >= 0; i--) {
      leaves[i].stackIdx = i;
      chain = [{ v: leaves[i], children: chain }];
    }
    // the column takes the place of the first leaf; gates keep their order around it
    const children: H[] = [];
    for (const c of v.children) {
      if (c === leaves[0]) children.push(chain[0]);
      else if (c.children.length) children.push(wrap(c));
    }
    return { v, children };
  };
  const superRoot: H = { v: null, children: roots.map(wrap) };
  const h = hierarchy<H>(superRoot, (d) => d.children);
  tree<H>()
    .nodeSize([NODE_W + GAP_X, LEVEL_H])
    .separation((a, b) => (a.parent === b.parent ? (a.depth === 1 ? 1.6 : 1) : 1.18))(h);

  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  h.each((d) => {
    const v = d.data.v;
    if (!v) return;
    v.x = Math.round(d.x!);
    v.y = (d.depth - 1) * LEVEL_H;
    if (v.stackIdx !== undefined) v.y = v.parent!.y + LEVEL_H + v.stackIdx * STACK_H; // parents are visited first
    nodes.push(v);
    byKey.set(v.key, v);
    const list = byId.get(v.id);
    if (list) list.push(v);
    else byId.set(v.id, [v]);
    if (v.kind === 'gate') primary.set(v.id, v.key);
    x0 = Math.min(x0, v.x - NODE_W / 2);
    x1 = Math.max(x1, v.x + NODE_W / 2);
    y0 = Math.min(y0, v.y);
    y1 = Math.max(y1, v.y + NODE_H);
  });
  return { nodes, byKey, byId, primary, bounds: { x0, y0, x1, y1 }, roots };
}

/** True if two drawn nodes overlap (used by the tests). */
export function overlaps(a: VNode, b: VNode): boolean {
  return Math.abs(a.x - b.x) < NODE_W && Math.abs(a.y - b.y) < NODE_H;
}
