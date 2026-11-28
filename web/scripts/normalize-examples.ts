// Rewrites public/examples/*.json in the editor's canonical style (run: npm run examples).
// Converted Aralia models get a name and a source note.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { loadModel, saveModel } from '../src/model/io';

const dir = new URL('../public/examples/', import.meta.url);
for (const f of readdirSync(dir).filter((x) => x.endsWith('.json'))) {
  const m = loadModel(readFileSync(new URL(f, dir), 'utf8'));
  const base = f.replace(/\.json$/, '');
  if (!m.name) {
    m.name = `Aralia ${base}`;
    m.description = `Aralia fault tree "${base}" converted from Open-PSA XML with "vibefta convert". ` +
      'Source: Aralia fault tree collection (CC-BY-SA), see tests/models/aralia/SOURCE_README.md.';
  }
  writeFileSync(new URL(f, dir), saveModel(m));
  console.log('normalized', f);
}
