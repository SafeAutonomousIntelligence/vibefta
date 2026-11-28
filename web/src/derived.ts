// Derived data (layout, problems), memoized on the identity of the immutable inputs.
import { layoutModel, Layout, VNode } from './layout/layout';
import { Problem, severityById, Severity, validate } from './model/validate';
import { ccfGroupsOf, parentsOf } from './model/graph';
import type { Model } from './model/types';
import type { Selection } from './store';

function memo<A extends object, B, R>(fn: (a: A, b: B) => R): (a: A, b: B) => R {
  let la: A | undefined, lb: B | undefined, lr: R;
  return (a, b) => {
    if (a !== la || b !== lb) { lr = fn(a, b); la = a; lb = b; }
    return lr;
  };
}

export const getLayout = memo((m: Model, c: Record<string, true>): Layout => layoutModel(m, c));
export const getProblems = memo((m: Model, _: null): { list: Problem[]; byId: Record<string, Severity> } => {
  const list = validate(m);
  return { list, byId: severityById(list) };
});
export const getParents = memo((m: Model, _: null) => parentsOf(m));
export const getCcf = memo((m: Model, _: null) => ccfGroupsOf(m));

/** The drawn node for a selection: the exact occurrence if still there, else the primary one. */
export function nodeOf(l: Layout, sel: Selection | null): VNode | undefined {
  if (!sel) return undefined;
  if (sel.key) {
    const v = l.byKey.get(sel.key);
    if (v && v.id === sel.id) return v;
  }
  const pk = l.primary.get(sel.id);
  if (pk) return l.byKey.get(pk);
  return l.byId.get(sel.id)?.[0];
}
