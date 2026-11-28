// Edit operations: pure functions Model -> Model (the store wraps them as undoable commands).
// Models are immutable; each operation copies only what it changes.

import type { BasicEvent, Element, Expr, Gate, GateType, HouseEvent, Model } from './types';
import { ID_RE } from './types';
import { ccfGroupsOf, parentsOf } from './graph';

const withElements = (m: Model, elements: Record<string, Element>, order = m.order): Model => ({ ...m, elements, order });

/** A fresh id like G7 / E12 / H2 that is not used yet. */
export function freshId(m: Model, prefix: string): string {
  let n = 1;
  for (const id of Object.keys(m.elements)) {
    const r = new RegExp(`^${prefix}(\\d+)$`).exec(id);
    if (r) n = Math.max(n, Number(r[1]) + 1);
  }
  while (m.elements[prefix + n]) n++;
  return prefix + n;
}

export type NewKind = { kind: 'gate'; type: GateType } | { kind: 'basic' } | { kind: 'house' };

export function makeElement(m: Model, what: NewKind, id?: string): Element {
  if (what.kind === 'gate') {
    const g: Gate = { kind: 'gate', id: id ?? freshId(m, 'G'), type: what.type, inputs: [] };
    if (what.type === 'atleast') g.k = 2;
    return g;
  }
  if (what.kind === 'basic') return { kind: 'basic', id: id ?? freshId(m, 'E') } as BasicEvent;
  return { kind: 'house', id: id ?? freshId(m, 'H'), state: false } as HouseEvent;
}

/** Add a new element as an input of `parent` at `index` (default: at the end). */
export function addChild(m: Model, parent: string, what: NewKind, index?: number): { model: Model; id: string } {
  const p = m.elements[parent];
  if (!p || p.kind !== 'gate') throw new Error('Select a gate to add an input to.');
  const e = makeElement(m, what);
  const inputs = [...p.inputs];
  inputs.splice(index ?? inputs.length, 0, e.id);
  const elements = { ...m.elements, [e.id]: e, [parent]: { ...p, inputs } };
  return { model: withElements(m, elements, [...m.order, e.id]), id: e.id };
}

/** Add a new standalone element (no parent), e.g. from a table or as a new top gate. */
export function addElement(m: Model, e: Element): Model {
  if (m.elements[e.id]) throw new Error(`The name "${e.id}" is already used.`);
  return withElements(m, { ...m.elements, [e.id]: e }, [...m.order, e.id]);
}

/** Add an existing element as an input of a gate. */
export function addInputRef(m: Model, parent: string, ref: string): Model {
  const p = m.elements[parent];
  if (!p || p.kind !== 'gate') throw new Error('Not a gate.');
  return withElements(m, { ...m.elements, [parent]: { ...p, inputs: [...p.inputs, ref] } });
}

export function moveInput(m: Model, parent: string, from: number, to: number): Model {
  const p = m.elements[parent] as Gate;
  const inputs = [...p.inputs];
  if (to < 0 || to >= inputs.length) return m;
  const [x] = inputs.splice(from, 1);
  inputs.splice(to, 0, x);
  return withElements(m, { ...m.elements, [parent]: { ...p, inputs } });
}

/** Merge fields into an element; `undefined` values delete the field. */
export function patch(m: Model, id: string, fields: Record<string, unknown>): Model {
  const e = m.elements[id];
  if (!e) return m;
  const next: Record<string, unknown> = { ...e, ...fields };
  for (const k of Object.keys(next)) if (next[k] === undefined || next[k] === '') delete next[k];
  return withElements(m, { ...m.elements, [id]: next as unknown as Element });
}

export function setGateType(m: Model, id: string, type: GateType): Model {
  const g = m.elements[id] as Gate;
  const fields: Partial<Gate> = { type, k: type === 'atleast' ? g.k ?? Math.min(2, Math.max(1, g.inputs.length)) : undefined };
  return patch(m, id, fields);
}

export function patchModel(m: Model, fields: Partial<Model>): Model {
  const next = { ...m, ...fields };
  for (const k of Object.keys(next) as (keyof Model)[]) if (next[k] === undefined || next[k] === '') delete next[k];
  return next;
}

export function checkNewId(m: Model, id: string, old?: string): string | undefined {
  if (!id) return 'A name is required.';
  if (!ID_RE.test(id)) return 'Use letters, digits, "_", "-" and "." only.';
  if (id !== old && m.elements[id]) return `"${id}" is already used.`;
  return undefined;
}

const renameInExpr = (e: Expr, from: string, to: string): Expr => {
  if (typeof e !== 'string' || !e.includes(from)) return e;
  const esc = from.replace(/[.*+?^${}()|[\]\\-]/g, '\\$&');
  const plain = /^[A-Za-z_][A-Za-z0-9_]*$/.test(to) ? to : `\`${to}\``;
  return e
    .replace(new RegExp('`' + esc + '`', 'g'), plain)
    .replace(new RegExp(`(?<![A-Za-z0-9_\`])${esc}(?![A-Za-z0-9_\`(])`, 'g'), plain);
};

