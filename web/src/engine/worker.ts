// Web Worker hosting the WebAssembly engine (built by scripts/build_wasm.sh into ./wasm/).
// Messages: {id, model: string (Risk-MEF JSON), options: object} -> {id, report: string} | {id, error}.
import createFta from './wasm/vibefta.mjs';
import wasmUrl from './wasm/vibefta.wasm?url';

type Request = { id: number; model: string; options: unknown };

const ready = createFta({ locateFile: () => wasmUrl }).then((m) => ({
  analyze: m.cwrap('vibefta_analyze', 'string', ['string', 'string']) as (model: string, options: string) => string,
  version: m.cwrap('vibefta_version', 'string', []) as () => string,
}));

self.onmessage = async (ev: MessageEvent<Request>) => {
  const { id, model, options } = ev.data;
  try {
    const fta = await ready;
    const t0 = performance.now();
    const report = fta.analyze(model, JSON.stringify(options));
    (self as unknown as Worker).postMessage({ id, report, ms: performance.now() - t0, version: fta.version() });
  } catch (e) {
    (self as unknown as Worker).postMessage({ id, error: String((e as Error)?.message ?? e) });
  }
};
