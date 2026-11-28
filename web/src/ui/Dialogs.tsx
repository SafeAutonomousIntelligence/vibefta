import { useEffect } from 'react';
import { useEditor } from '../store';
import { EXAMPLES } from '../examples';
import { loadExample } from '../commands';
import { MOD } from './Header';

function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); onClose(); } };
    window.addEventListener('keydown', h, true);
    return () => window.removeEventListener('keydown', h, true);
  }, [onClose]);
  return (
    <div className="modal-back" onPointerDown={onClose}>
      <div className={`modal${wide ? ' wide' : ''}`} role="dialog" aria-label={title} onPointerDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">×</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

const SHORTCUTS: [string, string][] = [
  ['O  A  K  X  N', 'add an OR / AND / k-of-n / XOR / NOT gate under the selection'],
  ['B  H', 'add a basic event / house event'],
  ['Shift + O A K X N', 'change the type of the selected gate'],
  ['Enter', 'add a sibling of the same kind'],
  ['Space  or double-click', 'edit the label'],
  ['F2', 'rename the id (references follow)'],
  ['Delete  Backspace', 'remove from this gate (orphans are deleted)'],
  ['← ↑ → ↓', 'move: sibling / parent / sibling / child'],
  ['−  +', 'collapse / expand the subtree'],
  ['F', 'fit the tree to the screen'],
  [`${MOD}Z   ${MOD}⇧Z`, 'undo / redo'],
  [`${MOD}S   ${MOD}O`, 'save / open'],
  [`${MOD}F`, 'search'],
  ['Esc', 'clear the selection'],
];

export function Dialogs({ help, closeHelp }: { help: boolean; closeHelp: () => void }) {
  const dialog = useEditor((s) => s.dialog);
  const loadErrors = useEditor((s) => s.loadErrors);
  const toast = useEditor((s) => s.toast);
  const close = () => useEditor.getState().set({ dialog: null });
  return (
    <>
      {dialog === 'examples' && (
        <Modal title="Examples" onClose={close} wide>
          <div className="gallery">
            {EXAMPLES.map((ex) => (
              <button key={ex.file} className="gallery-card" onClick={() => { close(); loadExample(ex.file); }}>
                <div className="gc-title">{ex.name}</div>
                <div className="gc-desc">{ex.description}</div>
                <div className="gc-tags">{ex.tags.map((t) => <span key={t} className="tag">{t}</span>)}</div>
              </button>
            ))}
          </div>
        </Modal>
      )}
      {help && (
        <Modal title="Keyboard shortcuts" onClose={closeHelp}>
          <table className="shortcuts">
            <tbody>
              {SHORTCUTS.map(([k, d]) => (
                <tr key={k}><td>{k.split(/\s{2,}/).map((x) => <kbd key={x}>{x}</kbd>)}</td><td>{d}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">Mouse: drag to pan, wheel or pinch to zoom, click a transfer triangle to jump to its subtree, hover a linked copy (⧉) to see every occurrence.</p>
        </Modal>
      )}
      {loadErrors && (
        <Modal title={`Cannot open ${loadErrors.fileName}`} onClose={() => useEditor.getState().set({ loadErrors: null })}>
          <p>The file is not a valid Risk-MEF JSON 1.0 model:</p>
          <ul className="load-errors">{loadErrors.problems.slice(0, 50).map((p, i) => <li key={i}>{p}</li>)}</ul>
          {loadErrors.problems.length > 50 && <p className="muted">…and {loadErrors.problems.length - 50} more.</p>}
          <p className="muted small">The format is described in docs/FORMAT.md. Open-PSA XML can be converted with <code>vibefta convert in.xml out.json</code>.</p>
        </Modal>
      )}
      {toast && <div className={`toast ${toast.kind}`} role="status">{toast.text}</div>}
    </>
  );
}
