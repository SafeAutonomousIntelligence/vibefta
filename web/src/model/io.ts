// Load and save Risk-MEF JSON (docs/FORMAT.md).
// The writer follows the engine's style (core/src/io_json.cpp): one element per line,
// a blank line between sections, the same field order.

import { isObj, JObject, JsonError, JValue, parseJson } from './json';
import {
  BasicEvent, CcfGroup, CCF_MODELS, CcfModel, Element, Expr, Gate, GateType, GATE_TYPES, HouseEvent,
  Model, Parameter,
} from './types';

export class LoadError extends Error {
  constructor(public problems: string[]) {
    super(problems.join('\n'));
  }
}

const TOP_KEYS = ['$schema', 'format', 'version', 'name', 'description', 'units', 'missionTime', 'top',
  'parameters', 'basicEvents', 'houseEvents', 'gates', 'ccfGroups'];
const DYNAMIC = ['pand', 'spare', 'fdep', 'seq'];

/** Parse a Risk-MEF JSON text. Throws LoadError with every problem found. */
export function loadModel(text: string): Model {
  let root: JValue;
  try {
    root = parseJson(text);
  } catch (e) {
    throw new LoadError([e instanceof JsonError ? `Not valid JSON — ${e.message}` : String(e)]);
  }
  const errs: string[] = [];
  if (!isObj(root)) throw new LoadError(['The file must contain a JSON object ({ ... }).']);

  for (const k of root.keys()) {
    if (!TOP_KEYS.includes(k)) {
      errs.push(`Unknown top-level section "${k}". This editor reads Risk-MEF JSON 1.0 ` +
        `(sections: ${TOP_KEYS.filter((x) => x !== '$schema').join(', ')}).`);
    }
  }
  if (root.get('format') !== 'risk-mef') {
    errs.push(`"format" must be "risk-mef" (found ${JSON.stringify(toPlain(root.get('format')) ?? null)}).`);
  }
  const version = root.get('version');
  if (typeof version !== 'string' || !version.startsWith('1.')) {
    errs.push(`Unsupported "version" ${JSON.stringify(toPlain(version) ?? null)}; expected "1.0".`);
  }
  if (!root.has('gates')) errs.push('Missing the "gates" section.');

  const m: Model = { elements: {}, order: [] };
  const str = (v: JValue | undefined, where: string): string | undefined => {
    if (v === undefined) return undefined;
    if (typeof v !== 'string') { errs.push(`${where} must be a string.`); return undefined; }
    return v;
  };
  const expr = (v: JValue | undefined, where: string): Expr | undefined => {
    if (v === undefined) return undefined;
    if (typeof v === 'number' || typeof v === 'string') return v;
    errs.push(`${where} must be a number or a formula string.`);
    return undefined;
  };
  const exprList = (v: JValue | undefined, where: string): Expr[] | undefined => {
    if (v === undefined) return undefined;
    if (!Array.isArray(v)) { errs.push(`${where} must be a list.`); return undefined; }
    return v.map((x, i) => expr(x, `${where}[${i}]`) ?? 0);
  };
  const keys = (o: JObject, where: string, allowed: string[]) => {
    for (const k of o.keys()) if (!allowed.includes(k)) errs.push(`${where}: unknown field "${k}".`);
  };
  const add = (e: Element) => {
    const prev = m.elements[e.id];
    if (prev) {
      errs.push(`The name "${e.id}" is used twice (${prev.kind} and ${e.kind}); names must be unique.`);
      return;
    }
    m.elements[e.id] = e;
    if (!(e.kind === 'gate' && e.inline)) m.order.push(e.id);
  };
  const section = (name: string): JObject | undefined => {
    const s = root as JObject;
    const v = s.get(name);
    if (v === undefined) return undefined;
    if (!isObj(v)) { errs.push(`"${name}" must be an object { "name": ... }.`); return undefined; }
    return v;
  };

  m.name = str(root.get('name'), '"name"');
  m.description = str(root.get('description'), '"description"');
  const units = root.get('units');
  if (units !== undefined) {
    if (!isObj(units)) errs.push('"units" must be an object like {"time": "h"}.');
    else {
      keys(units, '"units"', ['time']);
      m.units = { time: str(units.get('time'), '"units.time"') };
    }
  }
  const mt = root.get('missionTime');
  if (mt !== undefined) {
    if (typeof mt !== 'number' || !(mt > 0)) errs.push('"missionTime" must be a positive number.');
    else m.missionTime = mt;
  }
  const top = root.get('top');
  if (top !== undefined) {
    if (typeof top === 'string') m.top = top;
    else if (Array.isArray(top) && top.every((x) => typeof x === 'string')) m.top = top as string[];
    else errs.push('"top" must be a gate name or a list of gate names.');
  }

  // parameters
  for (const [id, v] of section('parameters') ?? []) {
    const where = `Parameter "${id}"`;
    const p: Parameter = { kind: 'param', id, value: 0 };
    if (typeof v === 'number' || typeof v === 'string') p.value = v;
    else if (isObj(v)) {
      keys(v, where, ['value', 'unit', 'uncertainty', 'source', 'label', 'description']);
      if (!v.has('value')) errs.push(`${where}: missing "value".`);
      p.value = expr(v.get('value'), `${where} value`) ?? 0;
      p.unit = str(v.get('unit'), `${where} unit`);
      p.uncertainty = expr(v.get('uncertainty'), `${where} uncertainty`);
      p.source = str(v.get('source'), `${where} source`);
      p.label = str(v.get('label'), `${where} label`);
      p.description = str(v.get('description'), `${where} description`);
    } else errs.push(`${where} must be a number, a formula, or an object with "value".`);
    add(clean(p));
  }

  // basic events
  for (const [id, v] of section('basicEvents') ?? []) {
    const where = `Basic event "${id}"`;
    const b: BasicEvent = { kind: 'basic', id };
    if (typeof v === 'number' || typeof v === 'string') {
      b.probability = v;
      b.shorthand = true;
    } else if (isObj(v)) {
      keys(v, where, ['label', 'description', 'source', 'probability', 'rate', 'repairRate', 'dormancy']);
      b.label = str(v.get('label'), `${where} label`);
      b.description = str(v.get('description'), `${where} description`);
      b.source = str(v.get('source'), `${where} source`);
      b.probability = expr(v.get('probability'), `${where} probability`);
      b.rate = expr(v.get('rate'), `${where} rate`);
      b.repairRate = expr(v.get('repairRate'), `${where} repairRate`);
      const d = v.get('dormancy');
      if (d !== undefined) {
        if (typeof d !== 'number') errs.push(`${where}: "dormancy" must be a number.`);
        else b.dormancy = d;
      }
      if (b.probability !== undefined && b.rate !== undefined) {
        errs.push(`${where} has both "probability" and "rate"; use only one.`);
      }
      if (b.repairRate !== undefined && b.rate === undefined) errs.push(`${where}: "repairRate" requires "rate".`);
    } else errs.push(`${where} must be a number or an object.`);
    add(clean(b));
  }

  // house events
  for (const [id, v] of section('houseEvents') ?? []) {
    const where = `House event "${id}"`;
    const h: HouseEvent = { kind: 'house', id, state: false };
    if (typeof v === 'boolean') h.state = v;
    else if (isObj(v)) {
      keys(v, where, ['state', 'label']);
      const s = v.get('state');
      if (typeof s !== 'boolean') errs.push(`${where} needs "state": true or false.`);
      else h.state = s;
      h.label = str(v.get('label'), `${where} label`);
    } else errs.push(`${where} must be true, false or {"state": ...}.`);
    add(clean(h));
  }

  // gates (nested inline gates get ids "<parent>#n", exactly as the engine names them)
  const readGate = (id: string, v: JValue, inline: boolean): string => {
    const where = inline ? `Nested gate in "${id.split('#')[0]}"` : `Gate "${id}"`;
    const g: Gate = { kind: 'gate', id, type: 'or', inputs: [] };
    if (inline) g.inline = true;
    if (!isObj(v)) {
      errs.push(`${where} must be an object like {"or": [...]}.`);
      add(g);
      return id;
    }
    let ops = 0;
    let args: JValue | undefined;
    for (const [k, x] of v) {
      if (k === 'label') { g.label = str(x, `${where} label`); continue; }
      if (k === 'of') continue;
      if (DYNAMIC.includes(k)) {
        errs.push(`${where}: dynamic gate "${k}" is reserved for a later version and not supported yet.`);
        continue;
      }
      if (!GATE_TYPES.includes(k as GateType)) { errs.push(`${where}: unknown operator or field "${k}".`); continue; }
      ops++;
      g.type = k as GateType;
      if (k === 'atleast') {
        if (typeof x !== 'number' || !Number.isInteger(x)) errs.push(`${where}: "atleast" must be an integer; inputs go in "of".`);
        else g.k = x;
        args = v.get('of');
        if (args === undefined) errs.push(`${where}: "atleast" needs "of": [...].`);
      } else args = x;
    }
    if (v.has('of') && g.type !== 'atleast') errs.push(`${where}: "of" is only used with "atleast".`);
    if (ops !== 1) errs.push(`${where} must have exactly one operator (or, and, atleast, not, xor, nand, nor, iff).`);
    add(g); // parent first, so file order is kept
    let nested = 0;
    const input = (x: JValue) => {
      if (typeof x === 'string') g.inputs.push(x);
      else if (isObj(x)) g.inputs.push(readGate(`${id}#${++nested}`, x, true));
      else errs.push(`${where}: inputs must be names or nested gates.`);
    };
    if (Array.isArray(args)) args.forEach(input);
    else if (args !== undefined) input(args);
    clean(g);
    return id;
  };
  for (const [id, v] of section('gates') ?? []) readGate(id, v, false);

  // CCF groups
  for (const [id, v] of section('ccfGroups') ?? []) {
    const where = `CCF group "${id}"`;
    const c: CcfGroup = { kind: 'ccf', id, model: 'beta-factor', members: [] };
    if (!isObj(v)) { errs.push(`${where} must be an object.`); continue; }
    keys(v, where, ['model', 'members', 'rate', 'probability', 'beta', 'factors', 'alpha', 'phi', 'testing', 'label']);
    const model = v.get('model');
    if (typeof model !== 'string' || !CCF_MODELS.includes(model as CcfModel)) {
      errs.push(`${where}: "model" must be one of ${CCF_MODELS.join(', ')}.`);
    } else c.model = model as CcfModel;
    const mem = v.get('members');
    if (!Array.isArray(mem) || !mem.every((x) => typeof x === 'string')) errs.push(`${where}: "members" must be a list of basic event names.`);
    else c.members = mem as string[];
    c.rate = expr(v.get('rate'), `${where} rate`);
    c.probability = expr(v.get('probability'), `${where} probability`);
    c.beta = expr(v.get('beta'), `${where} beta`);
    c.factors = exprList(v.get('factors'), `${where} factors`);
    c.alpha = exprList(v.get('alpha'), `${where} alpha`);
    c.phi = exprList(v.get('phi'), `${where} phi`);
    c.testing = str(v.get('testing'), `${where} testing`);
    c.label = str(v.get('label'), `${where} label`);
    add(clean(c));
  }

  if (errs.length) throw new LoadError(errs);
  return m;
}

