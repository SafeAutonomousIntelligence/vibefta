// The editor store (zustand). The model is immutable; every edit is a named command
// (Model -> Model) recorded with the model before and after, so undo/redo is exact.

import { create } from 'zustand';
import type { Model } from './model/types';
import { emptyModel } from './model/types';
import type { Results } from './engine/engine';

export interface HistoryEntry {
  label: string;
  before: Model;
  after: Model;
  /** consecutive commands with the same key merge into one undo step (e.g. typing) */
  coalesce?: string;
  time: number;
}

export interface Selection {
  /** element id */
  id: string;
  /** key of the drawn occurrence (a path), when selected on the canvas */
  key?: string;
}

export type Editing = { key: string; id: string; field: 'label' | 'id' } | null;

export interface EditorState {
  model: Model;
  /** the model as last loaded or saved (dirty = model !== savedModel) */
  savedModel: Model;
  fileName: string;
  dirty: boolean;
  past: HistoryEntry[];
  future: HistoryEntry[];
  selection: Selection | null;
  editing: Editing;
  collapsed: Record<string, true>;
  hover: string | null;
  /** element ids to highlight (e.g. a cut set) */
  highlight: string[];
  results: Results | null;
  analyzing: boolean;
  toast: { text: string; kind: 'info' | 'error' } | null;
  /** bumped to ask the canvas to fit or to focus the selection */
  fitRequest: number;
  focusRequest: number;
  bottomTab: string;
  /** problems of a file that could not be opened (shown in a dialog) */
  loadErrors: { fileName: string; problems: string[] } | null;
  dialog: 'examples' | null;

  load(model: Model, fileName: string): void;
  run(label: string, fn: (m: Model) => Model, coalesce?: string): boolean;
  undo(): void;
  redo(): void;
  select(sel: Selection | null, focus?: boolean): void;
  setEditing(e: Editing): void;
  toggleCollapsed(id: string, value?: boolean): void;
  setHover(id: string | null): void;
  setHighlight(ids: string[]): void;
  notify(text: string, kind?: 'info' | 'error'): void;
  markSaved(fileName?: string): void;
  set(p: Partial<EditorState>): void;
}

const MAX_HISTORY = 300;

export const useEditor = create<EditorState>((set, get) => ({
  model: emptyModel(),
  savedModel: emptyModel(),
  fileName: 'untitled.json',
  dirty: false,
  past: [],
  future: [],
  selection: null,
  editing: null,
  collapsed: {},
  hover: null,
  highlight: [],
  results: null,
  analyzing: false,
  toast: null,
  fitRequest: 0,
  focusRequest: 0,
  bottomTab: 'basic',
  loadErrors: null,
  dialog: null,

  load(model, fileName) {
    set({
      model, savedModel: model, fileName, dirty: false, past: [], future: [], selection: null, editing: null, collapsed: {},
      highlight: [], results: null, fitRequest: get().fitRequest + 1,
    });
  },

  run(label, fn, coalesce) {
    const { model, past } = get();
    let after: Model;
    try {
      after = fn(model);
    } catch (e) {
      get().notify((e as Error).message, 'error');
      return false;
    }
    if (after === model) return true;
    const last = past[past.length - 1];
    const now = Date.now();
    if (coalesce && last && last.coalesce === coalesce && now - last.time < 2000) {
      set({ model: after, dirty: after !== get().savedModel, future: [], past: [...past.slice(0, -1), { ...last, after, time: now }] });
    } else {
      set({
        model: after, dirty: after !== get().savedModel, future: [],
        past: [...past, { label, before: model, after, coalesce, time: now }].slice(-MAX_HISTORY),
      });
    }
    return true;
  },

  undo() {
    const { past, future } = get();
    const e = past[past.length - 1];
    if (!e) return;
    set({ model: e.before, past: past.slice(0, -1), future: [e, ...future], dirty: e.before !== get().savedModel, editing: null });
    get().notify(`Undo: ${e.label}`);
  },

  redo() {
    const { past, future } = get();
    const e = future[0];
    if (!e) return;
    set({ model: e.after, past: [...past, { ...e, coalesce: undefined }], future: future.slice(1), dirty: e.after !== get().savedModel, editing: null });
    get().notify(`Redo: ${e.label}`);
  },

  select(selection, focus) {
    set({ selection, ...(focus ? { focusRequest: get().focusRequest + 1 } : {}) });
  },
  setEditing(editing) {
    set({ editing });
  },
  toggleCollapsed(id, value) {
    const c = { ...get().collapsed };
    const v = value ?? !c[id];
    if (v) c[id] = true;
    else delete c[id];
    set({ collapsed: c });
  },
  setHover(hover) {
    if (get().hover !== hover) set({ hover });
  },
  setHighlight(highlight) {
    set({ highlight });
  },
  notify(text, kind = 'info') {
    set({ toast: { text, kind } });
    const t = get().toast;
    setTimeout(() => {
      if (get().toast === t) set({ toast: null });
    }, kind === 'error' ? 5000 : 2200);
  },
  markSaved(fileName) {
    set({ dirty: false, savedModel: get().model, ...(fileName ? { fileName } : {}) });
  },
  set(p) {
    set(p);
  },
}));
