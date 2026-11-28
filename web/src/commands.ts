// User commands shared by the keyboard, the toolbar and the panels.

import { getLayout, nodeOf } from './derived';
import { EXAMPLES } from './examples';
import { engine } from './engine/engine';
import { loadModel, LoadError, saveModel } from './model/io';
import { addChild, addElement, deleteElement, makeElement, NewKind, removeInput, setGateType } from './model/ops';
import type { Gate, GateType, Model } from './model/types';
import { useEditor } from './store';
import type { VNode } from './layout/layout';

const S = () => useEditor.getState();
const current = (): VNode | undefined => {
  const s = S();
  return nodeOf(getLayout(s.model, s.collapsed), s.selection);
};
const layoutNow = () => getLayout(S().model, S().collapsed);

// ------------------------------------------------------------------ structure editing

const KIND_NAME = (w: NewKind) => (w.kind === 'gate' ? `${w.type.toUpperCase()} gate` : w.kind === 'basic' ? 'basic event' : 'house event');

/** Add a new input under the selected gate (or next to the selected event). */
export function addInput(what: NewKind) {
  const s = S();
  const v = current();
  if (!v) {
    if (what.kind !== 'gate') { s.notify('Select a gate first, or add a gate (O, A, K…) to start a tree.', 'error'); return; }
    return addRootGate(what.type);
  }
  let parentKey: string;
  let parentId: string;
  let index: number | undefined;
  if (v.kind === 'gate' || v.kind === 'transfer') {
    parentId = v.id;
    parentKey = v.kind === 'gate' ? v.key : layoutNow().primary.get(v.id) ?? v.key;
  } else if (v.parent) {
    parentId = v.parent.id;
    parentKey = v.parent.key;
    index = v.index + 1;
  } else return;
  let newId = '';
  const ok = s.run(`Add ${KIND_NAME(what)}`, (m) => {
    const r = addChild(m, parentId, what, index);
    newId = r.id;
    return r.model;
  });
  if (!ok) return;
  if (S().collapsed[parentId]) S().toggleCollapsed(parentId, false);
  const key = childKey(parentKey, parentId, newId);
  s.select({ id: newId, key });
  s.setEditing({ key, id: newId, field: 'label' });
}

function childKey(parentKey: string, parentId: string, childId: string): string {
  const g = S().model.elements[parentId] as Gate;
  const n = g.inputs.filter((x) => x === childId).length;
  return `${parentKey}/${childId}${n > 1 ? '~' + n : ''}`;
}

export function addRootGate(type: GateType = 'or') {
  const s = S();
  let id = '';
  s.run('Add top gate', (m) => {
    const g = makeElement(m, { kind: 'gate', type }, m.order.length ? undefined : 'TOP');
    id = g.id;
    const next = addElement(m, g);
    // a model with an explicit single top gets the new tree as an additional top
    if (typeof next.top === 'string') return { ...next, top: [next.top, id] };
    if (Array.isArray(next.top)) return { ...next, top: [...next.top, id] };
    return next;
  });
  s.select({ id, key: id });
  s.setEditing({ key: id, id, field: 'label' });
}

/** Enter: add a sibling of the same kind after the selected node. */
export function addSibling() {
  const v = current();
  if (!v) return;
  const e = S().model.elements[v.id];
  if (!v.parent) {
    if (e?.kind === 'gate') addRootGate(e.type);
    return;
  }
  let what: NewKind;
  if (e?.kind === 'gate') what = { kind: 'gate', type: e.type };
  else if (e?.kind === 'house') what = { kind: 'house' };
  else what = { kind: 'basic' };
  addInput(what);
}

export function changeType(type: GateType) {
  const v = current();
  if (!v || (v.kind !== 'gate' && v.kind !== 'transfer')) return;
  S().run(`Change gate to ${type.toUpperCase()}`, (m) => setGateType(m, v.id, type));
}

export function deleteSelected() {
  const s = S();
  const v = current();
  if (!v) {
    const id = s.selection?.id;
    if (id && s.model.elements[id]) {
      s.run(`Delete ${id}`, (m) => deleteElement(m, id));
      s.select(null);
    }
    return;
  }
  const next = v.parent ? (v.parent.children[v.index + 1] ?? v.parent.children[v.index - 1] ?? v.parent) : null;
  if (v.parent) s.run(`Delete ${v.id}`, (m) => removeInput(m, v.parent!.id, v.index));
  else s.run(`Delete ${v.id}`, (m) => deleteElement(m, v.id));
  if (next) {
    // keys of later siblings do not change (they are path + id), so the next node is still found
    s.select({ id: next.id, key: next.key });
  } else s.select(null);
}

export function startEdit(field: 'label' | 'id') {
  const v = current();
  if (!v) return;
  if (v.kind === 'missing' || v.kind === 'cycle') return;
  S().setEditing({ key: v.key, id: v.id, field });
}

export function toggleCollapse(value?: boolean) {
  const v = current();
  if (!v) return;
  const id = v.kind === 'gate' ? v.id : v.parent?.id;
  if (!id) return;
  S().toggleCollapsed(id, value);
  if (id !== v.id) S().select({ id, key: v.parent!.key });
}

// ------------------------------------------------------------------ navigation