/** Remove undefined fields so objects stay small and comparable. */
function clean<T extends object>(o: T): T {
  for (const k of Object.keys(o) as (keyof T)[]) if (o[k] === undefined) delete o[k];
  return o;
}

function toPlain(v: JValue | undefined): unknown {
  if (isObj(v)) return Object.fromEntries([...v].map(([k, x]) => [k, toPlain(x)]));
  if (Array.isArray(v)) return v.map(toPlain);
  return v;
}

// ---------------------------------------------------------------- writing

/** Shortest round-trip number: exponent form below 1e-3 ("5e-6", "1e-4"), plain integers below 1e15. */
export function fmtNum(v: number): string {
  if (!Number.isFinite(v)) return 'null';
  if (v === 0) return '0';
  if (Number.isInteger(v) && Math.abs(v) < 1e15) return String(v);
  const [mant, expS] = v.toExponential().split('e');
  const exp = Number(expS);
  if (exp < -3 || exp >= 15) return `${mant}e${exp}`;
  return String(v); // JS prints fixed notation in this range, shortest round-trip
}

const q = (s: string) => JSON.stringify(s);
const ex = (e: Expr) => (typeof e === 'number' ? fmtNum(e) : q(e));
const exList = (l: Expr[]) => `[${l.map(ex).join(', ')}]`;

