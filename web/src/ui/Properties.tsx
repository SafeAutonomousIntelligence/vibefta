// Right panel: properties of the selected element, or of the model when nothing is selected.

import { useMemo, useState } from 'react';
import { getCcf, getLayout, getParents, getProblems } from '../derived';
import { addInputRef, checkNewId, moveInput, patch, patchModel, removeInput, renameId, setGateType } from '../model/ops';
import type { BasicEvent, CcfGroup, CcfModel, Element, Gate, GateType, HouseEvent, Model, Parameter } from '../model/types';
import { CCF_MODELS, GATE_LABEL, GATE_TYPES, KIND_LABEL } from '../model/types';
import { exprText, parseExprInput } from '../model/expr';
import { useEditor } from '../store';
import { focusElement } from '../commands';
import { ExprField, Field, ParamList, Segmented, exprProblem } from './fields';
import { GateShape, MiniIcon } from './symbols';
import { topIds } from '../model/graph';

const run = (label: string, fn: (m: Model) => Model, co?: string) => useEditor.getState().run(label, fn, co);

function IdField({ el }: { el: Element }) {
  const model = useEditor((s) => s.model);
  const inline = el.kind === 'gate' && el.inline;
  return (
    <Field
      label={inline ? 'Name (give a name to make it a named gate)' : 'Name (id)'}
      mono
      value={inline ? '' : el.id}
      placeholder={inline ? 'nested gate — no name' : ''}
      check={(v) => (v === el.id || (inline && v === '') ? undefined : checkNewId(model, v, el.id))}
      onCommit={(v) => {
        const to = v.trim();
        if (inline && !to) return;
        const err = checkNewId(useEditor.getState().model, to, el.id);
        if (err) return err;
        if (run(`Rename ${el.id} → ${to}`, (m) => renameId(m, el.id, to))) useEditor.getState().select({ id: to });
      }}
    />
  );
}

function LabelField({ el }: { el: Element & { label?: string } }) {
  return (
    <Field label="Label" value={el.label ?? ''} placeholder="A short description shown on the tree"
      onCommit={(v) => { run('Edit label', (m) => patch(m, el.id, { label: v.trim() || undefined })); }} />
  );
}

function UsedBy({ id }: { id: string }) {
  const model = useEditor((s) => s.model);
  const parents = getParents(model, null)[id] ?? [];
  const ccf = getCcf(model, null)[id] ?? [];
  if (!parents.length && !ccf.length) return <div className="muted small">Not used by any gate.</div>;
  return (
    <div className="chips">
      {[...new Set(parents)].map((p) => {
        const e = model.elements[p] as Gate;
        const shown = e.inline ? p.split('#')[0] : p;
        return <button key={p} className="chip" onClick={() => focusElement(e.inline ? shown : p)}><MiniIcon kind="gate" type={e.type} /> {shown}{e.inline ? ` (nested ${e.type})` : ''}</button>;
      })}
      {ccf.map((g) => <button key={g} className="chip" onClick={() => focusElement(g)}><MiniIcon kind="ccf" /> {g}</button>)}
    </div>
  );
}

function ProblemsOf({ id }: { id: string }) {
  const model = useEditor((s) => s.model);
  const list = getProblems(model, null).list.filter((p) => p.id === id);
  if (!list.length) return null;
  return (
    <div className="prop-problems">
      {list.map((p, i) => <div key={i} className={`problem ${p.severity}`}><span className={`dot ${p.severity}`} />{p.message}</div>)}
    </div>
  );
}

