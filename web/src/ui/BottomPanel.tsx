// Bottom panel: tables for bulk editing, CCF groups, problems and results.

import { useMemo, useState } from 'react';
import { getParents, getProblems } from '../derived';
import { parseExprInput, exprText } from '../model/expr';
import { addElement, checkNewId, deleteElement, freshId, patch, renameId } from '../model/ops';
import type { BasicEvent, CcfGroup, Element, HouseEvent, Model, Parameter } from '../model/types';
import type { Severity } from '../model/validate';
import { useEditor } from '../store';
import { analyze, cancelAnalysis, focusElement } from '../commands';
import { engine } from '../engine/engine';
import { Column, GridTable } from './GridTable';
import { CcfProps } from './Properties';
import { exprInput, exprProblem } from './fields';
import { MiniIcon } from './symbols';

const rename = (m: Model, id: string, v: string) => {
  const to = v.trim();
  const err = checkNewId(m, to, id);
  if (err) throw new Error(err);
  return renameId(m, id, to);
};
const exprSetter = (field: string, clear: string[] = []) => (m: Model, id: string, v: string) => {
  const e = parseExprInput(v);
  if (e !== undefined) {
    const p = exprProblem(m, v);
    if (p && !p.startsWith('unknown parameter')) throw new Error(p);
  }
  const fields: Record<string, unknown> = { [field]: e };
  if (e !== undefined) for (const c of clear) fields[c] = undefined;
  return patch(m, id, fields);
};
const textSetter = (field: string) => (m: Model, id: string, v: string) => patch(m, id, { [field]: v || undefined });

function useIds(kind: Element['kind']) {
  const model = useEditor((s) => s.model);
  return useMemo(() => model.order.filter((id) => model.elements[id]?.kind === kind), [model, kind]);
}

function useUsedColumn(): Column {
  const model = useEditor((s) => s.model);
  const parents = getParents(model, null);
  return { key: 'used', title: 'Used', width: 60, numeric: true, get: (e) => String(parents[e.id]?.length ?? 0), title2: 'Number of gates using it' };
}

const idCol: Column = { key: 'id', title: 'Id', width: 150, mono: true, get: (e) => e.id, set: rename };
const labelCol: Column = { key: 'label', title: 'Label', width: 260, get: (e) => ('label' in e ? e.label ?? '' : ''), set: textSetter('label') };

function BasicTable() {
  const ids = useIds('basic');
  const used = useUsedColumn();
  const columns: Column[] = [
    idCol, labelCol,
    { key: 'probability', title: 'Probability', width: 130, mono: true, numeric: true, get: (e) => exprInput((e as BasicEvent).probability),
      set: exprSetter('probability', ['rate', 'repairRate']), title2: 'Setting a probability clears the rates' },
    { key: 'rate', title: 'Rate', width: 130, mono: true, numeric: true, get: (e) => exprInput((e as BasicEvent).rate),
      set: exprSetter('rate', ['probability']), title2: 'Failure rate λ (setting it clears the probability)' },
    { key: 'repairRate', title: 'Repair rate', width: 110, mono: true, numeric: true, get: (e) => exprInput((e as BasicEvent).repairRate), set: exprSetter('repairRate') },
    { key: 'source', title: 'Source', width: 160, get: (e) => (e as BasicEvent).source ?? '', set: textSetter('source') },
    used,
  ];
  return (
    <GridTable ids={ids} columns={columns} addLabel="Add basic event" empty="No basic events yet."
      create={(m, id) => { const nid = id ?? freshId(m, 'E'); if (checkNewId(m, nid)) throw new Error('bad id'); return { model: addElement(m, { kind: 'basic', id: nid }), id: nid }; }}
      remove={deleteElement} />
  );
}

function ParamTable() {
  const ids = useIds('param');
  const columns: Column[] = [
    idCol,
    { key: 'value', title: 'Value', width: 160, mono: true, numeric: true, get: (e) => exprInput((e as Parameter).value),
      set: (m, id, v) => exprSetter('value')(m, id, v || '0') },
    { key: 'unit', title: 'Unit', width: 80, get: (e) => (e as Parameter).unit ?? '', set: textSetter('unit') },
    { key: 'uncertainty', title: 'Uncertainty', width: 210, mono: true, get: (e) => exprInput((e as Parameter).uncertainty),
      set: (m, id, v) => patch(m, id, { uncertainty: parseExprInput(v) }) },
    { key: 'source', title: 'Source', width: 180, get: (e) => (e as Parameter).source ?? '', set: textSetter('source') },
    labelCol,
  ];
  return (
    <GridTable ids={ids} columns={columns} addLabel="Add parameter" empty="Parameters are named numbers or formulas used in probabilities and rates."
      create={(m, id) => { const nid = id ?? freshId(m, 'p'); if (checkNewId(m, nid)) throw new Error('bad id'); return { model: addElement(m, { kind: 'param', id: nid, value: 0 }), id: nid }; }}
      remove={deleteElement} />
  );
}