function gateFormula(m: Model, g: Gate): string {
  const input = (id: string): string => {
    const e = m.elements[id];
    return e && e.kind === 'gate' && e.inline ? gateFormula(m, e) : q(id);
  };
  let s = '{';
  if (g.label) s += `"label": ${q(g.label)}, `;
  if (g.type === 'atleast') return `${s}"atleast": ${g.k ?? 1}, "of": [${g.inputs.map(input).join(', ')}]}`;
  if (g.type === 'not' && g.inputs.length === 1) return `${s}"not": ${input(g.inputs[0])}}`;
  return `${s}${q(g.type)}: [${g.inputs.map(input).join(', ')}]}`;
}

function elementJson(m: Model, e: Element): string {
  switch (e.kind) {
    case 'param': {
      if (e.unit === undefined && e.uncertainty === undefined && e.source === undefined && !e.label && !e.description) {
        return ex(e.value);
      }
      const f: string[] = [];
      if (e.label) f.push(`"label": ${q(e.label)}`);
      f.push(`"value": ${ex(e.value)}`);
      if (e.unit !== undefined) f.push(`"unit": ${q(e.unit)}`);
      if (e.uncertainty !== undefined) f.push(`"uncertainty": ${ex(e.uncertainty)}`);
      if (e.source !== undefined) f.push(`"source": ${q(e.source)}`);
      if (e.description) f.push(`"description": ${q(e.description)}`);
      return `{${f.join(', ')}}`;
    }
    case 'basic': {
      const onlyP = e.probability !== undefined && e.rate === undefined && e.repairRate === undefined &&
        !e.label && !e.description && !e.source && e.dormancy === undefined;
      if (e.shorthand && onlyP) return ex(e.probability!);
      const f: string[] = [];
      if (e.label) f.push(`"label": ${q(e.label)}`);
      if (e.description) f.push(`"description": ${q(e.description)}`);
      if (e.probability !== undefined) f.push(`"probability": ${ex(e.probability)}`);
      if (e.rate !== undefined) f.push(`"rate": ${ex(e.rate)}`);
      if (e.repairRate !== undefined) f.push(`"repairRate": ${ex(e.repairRate)}`);
      if (e.dormancy !== undefined) f.push(`"dormancy": ${fmtNum(e.dormancy)}`);
      if (e.source) f.push(`"source": ${q(e.source)}`);
      return `{${f.join(', ')}}`;
    }
    case 'house':
      return e.label ? `{"label": ${q(e.label)}, "state": ${e.state}}` : String(e.state);
    case 'gate':
      return gateFormula(m, e);
    case 'ccf': {
      let s = '{';
      if (e.label) s += `"label": ${q(e.label)}, `;
      s += `"model": ${q(e.model)}, "members": [${e.members.map(q).join(', ')}]`;
      if (e.rate !== undefined) s += `, "rate": ${ex(e.rate)}`;
      if (e.probability !== undefined) s += `, "probability": ${ex(e.probability)}`;
      if (e.beta !== undefined) s += `, "beta": ${ex(e.beta)}`;
      if (e.factors) s += `, "factors": ${exList(e.factors)}`;
      if (e.alpha) s += `, "alpha": ${exList(e.alpha)}`;
      if (e.phi) s += `, "phi": ${exList(e.phi)}`;
      if (e.testing) s += `, "testing": ${q(e.testing)}`;
      return s + '}';
    }
  }
}