function GateProps({ g }: { g: Gate }) {
  const model = useEditor((s) => s.model);
  const collapsed = useEditor((s) => s.collapsed);
  const [ref, setRef] = useState('');
  const candidates = useMemo(
    () => model.order.filter((id) => { const k = model.elements[id]?.kind; return id !== g.id && (k === 'gate' || k === 'basic' || k === 'house'); }),
    [model, g.id]);
  const addRef = () => {
    const id = ref.trim();
    if (!id) return;
    const e = model.elements[id];
    if (!e) { useEditor.getState().notify(`"${id}" is not defined. Create it with B / H / O… on the canvas, or in a table.`, 'error'); return; }
    run(`Add input ${id}`, (m) => addInputRef(m, g.id, id));
    setRef('');
  };
  return (
    <>
      <div className="section-title">Gate type</div>
      <div className="gate-types">
        {GATE_TYPES.map((t: GateType) => (
          <button key={t} className={`gate-type${g.type === t ? ' on' : ''}`} title={GATE_LABEL[t]}
            onClick={() => run(`Change gate to ${t.toUpperCase()}`, (m) => setGateType(m, g.id, t))}>
            <svg width="30" height="30" viewBox="-22 -8 44 52"><GateShape type={t} k={t === 'atleast' ? g.k ?? 2 : undefined} n={t === 'atleast' ? g.inputs.length : undefined} /></svg>
            <span>{t === 'atleast' ? 'k/n' : t.toUpperCase()}</span>
          </button>
        ))}
      </div>
      {g.type === 'atleast' && (
        <Field label={`k — at least k of ${g.inputs.length} inputs`} type="number" value={String(g.k ?? '')}
          check={(v) => (Number.isInteger(Number(v)) && Number(v) >= 1 && Number(v) <= g.inputs.length ? undefined : `between 1 and ${g.inputs.length}`)}
          onCommit={(v) => { run('Set k', (m) => patch(m, g.id, { k: Math.round(Number(v)) })); }} />
      )}
      <div className="section-title">Inputs <span className="muted">({g.inputs.length})</span></div>
      <div className="inputs">
        {g.inputs.map((id, i) => {
          const e = model.elements[id];
          const nested = e?.kind === 'gate' && e.inline;
          return (
            <div key={i} className="input-row">
              <button className="input-main" onClick={() => focusElement(nested ? g.id : id)} title={e && 'label' in e ? e.label : id}>
                <MiniIcon kind={e?.kind ?? 'transfer'} type={(e as Gate | undefined)?.type} />
                <span className="mono">{nested ? `nested ${(e as Gate).type.toUpperCase()}` : id}</span>
                <span className="muted ellipsis">{e && 'label' in e ? e.label : !e ? 'undefined' : ''}</span>
              </button>
              <button className="icon-btn tiny" title="Move up" disabled={i === 0} onClick={() => run('Reorder inputs', (m) => moveInput(m, g.id, i, i - 1))}>↑</button>
              <button className="icon-btn tiny" title="Move down" disabled={i === g.inputs.length - 1} onClick={() => run('Reorder inputs', (m) => moveInput(m, g.id, i, i + 1))}>↓</button>
              <button className="icon-btn tiny danger" title="Remove this input" onClick={() => run(`Remove input ${id}`, (m) => removeInput(m, g.id, i))}>×</button>
            </div>
          );
        })}
        <div className="input-add">
          <input className="mono" list="ref-list" placeholder="Add an existing event or gate…" value={ref}
            onChange={(e) => setRef(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') addRef(); }} />
          <datalist id="ref-list">{candidates.slice(0, 2000).map((id) => <option key={id} value={id} />)}</datalist>
          <button className="btn small" onClick={addRef}>Add</button>
        </div>
        <div className="muted small">On the canvas: <kbd>O</kbd> <kbd>A</kbd> <kbd>K</kbd> <kbd>X</kbd> <kbd>N</kbd> add gates, <kbd>B</kbd> a basic event, <kbd>H</kbd> a house event.</div>
      </div>
      {!g.inline && (
        <label className="check">
          <input type="checkbox" checked={!!collapsed[g.id]} onChange={() => useEditor.getState().toggleCollapsed(g.id)} />
          Collapse this subtree on the canvas
        </label>
      )}
    </>
  );
}

type QMode = 'none' | 'probability' | 'rate' | 'repair';

function BasicProps({ b }: { b: BasicEvent }) {
  const model = useEditor((s) => s.model);
  const ccf = getCcf(model, null)[b.id];
  const mode: QMode = b.probability !== undefined ? 'probability' : b.rate !== undefined ? (b.repairRate !== undefined ? 'repair' : 'rate') : 'none';
  const setMode = (to: QMode) => {
    if (to === mode) return;
    const keep = b.probability ?? b.rate;
    const fields: Partial<BasicEvent> = { probability: undefined, rate: undefined, repairRate: undefined };
    if (to === 'probability') fields.probability = typeof keep === 'number' && keep <= 1 ? keep : 1e-3;
    if (to === 'rate' || to === 'repair') fields.rate = b.rate ?? 1e-5;
    if (to === 'repair') fields.repairRate = b.repairRate ?? 0.1;
    run('Change quantification', (m) => patch(m, b.id, fields));
  };
  const unit = model.units?.time ?? 'h';
  return (
    <>
      <div className="section-title">Quantification</div>
      {ccf ? (
        <div className="note">Member of CCF group <button className="link" onClick={() => focusElement(ccf[0])}>{ccf[0]}</button>; the group sets its probability.</div>
      ) : null}
      <Segmented<QMode>
        value={mode}
        onChange={setMode}
        options={[
          { value: 'none', label: 'None', title: 'Not quantified (cut sets only, or a CCF member)' },
          { value: 'probability', label: 'Probability', title: 'Fixed probability or a formula of t' },
          { value: 'rate', label: 'Rate', title: 'Exponential, non-repairable' },
          { value: 'repair', label: 'Rate + repair', title: 'Exponential, repairable' },
        ]}
      />
      {mode === 'probability' && (
        <ExprField label="Probability" value={b.probability} hint={<>e.g. <code>1e-4</code>, <code>weibull(scale=2e4, shape=1.5)</code></>}
          onCommit={(e) => run('Set probability', (m) => patch(m, b.id, { probability: e }))} />
      )}
      {(mode === 'rate' || mode === 'repair') && (
        <ExprField label={`Failure rate λ (1/${unit})`} value={b.rate} onCommit={(e) => run('Set rate', (m) => patch(m, b.id, { rate: e }))} />
      )}
      {mode === 'repair' && (
        <ExprField label={`Repair rate μ (1/${unit})`} value={b.repairRate} onCommit={(e) => run('Set repair rate', (m) => patch(m, b.id, { repairRate: e }))} />
      )}
      <Field label="Description" multiline value={b.description ?? ''} onCommit={(v) => { run('Edit description', (m) => patch(m, b.id, { description: v || undefined })); }} />
      <Field label="Source" value={b.source ?? ''} placeholder="Data source, e.g. a handbook table" onCommit={(v) => { run('Edit source', (m) => patch(m, b.id, { source: v || undefined })); }} />
    </>
  );
}

function HouseProps({ h }: { h: HouseEvent }) {
  return (
    <>
      <div className="section-title">State</div>
      <Segmented<'true' | 'false'> value={h.state ? 'true' : 'false'}
        options={[{ value: 'false', label: 'FALSE (off)' }, { value: 'true', label: 'TRUE (on)' }]}
        onChange={(v) => run('Set house event', (m) => patch(m, h.id, { state: v === 'true' }))} />
    </>
  );
}

function ParamProps({ p }: { p: Parameter }) {
  return (
    <>
      <ExprField label="Value" value={p.value} onCommit={(e) => run('Set parameter', (m) => patch(m, p.id, { value: e ?? 0 }))} />
      <Field label="Unit" value={p.unit ?? ''} placeholder="e.g. 1/h" onCommit={(v) => { run('Set unit', (m) => patch(m, p.id, { unit: v || undefined })); }} />
      <Field label="Uncertainty" mono value={p.uncertainty === undefined ? '' : String(p.uncertainty)} placeholder="lognormal(mean=…, ef=3)"
        onCommit={(v) => { run('Set uncertainty', (m) => patch(m, p.id, { uncertainty: parseExprInput(v) })); }} />
      <Field label="Source" value={p.source ?? ''} onCommit={(v) => { run('Set source', (m) => patch(m, p.id, { source: v || undefined })); }} />
      <Field label="Description" multiline value={p.description ?? ''} onCommit={(v) => { run('Edit description', (m) => patch(m, p.id, { description: v || undefined })); }} />
    </>
  );
}

const listText = (l?: (number | string)[]) => (l ? l.map((x) => (typeof x === 'number' ? exprText(x) : x)).join(', ') : '');
const parseList = (s: string) => (s.trim() ? s.split(',').map((x) => parseExprInput(x) ?? 0) : undefined);

export function CcfProps({ c }: { c: CcfGroup }) {
  const model = useEditor((s) => s.model);
  const factorField = { 'beta-factor': 'beta', MGL: 'factors', 'alpha-factor': 'alpha', 'phi-factor': 'phi' }[c.model] as 'beta' | 'factors' | 'alpha' | 'phi';
  const quantity: 'rate' | 'probability' = c.probability !== undefined ? 'probability' : 'rate';
  const setModel = (to: CcfModel) => run('Change CCF model', (m) => patch(m, c.id, {
    model: to, beta: to === 'beta-factor' ? c.beta ?? 0.05 : undefined, factors: to === 'MGL' ? c.factors ?? [0.05] : undefined,
    alpha: to === 'alpha-factor' ? c.alpha ?? Array.from({ length: c.members.length }, (_, i) => (i === 0 ? 0.95 : 0.05 / (c.members.length - 1 || 1))) : undefined,
    phi: to === 'phi-factor' ? c.phi ?? Array.from({ length: c.members.length }, (_, i) => (i === 0 ? 0.95 : 0.05 / (c.members.length - 1 || 1))) : undefined,
    testing: to === 'alpha-factor' ? c.testing : undefined,
  }));
  return (
    <>
      <div className="section-title">Model</div>
      <select value={c.model} onChange={(e) => setModel(e.target.value as CcfModel)}>
        {CCF_MODELS.map((m) => <option key={m} value={m}>{m}</option>)}
      </select>
      <Field label="Members (basic events, comma separated)" mono value={c.members.join(', ')} list="basic-list"
        check={(v) => {
          const bad = v.split(',').map((x) => x.trim()).filter((x) => x && model.elements[x]?.kind !== 'basic');
          return bad.length ? `not basic events: ${bad.join(', ')}` : undefined;
        }}
        onCommit={(v) => { run('Set CCF members', (m) => patch(m, c.id, { members: v.split(',').map((x) => x.trim()).filter(Boolean) })); }} />
      <datalist id="basic-list">{model.order.filter((id) => model.elements[id]?.kind === 'basic').slice(0, 2000).map((id) => <option key={id} value={id} />)}</datalist>
      <div className="section-title">Total failure quantity</div>
      <Segmented<'rate' | 'probability'> value={quantity}
        options={[{ value: 'rate', label: 'Rate (rate scaling)' }, { value: 'probability', label: 'Probability' }]}
        onChange={(v) => run('Change CCF quantity', (m) => patch(m, c.id, v === 'rate'
          ? { rate: c.probability ?? 1e-5, probability: undefined } : { probability: c.rate ?? 1e-3, rate: undefined }))} />
      <ExprField label={quantity === 'rate' ? 'Rate λ' : 'Probability Q'} value={c[quantity]}
        onCommit={(e) => run('Set CCF quantity', (m) => patch(m, c.id, { [quantity]: e }))} />
      {factorField === 'beta' ? (
        <ExprField label="β (beta)" value={c.beta} onCommit={(e) => run('Set beta', (m) => patch(m, c.id, { beta: e }))} />
      ) : (
        <Field label={{ factors: 'MGL factors β, γ, δ… (comma separated)', alpha: 'α1 … αn (comma separated)', phi: 'φ1 … φn (comma separated, sum 1)' }[factorField]}
          mono value={listText(c[factorField])}
          check={(v) => v.split(',').map((x) => exprProblem(model, x)).find(Boolean)}
          onCommit={(v) => { run('Set CCF factors', (m) => patch(m, c.id, { [factorField]: parseList(v) })); }} />
      )}
      {c.model === 'alpha-factor' && (
        <label className="check">
          <input type="checkbox" checked={c.testing === 'staggered'}
            onChange={(e) => run('Set testing', (m) => patch(m, c.id, { testing: e.target.checked ? 'staggered' : undefined }))} />
          Staggered testing
        </label>
      )}
    </>
  );
}

function ModelProps() {
  const model = useEditor((s) => s.model);
  const tops = topIds(model);
  const gates = model.order.filter((id) => model.elements[id]?.kind === 'gate');
  const counts = useMemo(() => {
    const c: Record<string, number> = { gate: 0, basic: 0, house: 0, param: 0, ccf: 0 };
    for (const e of Object.values(model.elements)) c[e.kind]++;
    return c;
  }, [model]);
  return (
    <>
      <div className="prop-head">
        <div className="prop-kind">Model</div>
        <div className="muted small">Select a node on the canvas to edit it.</div>
      </div>
      <Field label="Name" value={model.name ?? ''} onCommit={(v) => { run('Edit model name', (m) => patchModel(m, { name: v || undefined })); }} />
      <Field label="Description" multiline value={model.description ?? ''} onCommit={(v) => { run('Edit description', (m) => patchModel(m, { description: v || undefined })); }} />
      <div className="two">
        <Field label="Mission time" type="number" value={model.missionTime === undefined ? '' : String(model.missionTime)} placeholder="1"
          check={(v) => (v === '' || Number(v) > 0 ? undefined : 'must be positive')}
          onCommit={(v) => { run('Set mission time', (m) => patchModel(m, { missionTime: v === '' ? undefined : Number(v) })); }} />
        <Field label="Time unit" value={model.units?.time ?? ''} placeholder="h"
          onCommit={(v) => { run('Set time unit', (m) => patchModel(m, { units: v ? { time: v } : undefined })); }} />
      </div>
      <label className="field">
        <span className="field-label">Top event</span>
        <select value={typeof model.top === 'string' ? model.top : model.top === undefined ? '' : '*list'}
          onChange={(e) => run('Set top', (m) => patchModel(m, { top: e.target.value || undefined }))}>
          <option value="">Automatic (gates nothing uses): {tops.join(', ') || '—'}</option>
          {Array.isArray(model.top) && <option value="*list" disabled>{model.top.join(', ')}</option>}
          {gates.map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
      </label>
      <div className="section-title">Contents</div>
      <div className="stats">
        {(['gate', 'basic', 'house', 'param', 'ccf'] as const).map((k) => (
          <div key={k} className="stat"><MiniIcon kind={k} type="or" /><b>{counts[k]}</b><span>{KIND_LABEL[k]}{counts[k] === 1 ? '' : 's'}</span></div>
        ))}
      </div>
    </>
  );
}

export function Properties() {
  const model = useEditor((s) => s.model);
  const collapsed = useEditor((s) => s.collapsed);
  const selection = useEditor((s) => s.selection);
  const el = selection ? model.elements[selection.id] : undefined;
  getLayout(model, collapsed); // keep memo warm
  if (!el) return <div className="props"><ParamList /><ModelProps /></div>;
  const kindText = el.kind === 'gate' ? (el.inline ? `Nested ${GATE_LABEL[el.type]} gate` : `${GATE_LABEL[el.type]} gate`) : KIND_LABEL[el.kind];
  return (
    <div className="props" key={el.id}>
      <ParamList />
      <div className="prop-head">
        <MiniIcon kind={el.kind} type={(el as Gate).type} />
        <div>
          <div className="prop-kind">{kindText}</div>
          <div className="prop-id mono">{el.kind === 'gate' && el.inline ? `in ${el.id.split('#')[0]}` : el.id}</div>
        </div>
        <button className="icon-btn close" title="Deselect (Esc)" onClick={() => useEditor.getState().select(null)}>×</button>
      </div>
      <ProblemsOf id={el.id} />
      <IdField el={el} />
      <LabelField el={el} />
      {el.kind === 'gate' && <GateProps g={el} />}
      {el.kind === 'basic' && <BasicProps b={el} />}
      {el.kind === 'house' && <HouseProps h={el} />}
      {el.kind === 'param' && <ParamProps p={el} />}
      {el.kind === 'ccf' && <CcfProps c={el} />}
      {(el.kind === 'gate' || el.kind === 'basic' || el.kind === 'house') && (
        <>
          <div className="section-title">Used by</div>
          <UsedBy id={el.id} />
        </>
      )}
    </div>
  );
}
