import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { fmtNum, loadModel, LoadError, saveModel } from '../src/model/io';
import { addChild, deleteElement, patch, removeInput, renameId, setGateType } from '../src/model/ops';
import { validate } from '../src/model/validate';
import { checkExpr } from '../src/model/expr';
import { useEditor } from '../src/store';
import type { Gate } from '../src/model/types';

const dir = new URL('../public/examples/', import.meta.url);
const files = readdirSync(dir).filter((f) => f.endsWith('.json'));
const read = (f: string) => readFileSync(new URL(f, dir), 'utf8');

const robot = () => loadModel(read('robot.json'));

describe('load/save', () => {
  it('has examples', () => expect(files.length).toBeGreaterThanOrEqual(6));
  for (const f of files) {
    it(`round-trips ${f} byte for byte`, () => {
      const text = read(f);
      expect(saveModel(loadModel(text))).toBe(text);
    });
  }

  it('reads the FORMAT.md robot example', () => {
    const m = robot();
    expect(m.missionTime).toBe(1000);
    expect(m.top).toBe('robot_fails');
    const pl = m.elements['power_lost'] as Gate;
    expect(pl.inputs).toEqual(['battery', 'power_lost#1']);
    expect(m.elements['power_lost#1']).toMatchObject({ kind: 'gate', type: 'not', inline: true, inputs: ['maintenance_mode'] });
    expect(m.elements['sensing_lost']).toMatchObject({ type: 'atleast', k: 2 });
    expect(m.elements['lambda_sensor']).toMatchObject({ kind: 'param', value: 2e-5, unit: '1/h' });
  });

  it('keeps the number shorthand and integer-like ids in order', () => {
    const text = '{"format": "risk-mef", "version": "1.0", "basicEvents": {"z": 1e-4, "2": 0.5, "1": {"rate": 1e-6}}, ' +
      '"gates": {"g": {"or": ["z", "2", "1"]}}}';
    const out = saveModel(loadModel(text));
    expect(out).toContain('"z": 1e-4,\n    "2": 0.5,\n    "1": {"rate": 1e-6}');
    expect(saveModel(loadModel(out))).toBe(out);
  });

  it('refuses unknown top-level keys, duplicates and dynamic gates with clear errors', () => {
    const bad = (s: string) => {
      try { loadModel(s); } catch (e) { return (e as LoadError).problems.join('\n'); }
      return '';
    };
    expect(bad('{"format": "risk-mef", "version": "1.0", "gates": {}, "eventTrees": {}}')).toMatch(/Unknown top-level section "eventTrees"/);
    expect(bad('{"format": "risk-mef", "version": "1.0", "gates": {"a": {"or": []}, "a": {"or": []}}}')).toMatch(/duplicate key "a"/);
    expect(bad('{"format": "risk-mef", "version": "1.0", "basicEvents": {"a": 1}, "gates": {"a": {"or": []}}}')).toMatch(/used twice/);
    expect(bad('{"format": "risk-mef", "version": "1.0", "gates": {"a": {"pand": ["x"]}}}')).toMatch(/dynamic gate "pand"/);
    expect(bad('{"format": "risk-mef", "version": "1.0", "gates": {"a": {"or": ["x"], "colour": 1}}}')).toMatch(/unknown operator or field "colour"/);
    expect(bad('{"format": "risk-mef",\n "version": "1.0", "gates": {,}}')).toMatch(/line 2/);
  });

  it('formats numbers readably', () => {
    expect(fmtNum(5e-6)).toBe('5e-6');
    expect(fmtNum(0.01)).toBe('0.01');
    expect(fmtNum(1000)).toBe('1000');
    expect(fmtNum(1.5e-12)).toBe('1.5e-12');
    expect(fmtNum(0.125)).toBe('0.125');
  });
});