const SECTIONS: [Element['kind'], string][] = [
  ['param', 'parameters'], ['basic', 'basicEvents'], ['house', 'houseEvents'], ['gate', 'gates'], ['ccf', 'ccfGroups'],
];

/** Serialize a model to Risk-MEF JSON text (ends with a newline). */
export function saveModel(m: Model): string {
  let s = '{\n  "format": "risk-mef",\n  "version": "1.0"';
  if (m.name) s += `,\n  "name": ${q(m.name)}`;
  if (m.description) s += `,\n  "description": ${q(m.description)}`;
  s += `,\n  "units": {"time": ${q(m.units?.time ?? "h")}}`;
  if (m.missionTime !== undefined) s += `,\n  "missionTime": ${fmtNum(m.missionTime)}`;
  if (typeof m.top === 'string') s += `,\n  "top": ${q(m.top)}`;
  else if (Array.isArray(m.top)) s += `,\n  "top": [${m.top.map(q).join(', ')}]`;
  for (const [kind, name] of SECTIONS) {
    const ids = m.order.filter((id) => m.elements[id]?.kind === kind);
    if (!ids.length && kind !== 'gate') continue;
    s += `,\n\n  ${q(name)}: {`;
    s += ids.map((id) => `\n    ${q(id)}: ${elementJson(m, m.elements[id])}`).join(',');
    s += ids.length ? '\n  }' : '}';
  }
  return s + '\n}\n';
}