function HouseTable() {
  const ids = useIds('house');
  const used = useUsedColumn();
  const columns: Column[] = [
    idCol, labelCol,
    { key: 'state', title: 'State', width: 90, get: (e) => String((e as HouseEvent).state),
      set: (m, id, v) => patch(m, id, { state: /^(true|1|yes|on)$/i.test(v.trim()) }),
      render: (e) => (
        <label className="cell-check">
          <input type="checkbox" checked={(e as HouseEvent).state}
            onChange={(ev) => useEditor.getState().run(`Set ${e.id}`, (m) => patch(m, e.id, { state: ev.target.checked }))} />
          {(e as HouseEvent).state ? 'TRUE' : 'FALSE'}
        </label>
      ) },
    used,
  ];
  return (
    <GridTable ids={ids} columns={columns} addLabel="Add house event" empty="House events are switches (TRUE/FALSE) such as maintenance modes."
      create={(m, id) => { const nid = id ?? freshId(m, 'H'); if (checkNewId(m, nid)) throw new Error('bad id'); return { model: addElement(m, { kind: 'house', id: nid, state: false }), id: nid }; }}
      remove={deleteElement} />
  );
}

function CcfEditor() {
  const model = useEditor((s) => s.model);
  const selection = useEditor((s) => s.selection);
  const ids = useIds('ccf');
  const cur = selection && model.elements[selection.id]?.kind === 'ccf' ? (model.elements[selection.id] as CcfGroup) : ids.length ? (model.elements[ids[0]] as CcfGroup) : undefined;
  const add = () => {
    let id = '';
    useEditor.getState().run('Add CCF group', (m) => {
      id = freshId(m, 'ccf');
      const g: CcfGroup = { kind: 'ccf', id, model: 'beta-factor', members: [], rate: 1e-5, beta: 0.05 };
      return addElement(m, g);
    });
    useEditor.getState().select({ id });
  };
  return (
    <div className="ccf-editor">
      <div className="ccf-list">
        {ids.map((id) => {
          const g = model.elements[id] as CcfGroup;
          return (
            <button key={id} className={`ccf-item${cur?.id === id ? ' sel' : ''}`} onClick={() => useEditor.getState().select({ id })}>
              <MiniIcon kind="ccf" />
              <span className="mono">{id}</span>
              <span className="muted small">{g.model} · {g.members.length} members</span>
            </button>
          );
        })}
        <button className="btn ghost small" onClick={add}>+ Add CCF group</button>
        {!ids.length && <p className="muted small">Common cause failure groups tie redundant basic events together (beta-factor, MGL, alpha-factor, phi-factor).</p>}
      </div>
      {cur && (
        <div className="ccf-form" key={cur.id}>
          <div className="ccf-form-head">
            <span className="mono strong">{cur.id}</span>
            <button className="btn ghost small danger" onClick={() => useEditor.getState().run(`Delete ${cur.id}`, (m) => deleteElement(m, cur.id))}>Delete group</button>
          </div>
          <div className="ccf-grid"><CcfProps c={cur} /></div>
        </div>
      )}
    </div>
  );
}

function ProblemsList() {
  const model = useEditor((s) => s.model);
  const { list } = getProblems(model, null);
  const [show, setShow] = useState<Record<Severity, boolean>>({ error: true, warning: true, info: false });
  const shown = list.filter((p) => show[p.severity]);
  const count = (s: Severity) => list.filter((p) => p.severity === s).length;
  return (
    <div className="problems">
      <div className="problems-filter">
        {(['error', 'warning', 'info'] as Severity[]).map((s) => (
          <button key={s} className={`chip${show[s] ? ' on' : ''}`} onClick={() => setShow({ ...show, [s]: !show[s] })}>
            <span className={`dot ${s}`} /> {count(s)} {s === 'info' ? 'notes' : s + (count(s) === 1 ? '' : 's')}
          </button>
        ))}
      </div>
      <div className="problems-list">
        {shown.slice(0, 1000).map((p, i) => (
          <button key={i} className={`problem ${p.severity}`} onClick={() => p.id && focusElement(p.id.includes('#') ? p.id.split('#')[0] : p.id)}>
            <span className={`dot ${p.severity}`} />
            <span>{p.message}</span>
          </button>
        ))}
        {!shown.length && <div className="empty-note">{list.length ? 'Nothing to show with these filters.' : 'No problems found. ✓'}</div>}
      </div>
    </div>
  );
}