/** Rename an element and every reference to it (inputs, CCF members, top, formulas). */
export function renameId(m: Model, from: string, to: string): Model {
  if (from === to) return m;
  const err = checkNewId(m, to, from);
  if (err) throw new Error(err);
  const map = new Map<string, string>([[from, to]]);
  // nested inline gates follow their parent's name ("g#1" -> "h#1")
  for (const id of Object.keys(m.elements)) if (id.startsWith(from + '#')) map.set(id, to + id.slice(from.length));
  const r = (id: string) => map.get(id) ?? id;
  const elements: Record<string, Element> = {};
  for (const [id, e0] of Object.entries(m.elements)) {
    let e: Element = map.has(id) ? { ...e0, id: r(id) } : e0;
    if (id === from && e.kind === 'gate' && e.inline) e = { ...e, inline: undefined } as Gate;
    if (e.kind === 'gate' && e.inputs.some((i) => map.has(i))) e = { ...e, inputs: e.inputs.map(r) };
    if (e.kind === 'ccf' && e.members.some((i) => map.has(i))) e = { ...e, members: e.members.map(r) };
    if (m.elements[from].kind === 'param') {
      const x = { ...e } as Record<string, unknown>;
      let changed = false;
      for (const k of ['probability', 'rate', 'repairRate', 'value', 'uncertainty', 'beta']) {
        if (typeof x[k] === 'string') {
          const v = renameInExpr(x[k] as string, from, to);
          if (v !== x[k]) { x[k] = v; changed = true; }
        }
      }
      for (const k of ['factors', 'alpha', 'phi']) {
        if (Array.isArray(x[k])) {
          const v = (x[k] as Expr[]).map((y) => renameInExpr(y, from, to));
          if (v.some((y, i) => y !== (x[k] as Expr[])[i])) { x[k] = v; changed = true; }
        }
      }
      if (changed) e = x as unknown as Element;
    }
    if ((e as Gate).inline === undefined && 'inline' in e) delete (e as Gate).inline;
    elements[r(id)] = e;
  }
  let order = m.order.map(r);
  const wasInline = m.elements[from].kind === 'gate' && (m.elements[from] as Gate).inline;
  if (wasInline) order = [...order, to];
  const top = typeof m.top === 'string' ? r(m.top) : m.top?.map(r);
  return { ...withElements(m, elements, order), ...(top !== undefined ? { top } : {}) };
}

/** Remove one input reference (by position) from a gate, then delete what became orphaned. */
export function removeInput(m: Model, parent: string, index: number): Model {
  const p = m.elements[parent] as Gate;
  const id = p.inputs[index];
  const inputs = p.inputs.filter((_, i) => i !== index);
  const m2 = withElements(m, { ...m.elements, [parent]: { ...p, inputs } });
  return pruneOrphans(m2, [id]);
}

/** Delete an element everywhere: every reference to it, and orphaned descendants. */
export function deleteElement(m: Model, id: string): Model {
  const e = m.elements[id];
  if (!e) return m;
  const elements = { ...m.elements };
  const touched: string[] = [];
  for (const x of Object.values(elements)) {
    if (x.kind === 'gate' && x.inputs.includes(id)) elements[x.id] = { ...x, inputs: x.inputs.filter((i) => i !== id) };
    if (x.kind === 'ccf' && x.members.includes(id)) elements[x.id] = { ...x, members: x.members.filter((i) => i !== id) };
  }
  delete elements[id];
  if (e.kind === 'gate') touched.push(...e.inputs);
  let top = m.top;
  if (typeof top === 'string' && top === id) top = undefined;
  else if (Array.isArray(top)) top = top.filter((t) => t !== id);
  const next: Model = { ...m, elements, order: m.order.filter((x) => x !== id), top };
  if (next.top === undefined) delete next.top;
  return pruneOrphans(next, touched);
}

/**
 * Delete elements in `ids` (and recursively their inputs) that are no longer used by any gate.
 * Kept: top gates, CCF members, house events and named gates that are still referenced.
 */
function pruneOrphans(m: Model, ids: string[]): Model {
  let cur = m;
  const queue = [...ids];
  while (queue.length) {
    const id = queue.pop()!;
    const e = cur.elements[id];
    if (!e || e.kind === 'param' || e.kind === 'ccf') continue;
    const parents = parentsOf(cur);
    if (parents[id]?.length) continue;
    const tops = typeof cur.top === 'string' ? [cur.top] : cur.top ?? [];
    if (tops.includes(id)) continue;
    if (e.kind === 'basic' && ccfGroupsOf(cur)[id]) continue;
    const elements = { ...cur.elements };
    delete elements[id];
    cur = { ...cur, elements, order: cur.order.filter((x) => x !== id) };
    if (e.kind === 'gate') queue.push(...e.inputs);
  }
  return cur;
}
