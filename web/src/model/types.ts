// The editor's in-memory model: a normalized store of Risk-MEF JSON (docs/FORMAT.md).
// All ids share one namespace (FORMAT.md §2), so every element lives in one map.

/** An expression: a JSON number or a formula string (FORMAT.md §6). */
export type Expr = number | string;

export type GateType = 'or' | 'and' | 'atleast' | 'not' | 'xor' | 'nand' | 'nor' | 'iff';
export const GATE_TYPES: GateType[] = ['or', 'and', 'atleast', 'not', 'xor', 'nand', 'nor', 'iff'];

export interface Gate {
  kind: 'gate';
  id: string;
  type: GateType;
  /** k for 'atleast' gates */
  k?: number;
  /** ids of inputs (gates, basic events, house events). Inline gates have generated ids. */
  inputs: string[];
  label?: string;
  /** an anonymous gate written inline in its (single) parent; its id is "<parent>#n" as in the engine */
  inline?: boolean;
}

export interface BasicEvent {
  kind: 'basic';
  id: string;
  label?: string;
  description?: string;
  source?: string;
  probability?: Expr;
  rate?: Expr;
  repairRate?: Expr;
  /** Galileo-style dormancy factor (engine extension), default 1 */
  dormancy?: number;
  /** written as a bare number (`"e1": 1e-4`) — FORMAT.md §3 shorthand */
  shorthand?: boolean;
}

export interface HouseEvent {
  kind: 'house';
  id: string;
  state: boolean;
  label?: string;
}

export interface Parameter {
  kind: 'param';
  id: string;
  value: Expr;
  unit?: string;
  uncertainty?: Expr;
  source?: string;
  label?: string;
  description?: string;
}

export type CcfModel = 'beta-factor' | 'MGL' | 'alpha-factor' | 'phi-factor';
export const CCF_MODELS: CcfModel[] = ['beta-factor', 'MGL', 'alpha-factor', 'phi-factor'];

export interface CcfGroup {
  kind: 'ccf';
  id: string;
  model: CcfModel;
  members: string[];
  rate?: Expr;
  probability?: Expr;
  beta?: Expr;
  factors?: Expr[];
  alpha?: Expr[];
  phi?: Expr[];
  testing?: string;
  label?: string;
}

export type Element = Gate | BasicEvent | HouseEvent | Parameter | CcfGroup;
export type ElementKind = Element['kind'];

export interface Model {
  name?: string;
  description?: string;
  units?: { time?: string };
  missionTime?: number;
  /** as written in the file: a gate id, a list of ids, or undefined (default tops) */
  top?: string | string[];
  /** every element, keyed by id */
  elements: Record<string, Element>;
  /** file order of (non-inline) elements; used for stable saving */
  order: string[];
}

export const emptyModel = (): Model => ({ elements: {}, order: [] });

export const KIND_LABEL: Record<ElementKind, string> = {
  gate: 'Gate',
  basic: 'Basic event',
  house: 'House event',
  param: 'Parameter',
  ccf: 'CCF group',
};

export const GATE_LABEL: Record<GateType, string> = {
  or: 'OR',
  and: 'AND',
  atleast: 'k-out-of-n',
  not: 'NOT',
  xor: 'XOR',
  nand: 'NAND',
  nor: 'NOR',
  iff: 'IFF',
};

/** Valid id characters (FORMAT.md §2). */
export const ID_RE = /^[A-Za-z0-9_.-]+$/;
