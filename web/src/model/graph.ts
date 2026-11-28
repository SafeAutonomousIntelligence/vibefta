// Small graph helpers over the model.

import type { Gate, Model } from './types';

/** For every id: the gates that use it as an input (one entry per use). */
export function parentsOf(m: Model): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const e of Object.values(m.elements)) {
    if (e.kind !== 'gate') continue;
    for (const i of e.inputs) (out[i] ??= []).push(e.id);
  }
  return out;
}

/** For every basic event that is a CCF member: its group ids. */
export function ccfGroupsOf(m: Model): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const e of Object.values(m.elements)) {
    if (e.kind !== 'ccf') continue;
    for (const i of e.members) (out[i] ??= []).push(e.id);
  }
  return out;
}

/** Top gates: as given by "top", or else every named gate that no gate uses (FORMAT.md §2). */
export function topIds(m: Model, parents = parentsOf(m)): string[] {
  if (typeof m.top === 'string') return [m.top];
  if (Array.isArray(m.top)) return m.top;
  return m.order.filter((id) => m.elements[id]?.kind === 'gate' && !parents[id]?.length);
}

export function gates(m: Model): Gate[] {
  return m.order.map((id) => m.elements[id]).filter((e): e is Gate => e?.kind === 'gate');
}

/** Ids of gates that lie on a cycle (iterative DFS). */
export function cycleGates(m: Model): Set<string> {
  const color: Record<string, number> = {}; // 0 white, 1 grey, 2 black
  const onCycle = new Set<string>();
  for (const start of Object.keys(m.elements)) {
    if (m.elements[start].kind !== 'gate' || color[start]) continue;
    const stack: [string, number][] = [[start, 0]];
    const path: string[] = [start];
    color[start] = 1;
    while (stack.length) {
      const top = stack[stack.length - 1];
      const g = m.elements[top[0]] as Gate;
      if (top[1] >= g.inputs.length) {
        color[top[0]] = 2;
        stack.pop();
        path.pop();
        continue;
      }
      const next = g.inputs[top[1]++];
      const e = m.elements[next];
      if (!e || e.kind !== 'gate') continue;
      if (color[next] === 1) {
        for (let i = path.lastIndexOf(next); i < path.length; i++) onCycle.add(path[i]);
      } else if (!color[next]) {
        color[next] = 1;
        stack.push([next, 0]);
        path.push(next);
      }
    }
  }
  return onCycle;
}