function ResultsPanel() {
  const results = useEditor((s) => s.results);
  const analyzing = useEditor((s) => s.analyzing);
  const highlight = useEditor((s) => s.highlight);
  const [imp, setImp] = useState<'fv' | 'birnbaum' | 'raw' | 'rrw'>('fv');
  return (
    <div className="results">
      {!engine.available && (
        <div className="banner"><b>No analysis engine.</b> The editor still checks the model as you type.</div>
      )}
      <div className="results-grid">
        <div className="card">
          <div className="card-title">Top event probability</div>
          {results?.probability ? (
            <div className="big">{exprText(results.probability.value)} <span className={`method ${results.probability.method}`}>{results.probability.method}</span></div>
          ) : <div className="big muted">—</div>}
          <div className="muted small">{results?.top ? `top: ${results.top}` : ''}{results?.missionTime ? ` · t = ${results.missionTime}` : ''}</div>
          <button className="btn primary small" onClick={analyzing ? cancelAnalysis : analyze}>{analyzing ? 'Cancel' : 'Analyze'}</button>
          {analyzing && <div className="muted small">Analyzing…</div>}
          {results?.tool !== 'mock' && results?.warnings.map((w, i) => <div key={i} className="muted small warn-line">{w}</div>)}
        </div>
        <div className="card grow">
          <div className="card-title">Minimal cut sets {results?.cutSets ? <span className="muted">({results.cutSets.count})</span> : null}</div>
          {results?.cutSets?.list.length ? (
            <div className="rtable">
              {results.cutSets.list.slice(0, 500).map(([set, p], i) => (
                <button key={i} className={`rrow${highlight.join() === set.join() ? ' sel' : ''}`}
                  onClick={() => useEditor.getState().setHighlight(highlight.join() === set.join() ? [] : set)}>
                  <span className="muted">{i + 1}</span><span className="mono">{set.join(' · ')}</span><span className="mono num">{exprText(p)}</span>
                </button>
              ))}
            </div>
          ) : <div className="muted small">Cut sets will be listed here; click one to highlight its events on the tree.</div>}
        </div>
        <div className="card grow">
          <div className="card-title">Importance
            <select value={imp} onChange={(e) => setImp(e.target.value as typeof imp)}>
              <option value="fv">Fussell–Vesely</option><option value="birnbaum">Birnbaum</option>
              <option value="raw">RAW</option><option value="rrw">RRW</option>
            </select>
          </div>
          {results?.importance ? (
            <div className="rtable">
              {Object.entries(results.importance).sort((a, b) => (b[1][imp] ?? 0) - (a[1][imp] ?? 0)).slice(0, 500).map(([id, v]) => (
                <button key={id} className="rrow imp" title={id} onClick={() => focusElement(id)}>
                  <span className="mono">{id}</span>
                  <span className="bar"><span style={{ width: `${Math.min(100, (v[imp] ?? 0) * (imp === 'fv' || imp === 'birnbaum' ? 100 : 1))}%` }} /></span>
                  <span className="mono num">{v[imp] !== undefined ? exprText(v[imp]!) : '—'}</span>
                </button>
              ))}
            </div>
          ) : <div className="muted small">Basic event importance (FV, Birnbaum, RAW, RRW) will appear here.</div>}
        </div>
      </div>
    </div>
  );
}

export function BottomPanel({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  const model = useEditor((s) => s.model);
  const tab = useEditor((s) => s.bottomTab);
  const { list } = getProblems(model, null);
  const counts = useMemo(() => {
    const c: Record<string, number> = { gate: 0, basic: 0, house: 0, param: 0, ccf: 0 };
    for (const e of Object.values(model.elements)) c[e.kind]++;
    return c;
  }, [model]);
  const errors = list.filter((p) => p.severity === 'error').length;
  const warnings = list.filter((p) => p.severity === 'warning').length;
  const tabs: [string, React.ReactNode][] = [
    ['basic', <>Basic events <span className="count">{counts.basic}</span></>],
    ['params', <>Parameters <span className="count">{counts.param}</span></>],
    ['house', <>House events <span className="count">{counts.house}</span></>],
    ['ccf', <>CCF groups <span className="count">{counts.ccf}</span></>],
    ['problems', <>Problems {errors ? <span className="count error">{errors}</span> : null}{warnings ? <span className="count warning">{warnings}</span> : null}{!errors && !warnings ? <span className="count ok">✓</span> : null}</>],
    ['results', <>Results</>],
  ];
  const setTab = (t: string) => {
    useEditor.getState().set({ bottomTab: t });
    if (!open) onToggle();
  };
  return (
    <div className="bottom-inner">
      <div className="tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`tab${tab === k && open ? ' on' : ''}`} onClick={() => setTab(k)}>{label}</button>
        ))}
        <div className="spacer" />
        <button className="icon-btn" title={open ? 'Hide panel' : 'Show panel'} onClick={onToggle}>{open ? '▾' : '▴'}</button>
      </div>
      {open && (
        <div className="tab-body">
          {tab === 'basic' && <BasicTable />}
          {tab === 'params' && <ParamTable />}
          {tab === 'house' && <HouseTable />}
          {tab === 'ccf' && <CcfEditor />}
          {tab === 'problems' && <ProblemsList />}
          {tab === 'results' && <ResultsPanel />}
        </div>
      )}
    </div>
  );
}
