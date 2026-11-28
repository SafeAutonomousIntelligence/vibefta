// Light validation in the editor. The engine performs the authoritative checks;
// these catch the common mistakes while typing.

import { checkExpr } from './expr';
import { ccfGroupsOf, cycleGates, parentsOf, topIds } from './graph';
import type { Expr, Model } from './types';

export type Severity = 'error' | 'warning' | 'info';
export interface Problem {
  severity: Severity;
  message: string;
  /** element the problem belongs to (for badges and "click to focus") */
  id?: string;
}

const RANK: Record<Severity, number> = { error: 3, warning: 2, info: 1 };

export function validate(m: Model): Problem[] {
  const out: Problem[] = [];
  const add = (severity: Severity, message: string, id?: string) => out.push({ severity, message, id });
  const parents = parentsOf(m);
  const groups = ccfGroupsOf(m);
  const els = m.elements;

  const usedNames = new Set<string>();
  const expr = (e: Expr | undefined, what: string, id: string) => {
    if (e === undefined) return;
    const c = checkExpr(e);
    c.names.forEach((n) => usedNames.add(n));
    if (c.error) add('error', `${what}: ${c.error}`, id);
    for (const n of c.names) {
      if (n === 't') continue;
      if (!els[n]) add('error', `${what}: unknown parameter "${n}"`, id);
      else if (els[n].kind !== 'param') add('error', `${what}: "${n}" is a ${els[n].kind === 'gate' ? 'gate' : 'event'}, not a parameter`, id);
    }
  };

  // top
  const tops = topIds(m, parents);
  if (m.top !== undefined) {
    for (const t of tops) {
      if (!els[t]) add('error', `Top "${t}" is not defined`);
      else if (els[t].kind !== 'gate') add('error', `Top "${t}" must be a gate`, t);
    }
  }
  if (!tops.length && Object.values(els).some((e) => e.kind === 'gate')) add('warning', 'No top gate (every gate is used by another gate — a cycle?)');

  // gates
  const cyc = cycleGates(m);
  for (const e of Object.values(els)) {
    if (e.kind !== 'gate') continue;
    const name = e.inline ? `Nested ${e.type.toUpperCase()} gate` : `Gate "${e.id}"`;
    const n = e.inputs.length;
    for (const i of e.inputs) {
      const x = els[i];
      if (!x) add('error', `${name}: "${i}" is not defined`, e.id);
      else if (x.kind === 'param' || x.kind === 'ccf') add('error', `${name}: "${i}" is a ${x.kind === 'param' ? 'parameter' : 'CCF group'} and cannot be a gate input`, e.id);
    }
    if (new Set(e.inputs).size !== n) add('warning', `${name} uses the same input twice`, e.id);
    if (cyc.has(e.id)) add('error', `${name} is part of a cycle`, e.id);
    if (n === 0) add('error', `${name} has no inputs`, e.id);
    else if (e.type === 'not' && n !== 1) add('error', `${name}: NOT takes exactly one input`, e.id);
    else if ((e.type === 'xor' || e.type === 'iff') && n !== 2) add('error', `${name}: ${e.type.toUpperCase()} takes two inputs`, e.id);
    else if (n === 1 && e.type !== 'not' && e.type !== 'atleast') add('info', `${name} has a single input`, e.id);
    if (e.type === 'atleast') {
      const k = e.k ?? 0;
      if (!Number.isInteger(k) || k < 1 || k > n) add('error', `${name}: k = ${k} must be between 1 and ${n}`, e.id);
    }
    if (m.top !== undefined && !e.inline && !parents[e.id]?.length && !tops.includes(e.id)) {
      add('warning', `${name} is not connected to the top`, e.id);
    }
  }

  // basic events
  for (const e of Object.values(els)) {
    if (e.kind === 'basic') {
      const name = `Basic event "${e.id}"`;
      const g = groups[e.id];
      const quantified = e.probability !== undefined || e.rate !== undefined;
      if (e.probability !== undefined && e.rate !== undefined) add('error', `${name} has both a probability and a rate`, e.id);
      if (e.repairRate !== undefined && e.rate === undefined) add('error', `${name}: a repair rate needs a rate`, e.id);
      if (!quantified && !g) add('warning', `${name} is not quantified`, e.id);
      if (quantified && g) add('error', `${name} is a member of CCF group "${g[0]}" and must not have its own probability or rate`, e.id);
      if (g && g.length > 1) add('error', `${name} is in several CCF groups (${g.join(', ')})`, e.id);
      if (typeof e.probability === 'number' && (e.probability < 0 || e.probability > 1)) add('error', `${name}: probability ${e.probability} is outside [0, 1]`, e.id);
      if (typeof e.rate === 'number' && e.rate < 0) add('error', `${name}: negative rate`, e.id);
      expr(e.probability, `${name} probability`, e.id);
      expr(e.rate, `${name} rate`, e.id);
      expr(e.repairRate, `${name} repair rate`, e.id);
      if (!parents[e.id]?.length) add('info', `${name} is not used by any gate`, e.id);
    } else if (e.kind === 'param') {
      expr(e.value, `Parameter "${e.id}"`, e.id);
      if (e.uncertainty !== undefined) expr(e.uncertainty, `Parameter "${e.id}" uncertainty`, e.id);
    } else if (e.kind === 'house') {
      if (!parents[e.id]?.length) add('info', `House event "${e.id}" is not used by any gate`, e.id);
    } else if (e.kind === 'ccf') {
      const name = `CCF group "${e.id}"`;
      for (const x of e.members) {
        if (!els[x]) add('error', `${name}: member "${x}" is not defined`, e.id);
        else if (els[x].kind !== 'basic') add('error', `${name}: member "${x}" is not a basic event`, e.id);
      }
      if (e.members.length < 2) add('error', `${name} needs at least two members`, e.id);
      if ((e.rate === undefined) === (e.probability === undefined)) add('error', `${name}: set either a rate or a probability`, e.id);
      expr(e.rate, `${name} rate`, e.id);
      expr(e.probability, `${name} probability`, e.id);
      const need: Record<string, unknown> = { 'beta-factor': e.beta, MGL: e.factors, 'alpha-factor': e.alpha, 'phi-factor': e.phi };
      const field = { 'beta-factor': 'beta', MGL: 'factors', 'alpha-factor': 'alpha', 'phi-factor': 'phi' }[e.model];
      if (need[e.model] === undefined) add('error', `${name}: the ${e.model} model needs "${field}"`, e.id);
      if (e.beta !== undefined) expr(e.beta, `${name} beta`, e.id);
      for (const l of [e.factors, e.alpha, e.phi]) l?.forEach((x, i) => expr(x, `${name} factor ${i + 1}`, e.id));
      if (e.model === 'phi-factor' && e.phi?.every((x) => typeof x === 'number')) {
        const s = (e.phi as number[]).reduce((a, b) => a + b, 0);
        if (Math.abs(s - 1) > 1e-9) add('error', `${name}: phi factors must sum to 1 (sum is ${s})`, e.id);
      }
    }
  }
  for (const e of Object.values(els)) {
    if (e.kind === 'param' && !usedNames.has(e.id)) add('info', `Parameter "${e.id}" is not used`, e.id);
  }
  return out;
}

/** Highest severity per element id (for node badges). */
export function severityById(problems: Problem[]): Record<string, Severity> {
  const out: Record<string, Severity> = {};
  for (const p of problems) {
    if (!p.id) continue;
    const cur = out[p.id];
    if (!cur || RANK[p.severity] > RANK[cur]) out[p.id] = p.severity;
  }
  return out;
}
