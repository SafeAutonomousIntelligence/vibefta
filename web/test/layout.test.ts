import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { loadModel } from '../src/model/io';
import { layoutModel, NODE_W, overlaps, VNode } from '../src/layout/layout';

const dir = new URL('../public/examples/', import.meta.url);
const files = readdirSync(dir).filter((f) => f.endsWith('.json'));

function anyOverlap(nodes: VNode[]): [VNode, VNode] | null {
  // sweep along x: compare each node with the following ones that are less than a node width away
  const s = [...nodes].sort((a, b) => a.x - b.x);
  for (let i = 0; i < s.length; i++) {
    for (let j = i + 1; j < s.length && s[j].x - s[i].x < NODE_W; j++) if (overlaps(s[i], s[j])) return [s[i], s[j]];
  }
  return null;
}

describe('layout', () => {
  for (const f of files) {
    it(`has no overlapping nodes: ${f}`, () => {
      const m = loadModel(readFileSync(new URL(f, dir), 'utf8'));
      const l = layoutModel(m);
      expect(l.nodes.length).toBeGreaterThan(0);
      expect(anyOverlap(l.nodes)).toBeNull();
      // every gate is expanded exactly once; other drawn copies are transfers
      for (const [id, list] of l.byId) {
        if (m.elements[id]?.kind === 'gate') expect(list.filter((v) => v.kind === 'gate').length, id).toBe(1);
      }
    });
  }

  it('draws shared gates once and transfers elsewhere (first occurrence in depth-first order)', () => {
    const m = loadModel(readFileSync(new URL('cooling.json', dir), 'utf8'));
    const l = layoutModel(m);
    const power = l.byId.get('no_power')!;
    expect(power.map((v) => v.kind).sort()).toEqual(['gate', 'transfer']);
    expect(l.byKey.get('no_cooling/train_a_fails/no_power')!.kind).toBe('gate');
    expect(l.byKey.get('no_cooling/train_b_fails/no_power')!.kind).toBe('transfer');
  });

  it('stacks leaf-only children vertically', () => {
    const m = loadModel(readFileSync(new URL('robot.json', dir), 'utf8'));
    const l = layoutModel(m);
    const g = l.byKey.get('robot_fails/sensing_lost')!;
    expect(g.stacked).toBe(true);
    const ys = g.children.map((c) => c.y);
    expect(new Set(g.children.map((c) => c.x)).size).toBe(1);
    expect(ys[1]).toBeGreaterThan(ys[0]);
  });

  it('collapses subtrees and counts hidden nodes', () => {
    const m = loadModel(readFileSync(new URL('robot.json', dir), 'utf8'));
    const l = layoutModel(m, { power_lost: true });
    const v = l.byKey.get('robot_fails/power_lost')!;
    expect(v.children.length).toBe(0);
    expect(v.hidden).toBe(3); // battery, the nested NOT, maintenance_mode
  });

  it('lays out ~3000 nodes quickly', () => {
    const m = loadModel(readFileSync(new URL('nus9601.json', dir), 'utf8'));
    const t = performance.now();
    const l = layoutModel(m);
    const ms = performance.now() - t;
    expect(l.nodes.length).toBeGreaterThan(2500);
    expect(ms).toBeLessThan(1000);
  });
});
