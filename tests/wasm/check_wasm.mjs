// Compares the WebAssembly engine with the native CLI on JSON models: identical reports
// (bit-identical numbers), apart from timing fields. The native reports are produced first (any
// platform, e.g. in Docker) by tests/wasm/check_wasm.sh. Usage: node check_wasm.mjs <native-dir> <model.json>...
import createFta from '../../build/wasm/vibefta-node.mjs';
import { readFileSync } from 'node:fs';
import { basename } from 'node:path';

const [dir, ...models] = process.argv.slice(2);
const mod = await createFta();
const analyze = mod.cwrap('vibefta_analyze', 'string', ['string', 'string']);
const strip = (s) => { const j = JSON.parse(s); delete j.timingMs; delete j.stats; return j; };
let bad = 0;
for (const m of models) {
  const opts = { tasks: ['probability', 'importance', 'mcs', 'gates', 'curve'], topK: 20, curve: [0, 1, 11] };
  const w = strip(analyze(readFileSync(m, 'utf8'), JSON.stringify(opts)));
  const n = strip(readFileSync(`${dir}/${basename(m)}`, 'utf8'));
  const same = JSON.stringify(w) === JSON.stringify(n);
  if (!same) bad++;
  console.log(`${same ? 'same' : 'DIFF'}  ${m}  P=${w.results[0]?.probability?.value}`);
}
process.exit(bad ? 1 : 0);
