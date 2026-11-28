// Small form controls: text fields that commit on Enter/blur (Esc reverts).

import { useEffect, useState } from 'react';
import { checkExpr, parseExprInput } from '../model/expr';
import type { Expr, Model } from '../model/types';
import { useEditor } from '../store';
import { fmtNum } from '../model/io';

/** Text of an expression for an input field (numbers in their saved form, e.g. 5e-6). */
export const exprInput = (e: Expr | undefined): string => (e === undefined ? '' : typeof e === 'number' ? fmtNum(e) : e);

interface FieldProps {
  label?: string;
  value: string;
  onCommit: (v: string) => string | void;
  mono?: boolean;
  placeholder?: string;
  multiline?: boolean;
  list?: string;
  hint?: React.ReactNode;
  check?: (v: string) => string | undefined;
  type?: string;
}

export function Field(p: FieldProps) {
  const [draft, setDraft] = useState(p.value);
  const [error, setError] = useState<string | undefined>();
  useEffect(() => { setDraft(p.value); setError(undefined); }, [p.value]);
  const commit = () => {
    if (draft === p.value) return;
    const err = p.onCommit(draft);
    if (err) setError(err);
  };
  const live = p.check?.(draft);
  const common = {
    value: draft,
    placeholder: p.placeholder,
    spellCheck: false,
    className: `${p.mono ? 'mono' : ''}${error || live ? ' invalid' : ''}`,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => { setDraft(e.target.value); setError(undefined); },
    onBlur: commit,
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' && (!p.multiline || e.metaKey || e.ctrlKey)) { e.preventDefault(); commit(); }
      if (e.key === 'Escape') { setDraft(p.value); setError(undefined); (e.target as HTMLElement).blur(); }
    },
  };
  return (
    <label className="field">
      {p.label && <span className="field-label">{p.label}</span>}
      {p.multiline ? <textarea rows={3} {...common} /> : <input type={p.type ?? 'text'} list={p.list} {...common} />}
      {(error || live) ? <span className="field-msg error">{error || live}</span> : p.hint ? <span className="field-msg">{p.hint}</span> : null}
    </label>
  );
}

export function exprProblem(m: Model, s: string): string | undefined {
  const e = parseExprInput(s);
  if (e === undefined) return undefined;
  const c = checkExpr(e);
  if (c.error) return c.error;
  const bad = c.names.filter((n) => n !== 't' && m.elements[n]?.kind !== 'param');
  if (bad.length) return `unknown parameter ${bad.map((b) => `"${b}"`).join(', ')}`;
  return undefined;
}

export function ExprField({ label, value, onCommit, placeholder, hint }: {
  label: string; value: Expr | undefined; onCommit: (e: Expr | undefined) => void; placeholder?: string; hint?: React.ReactNode;
}) {
  const model = useEditor((s) => s.model);
  return (
    <Field
      label={label}
      mono
      value={exprInput(value)}
      placeholder={placeholder ?? 'number, parameter or formula'}
      list="param-list"
      check={(s) => exprProblem(model, s)}
      hint={hint}
      onCommit={(s) => onCommit(parseExprInput(s))}
    />
  );
}

/** <datalist> of parameter names, used by expression fields. */
export function ParamList() {
  const model = useEditor((s) => s.model);
  return (
    <datalist id="param-list">
      {model.order.filter((id) => model.elements[id]?.kind === 'param').map((id) => <option key={id} value={id} />)}
    </datalist>
  );
}

export function Segmented<T extends string>({ value, options, onChange }: {
  value: T; options: { value: T; label: React.ReactNode; title?: string }[]; onChange: (v: T) => void;
}) {
  return (
    <div className="segmented" role="radiogroup">
      {options.map((o) => (
        <button key={o.value} role="radio" aria-checked={o.value === value} className={o.value === value ? 'on' : ''}
          title={o.title} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}