export function navigate(dir: 'up' | 'down' | 'left' | 'right') {
  const s = S();
  const l = layoutNow();
  const v = current();
  if (!v) {
    const first = l.roots[0];
    if (first) s.select({ id: first.id, key: first.key });
    return;
  }
  let to: VNode | undefined;
  // stacked leaves: up/down walk the column
  const stack = v.stackIdx !== undefined ? v.parent!.children.filter((c) => c.stackIdx !== undefined) : null;
  const si = v.stackIdx ?? 0;
  if (dir === 'up') to = stack && si > 0 ? stack[si - 1] : v.parent ?? undefined;
  else if (dir === 'down') {
    if (stack && si < stack.length - 1) to = stack[si + 1];
    else if (v.kind === 'transfer') {
      const pk = l.primary.get(v.id);
      to = pk ? l.byKey.get(pk) : undefined;
    } else to = v.children[0]?.stackIdx !== undefined ? v.children[0] : v.children[Math.floor((v.children.length - 1) / 2)];
  } else {
    const sibs = v.parent?.children.filter((c) => c.stackIdx === undefined || c.stackIdx === 0);
    const at = sibs?.indexOf(stack ? stack[0] : v) ?? -1;
    const sib = at >= 0 ? sibs![at + (dir === 'left' ? -1 : 1)] : undefined;
    if (sib) to = sib;
    else {
      // nearest node in that direction, preferring the same row
      let best: VNode | undefined;
      let bestScore = Infinity;
      for (const n of l.nodes) {
        const dx = n.x - v.x;
        if (!(dir === 'left' ? dx < 0 : dx > 0)) continue;
        const score = Math.abs(dx) + 4 * Math.abs(n.y - v.y);
        if (score < bestScore) { bestScore = score; best = n; }
      }
      to = best;
    }
  }
  if (to) s.select({ id: to.id, key: to.key });
}

/** Go to the expanded occurrence of a gate (transfer click). */
export function goToPrimary(id: string) {
  const s = S();
  const l = layoutNow();
  const key = l.primary.get(id);
  if (key) s.select({ id, key }, true);
}

/** Select an element anywhere (outline, problems, tables). */
export function focusElement(id: string) {
  const s = S();
  const e = s.model.elements[id];
  if (!e) return;
  const l = layoutNow();
  const key = l.primary.get(id) ?? l.byId.get(id)?.[0]?.key;
  s.select({ id, key }, !!key);
  if (!key) {
    const tab = { param: 'params', ccf: 'ccf', house: 'house', basic: 'basic', gate: null }[e.kind];
    if (tab) s.set({ bottomTab: tab });
  }
}

// ------------------------------------------------------------------ files

let fileHandle: FileSystemFileHandle | null = null;

type FSWindow = Window & {
  showOpenFilePicker?: (o: unknown) => Promise<FileSystemFileHandle[]>;
  showSaveFilePicker?: (o: unknown) => Promise<FileSystemFileHandle>;
};
const pickerTypes = [{ description: 'Risk-MEF JSON model', accept: { 'application/json': ['.json'] } }];

export function openText(text: string, fileName: string): boolean {
  try {
    const m = loadModel(text);
    S().load(m, fileName);
    S().notify(`Opened ${fileName}`);
    return true;
  } catch (e) {
    const problems = e instanceof LoadError ? e.problems : [String(e)];
    S().set({ loadErrors: { fileName, problems } });
    return false;
  }
}

export async function openFile() {
  if (S().dirty && !confirm('Discard unsaved changes?')) return;
  const w = window as FSWindow;
  if (w.showOpenFilePicker) {
    try {
      const [h] = await w.showOpenFilePicker({ types: pickerTypes });
      const f = await h.getFile();
      if (openText(await f.text(), f.name)) fileHandle = h;
    } catch { /* cancelled */ }
    return;
  }
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = '.json,application/json';
  input.onchange = async () => {
    const f = input.files?.[0];
    if (f && openText(await f.text(), f.name)) fileHandle = null;
  };
  input.click();
}

export async function saveFile(saveAs = false) {
  const s = S();
  const text = saveModel(s.model);
  const w = window as FSWindow;
  if (w.showSaveFilePicker) {
    try {
      if (!fileHandle || saveAs) fileHandle = await w.showSaveFilePicker({ suggestedName: s.fileName, types: pickerTypes });
      const out = await fileHandle.createWritable();
      await out.write(text);
      await out.close();
      s.markSaved(fileHandle.name);
      s.notify(`Saved ${fileHandle.name}`);
    } catch { /* cancelled */ }
    return;
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  a.download = s.fileName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  s.markSaved();
  s.notify(`Downloaded ${s.fileName}`);
}

export function newModel() {
  if (S().dirty && !confirm('Discard unsaved changes?')) return;
  fileHandle = null;
  const m: Model = {
    name: 'New fault tree',
    elements: { TOP: { kind: 'gate', id: 'TOP', type: 'or', inputs: [], label: 'Top event' } },
    order: ['TOP'],
  };
  S().load(m, 'untitled.json');
  S().select({ id: 'TOP', key: 'TOP' });
}

export async function loadExample(file: string) {
  if (S().dirty && !confirm('Discard unsaved changes?')) return;
  const ex = EXAMPLES.find((e) => e.file === file);
  try {
    const r = await fetch(`${import.meta.env.BASE_URL}examples/${file}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    fileHandle = null;
    if (openText(await r.text(), file)) S().notify(`Example: ${ex?.name ?? file}`);
  } catch (e) {
    S().notify(`Could not load the example: ${(e as Error).message}`, 'error');
  }
}

// ------------------------------------------------------------------ analysis

export async function analyze() {
  const s = S();
  s.set({ analyzing: true, bottomTab: 'results' });
  try {
    const top = s.results?.top;
    const r = await engine.analyze(s.model, { tasks: ['probability', 'mcs', 'importance'], top });
    S().set({ results: r });
  } catch (e) {
    const msg = (e as Error).message;
    if (msg === 'cancelled') S().notify('Analysis cancelled.');
    else S().notify(`Analysis failed: ${msg}`, 'error');
  } finally {
    S().set({ analyzing: false });
  }
}

export function cancelAnalysis() {
  engine.cancel();
}
