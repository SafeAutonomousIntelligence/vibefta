import { useEffect, useState } from 'react';
import { Canvas } from './ui/Canvas';
import { Header } from './ui/Header';
import { Outline } from './ui/Outline';
import { Properties } from './ui/Properties';
import { BottomPanel } from './ui/BottomPanel';
import { Dialogs } from './ui/Dialogs';
import { useEditor } from './store';
import {
  addInput, addSibling, changeType, deleteSelected, navigate, openFile, saveFile, startEdit, toggleCollapse,
} from './commands';
import type { GateType } from './model/types';

const GATE_KEYS: Record<string, GateType> = { o: 'or', a: 'and', k: 'atleast', x: 'xor', n: 'not' };

function isTyping(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null;
  if (!el) return false;
  return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable;
}

export function onKeyDown(e: KeyboardEvent, ui: { toggleHelp: () => void }) {
  const s = useEditor.getState();
  const mod = e.metaKey || e.ctrlKey;
  const key = e.key.toLowerCase();
  // global shortcuts (also while typing)
  if (mod && key === 's') { e.preventDefault(); saveFile(e.shiftKey); return; }
  if (mod && key === 'o') { e.preventDefault(); openFile(); return; }
  if (isTyping(e.target)) return;
  if (mod && key === 'z') { e.preventDefault(); if (e.shiftKey) s.redo(); else s.undo(); return; }
  if (mod && key === 'y') { e.preventDefault(); s.redo(); return; }
  if (mod && key === 'f') { e.preventDefault(); document.getElementById('outline-search')?.focus(); return; }
  if (mod || e.altKey) return;
  if (s.editing) return;

  const handled = () => e.preventDefault();
  switch (e.key) {
    case 'ArrowUp': handled(); return navigate('up');
    case 'ArrowDown': handled(); return navigate('down');
    case 'ArrowLeft': handled(); return navigate('left');
    case 'ArrowRight': handled(); return navigate('right');
    case 'Enter': handled(); return addSibling();
    case 'F2': handled(); return startEdit('id');
    case ' ': handled(); return startEdit('label');
    case 'Delete':
    case 'Backspace': handled(); return deleteSelected();
    case 'Escape': s.select(null); return;
    case '-': handled(); return toggleCollapse(true);
    case '+':
    case '=': handled(); return toggleCollapse(false);
    case '?': handled(); return ui.toggleHelp();
  }
  if (key in GATE_KEYS) {
    handled();
    if (e.shiftKey) changeType(GATE_KEYS[key]);
    else addInput({ kind: 'gate', type: GATE_KEYS[key] });
    return;
  }
  if (key === 'b') { handled(); return addInput({ kind: 'basic' }); }
  if (key === 'h') { handled(); return addInput({ kind: 'house' }); }
  if (key === 'f') { handled(); window.dispatchEvent(new CustomEvent('fta-view', { detail: 'fit' })); return; }
}

export function App() {
  const [help, setHelp] = useState(false);
  const [panels, setPanels] = useState({ left: true, right: true, bottom: true });
  const [bottomH, setBottomH] = useState(() => Math.max(150, Math.min(260, Math.round(window.innerHeight * 0.3))));

  useEffect(() => {
    const h = (e: KeyboardEvent) => onKeyDown(e, { toggleHelp: () => setHelp((x) => !x) });
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, []);

  const startResize = (e: React.PointerEvent) => {
    const y0 = e.clientY, h0 = bottomH;
    const move = (ev: PointerEvent) => setBottomH(Math.max(120, Math.min(window.innerHeight - 220, h0 - (ev.clientY - y0))));
    const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  return (
    <div
      className={`app${panels.left ? '' : ' no-left'}${panels.right ? '' : ' no-right'}`}
      style={{ ['--bottom-h' as string]: panels.bottom ? `${bottomH}px` : '36px' }}
    >
      <Header onHelp={() => setHelp(true)} panels={panels} setPanels={setPanels} />
      {panels.left && <aside className="left panel"><Outline /></aside>}
      <main className="center">
        <Canvas />
      </main>
      {panels.right && <aside className="right panel"><Properties /></aside>}
      <section className="bottom panel">
        {panels.bottom && <div className="resize-handle" onPointerDown={startResize} title="Drag to resize" />}
        <BottomPanel open={panels.bottom} onToggle={() => setPanels({ ...panels, bottom: !panels.bottom })} />
      </section>
      <Dialogs help={help} closeHelp={() => setHelp(false)} />
    </div>
  );
}
