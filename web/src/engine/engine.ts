// The analysis engine interface and its WebAssembly implementation (the C++ engine compiled with
// Emscripten, running in a Web Worker). MockEngine remains for tests.

import type { Model } from '../model/types';
import { saveModel } from '../model/io';

export type Task = 'probability' | 'gates' | 'mcs' | 'importance';

export interface AnalysisOptions {
  /** top gate to analyse (default: the model's first top) */
  top?: string;
  /** overrides the model's missionTime */
  missionTime?: number;
  tasks: Task[];
  /** cut-set probability cutoff */
  cutoff?: number;
  maxOrder?: number;
}

export type Method = 'exact' | 'truncated' | 'bounded' | 'estimated';

/** Mirrors the engine's results file (FORMAT.md §8). Every part is optional. */
export interface Results {
  tool: string;
  top?: string;
  missionTime?: number;
  probability?: { value: number; method: Method };
  /** probability of every gate, keyed by gate id (nested gates: "<parent>#n") */
  gates?: Record<string, number>;
  cutSets?: { count: number; cutoff?: number; list: [string[], number][] };
  importance?: Record<string, { birnbaum?: number; fv?: number; raw?: number; rrw?: number }>;
  warnings: string[];
}

export interface Engine {
  readonly name: string;
  /** false while no real engine is connected */
  readonly available: boolean;
  /** Analyse a model. The WASM implementation serializes it with saveModel() and runs it in a worker. */
  analyze(model: Model, options: AnalysisOptions): Promise<Results>;
  /** Stops a running analysis; its promise rejects with "cancelled". */
  cancel(): void;
}

/** Stand-in without an engine (tests). */
export class MockEngine implements Engine {
  readonly name = 'mock';
  readonly available = false;
  cancel(): void {}
  async analyze(_model: Model, options: AnalysisOptions): Promise<Results> {
    return {
      tool: 'mock',
      top: options.top,
      warnings: ['No analysis engine is connected.'],
    };
  }
}

/** Engine's JSON report (subset used here; see FORMAT.md §8). */
interface EngineReport {
  tool: string;
  missionTime?: number;
  results: {
    top: string;
    probability?: { value: number; method: Method };
    error?: string;
    cutSets?: { count?: string; error?: string; top?: { p: number; events: string[] }[] };
    importance?: Record<string, { birnbaum: number; fv: number; raw: number; rrw: number }>;
  }[];
  gates?: Record<string, number>;
  diagnostics: { severity: string; code: string; message: string; where?: string }[];
}

export function toResults(rep: EngineReport): Results {
  const r = rep.results[0];
  const warnings = rep.diagnostics.filter((d) => d.severity !== 'info').map((d) => `${d.message}${d.where ? ` (${d.where})` : ''}`);
  if (r?.error) warnings.unshift(`No result: ${r.error}`);
  if (r?.cutSets?.error) warnings.push(`Cut sets: ${r.cutSets.error}`);
  const out: Results = { tool: rep.tool, top: r?.top, missionTime: rep.missionTime, warnings };
  if (r?.probability) out.probability = r.probability;
  if (rep.gates) out.gates = rep.gates;
  if (r?.cutSets && !r.cutSets.error)
    out.cutSets = { count: Number(r.cutSets.count ?? 0), list: (r.cutSets.top ?? []).map((c) => [c.events, c.p]) };
  if (r?.importance) out.importance = r.importance;
  return out;
}

/** The exact BDD engine compiled to WebAssembly, running in a Web Worker (the page never blocks). */
export class WasmEngine implements Engine {
  readonly name = 'VibeFTA (WebAssembly)';
  readonly available = true;
  private worker: Worker | null = null;
  private next = 1;
  private pending = new Map<number, { resolve: (r: Results) => void; reject: (e: Error) => void }>();

  private get w(): Worker {
    if (!this.worker) {
      this.worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' });
      this.worker.onmessage = (ev: MessageEvent<{ id: number; report?: string; error?: string }>) => {
        const p = this.pending.get(ev.data.id);
        if (!p) return;
        this.pending.delete(ev.data.id);
        if (ev.data.error !== undefined) {
          p.reject(new Error(ev.data.error));
          this.restart();  // e.g. out of memory: the module state is not reusable
        }
        else p.resolve(toResults(JSON.parse(ev.data.report!) as EngineReport));
      };
      this.worker.onerror = (ev) => {
        for (const p of this.pending.values()) p.reject(new Error(ev.message || 'engine failed to load'));
        this.pending.clear();
        this.restart();
      };
    }
    return this.worker;
  }

  analyze(model: Model, options: AnalysisOptions): Promise<Results> {
    const id = this.next++;
    // node budget per module: ~70 bytes/node all-in, so about 1.1 GB at most inside a browser tab
    const opts = { top: options.top, missionTime: options.missionTime, tasks: options.tasks,
      cutoff: options.cutoff, topK: 500, nodeBudget: 16_000_000 };
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.w.postMessage({ id, model: saveModel(model), options: opts });
    });
  }

  private restart(): void {
    this.worker?.terminate();
    this.worker = null;  // a fresh worker starts on the next call
  }

  cancel(): void {
    for (const p of this.pending.values()) p.reject(new Error('cancelled'));
    this.pending.clear();
    this.restart();
  }
}

/** The engine used by the app. */
export const engine: Engine = new WasmEngine();
