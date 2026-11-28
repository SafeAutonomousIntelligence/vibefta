// A light checker for expressions (FORMAT.md §6): syntax, known functions, referenced names.
// The engine does the real evaluation; the editor only needs to point at mistakes early.

import type { Expr } from './types';

export const FUNCTIONS = new Set([
  'exp', 'log', 'log10', 'sqrt', 'abs', 'min', 'max', 'exponential', 'weibull', 'glm', 'periodic_test',
  'lognormal', 'normal', 'uniform', 'gamma', 'beta',
]);

export interface ExprCheck {
  error?: string;
  /** names referenced (parameters or `t`) */
  names: string[];
}

type Tok = { t: 'num' | 'name' | 'op' | 'end'; v: string; pos: number };

function tokenize(s: string): Tok[] {
  const out: Tok[] = [];
  let i = 0;
  while (i < s.length) {
    const c = s[i];
    if (/\s/.test(c)) { i++; continue; }
    const num = /^(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?/.exec(s.slice(i));
    if (num) { out.push({ t: 'num', v: num[0], pos: i }); i += num[0].length; continue; }
    const name = /^[A-Za-z_][A-Za-z0-9_]*/.exec(s.slice(i));
    if (name) { out.push({ t: 'name', v: name[0], pos: i }); i += name[0].length; continue; }
    if (c === '`') {
      const j = s.indexOf('`', i + 1);
      if (j < 0) throw new Error('unclosed backtick');
      out.push({ t: 'name', v: s.slice(i + 1, j), pos: i });
      i = j + 1;
      continue;
    }
    if ('+-*/^(),='.includes(c)) { out.push({ t: 'op', v: c, pos: i }); i++; continue; }
    throw new Error(`unexpected "${c}"`);
  }
  out.push({ t: 'end', v: '', pos: s.length });
  return out;
}

export function checkExpr(e: Expr): ExprCheck {
  if (typeof e === 'number') return Number.isFinite(e) ? { names: [] } : { error: 'not a finite number', names: [] };
  const names: string[] = [];
  try {
    const toks = tokenize(e);
    let p = 0;
    const peek = () => toks[p];
    const eat = (v: string) => {
      if (peek().v !== v || peek().t !== 'op') throw new Error(`expected "${v}"`);
      p++;
    };
    const primary = (): void => {
      const tk = toks[p++];
      if (tk.t === 'num') return;
      if (tk.t === 'op' && (tk.v === '-' || tk.v === '+')) return power();
      if (tk.t === 'op' && tk.v === '(') { sum(); eat(')'); return; }
      if (tk.t === 'name') {
        if (peek().t === 'op' && peek().v === '(') {
          if (!FUNCTIONS.has(tk.v)) throw new Error(`unknown function "${tk.v}"`);
          p++;
          if (!(peek().t === 'op' && peek().v === ')')) {
            for (;;) {
              if (peek().t === 'name' && toks[p + 1].v === '=' && toks[p + 1].t === 'op') p += 2; // named argument
              sum();
              if (peek().t === 'op' && peek().v === ',') { p++; continue; }
              break;
            }
          }
          eat(')');
          return;
        }
        names.push(tk.v);
        return;
      }
      throw new Error(tk.t === 'end' ? 'unexpected end' : `unexpected "${tk.v}"`);
    };
    const power = (): void => {
      primary();
      while (peek().t === 'op' && peek().v === '^') { p++; primary(); }
    };
    const product = (): void => {
      power();
      while (peek().t === 'op' && (peek().v === '*' || peek().v === '/')) { p++; power(); }
    };
    const sum = (): void => {
      product();
      while (peek().t === 'op' && (peek().v === '+' || peek().v === '-')) { p++; product(); }
    };
    if (e.trim() === '') throw new Error('empty formula');
    sum();
    if (peek().t !== 'end') throw new Error(`unexpected "${peek().v}"`);
  } catch (err) {
    return { error: (err as Error).message, names };
  }
  return { names };
}

/** Parse user input from a text field: a number if it looks like one, else a formula string. */
export function parseExprInput(s: string): Expr | undefined {
  const t = s.trim();
  if (t === '') return undefined;
  if (/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(t)) return Number(t);
  return t;
}

/** Short display text for an expression. */
export function exprText(e: Expr | undefined): string {
  if (e === undefined) return '';
  if (typeof e === 'string') return e;
  if (e === 0) return '0';
  const a = Math.abs(e);
  if (a < 1e-3 || a >= 1e6) {
    const [m, x] = e.toExponential().split('e');
    return `${m.length > 6 ? Number(m).toPrecision(4).replace(/\.?0+$/, '') : m}e${Number(x)}`;
  }
  return String(Number(e.toPrecision(6)));
}