describe('operations', () => {
  it('adds, renames and deletes with references kept consistent', () => {
    let m = robot();
    const r = addChild(m, 'drive_fails', { kind: 'basic' });
    m = r.model;
    expect((m.elements['drive_fails'] as Gate).inputs).toContain(r.id);
    m = renameId(m, 'lambda_motor', 'lam-motor');
    expect(m.elements['motor_left']).toMatchObject({ rate: '`lam-motor`' });
    m = renameId(m, 'sensor_1', 's1');
    expect((m.elements['sensing_lost'] as Gate).inputs[0]).toBe('s1');
    expect(m.elements['sensors_ccf']).toMatchObject({ members: ['s1', 'sensor_2', 'sensor_3'] });
    m = renameId(m, 'power_lost', 'pwr');
    expect((m.elements['pwr'] as Gate).inputs).toEqual(['battery', 'pwr#1']);
    expect(saveModel(m)).toContain('"pwr": {"and": ["battery", {"not": "maintenance_mode"}]}');
    m = deleteElement(m, 'pwr');
    expect(m.elements['battery']).toBeUndefined(); // orphaned and not a CCF member
    expect(m.elements['pwr#1']).toBeUndefined();
    expect(m.elements['maintenance_mode']).toBeUndefined();
    m = removeInput(m, 'sensing_lost', 0);
    expect(m.elements['s1']).toBeDefined(); // kept: CCF member
  });

  it('naming an inline gate makes it a named gate', () => {
    const m = renameId(robot(), 'power_lost#1', 'not_maint');
    expect(saveModel(m)).toContain('"power_lost": {"and": ["battery", "not_maint"]}');
    expect(saveModel(m)).toContain('"not_maint": {"not": "maintenance_mode"}');
  });

  it('undo and redo restore exact models; typing coalesces', () => {
    const s = useEditor.getState();
    s.load(robot(), 'robot.json');
    const m0 = useEditor.getState().model;
    s.run('Set label', (m) => patch(m, 'battery', { label: 'B' }), 'label:battery');
    s.run('Set label', (m) => patch(m, 'battery', { label: 'Ba' }), 'label:battery');
    s.run('Change gate', (m) => setGateType(m, 'drive_fails', 'and'));
    expect(useEditor.getState().past.length).toBe(2);
    const m2 = useEditor.getState().model;
    s.undo();
    expect((useEditor.getState().model.elements['drive_fails'] as Gate).type).toBe('or');
    s.undo();
    expect(useEditor.getState().model).toBe(m0);
    s.redo();
    s.redo();
    expect(useEditor.getState().model).toBe(m2);
    expect(useEditor.getState().dirty).toBe(true);
  });
});

describe('validation', () => {
  it('the hand-written examples are clean', () => {
    for (const f of ['robot.json', 'pressure_tank.json', 'sensors_2oo3.json', 'cooling.json']) {
      const errs = validate(loadModel(read(f))).filter((p) => p.severity !== 'info');
      expect(errs, f).toEqual([]);
    }
  });

  it('finds undefined names, cycles, k range and missing quantification', () => {
    let m = robot();
    m = patch(m, 'drive_fails', { inputs: ['motor_left', 'nowhere', 'robot_fails'] });
    m = patch(m, 'sensing_lost', { k: 4 });
    m = patch(m, 'software', { probability: undefined });
    m = patch(m, 'battery', { rate: 'lambda_x * 2' });
    const msgs = validate(m).map((p) => `${p.severity}:${p.id}:${p.message}`);
    expect(msgs.some((x) => x.startsWith('error:drive_fails') && x.includes('"nowhere" is not defined'))).toBe(true);
    expect(msgs.some((x) => x.includes('part of a cycle'))).toBe(true);
    expect(msgs.some((x) => x.startsWith('error:sensing_lost') && x.includes('k = 4'))).toBe(true);
    expect(msgs.some((x) => x.startsWith('warning:software') && x.includes('not quantified'))).toBe(true);
    expect(msgs.some((x) => x.includes('unknown parameter "lambda_x"'))).toBe(true);
  });

  it('checks formulas', () => {
    expect(checkExpr('lognormal(mean=2e-5, ef=3)').error).toBeUndefined();
    expect(checkExpr('`pump-a.rate` * 2 + exp(-t)').names).toEqual(['pump-a.rate', 't']);
    expect(checkExpr('2 *').error).toBeDefined();
    expect(checkExpr('foo(1)').error).toMatch(/unknown function/);
  });
});
