import { useEffect, useState } from 'react';
import { useEditor } from '../store';
import { analyze, cancelAnalysis, newModel, openFile, saveFile } from '../commands';
import { engine } from '../engine/engine';

type Theme = 'system' | 'light' | 'dark';
const THEME_KEY = 'fta.theme';

function readTheme(): Theme {
  try { return (localStorage.getItem(THEME_KEY) as Theme) || 'system'; } catch { return 'system'; }
}

export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    if (theme === 'system') delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(THEME_KEY, theme); } catch { /* private mode */ }
  }, [theme]);
  return [theme, setTheme];
}

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);
export const MOD = isMac ? '⌘' : 'Ctrl+';

interface Props {
  onHelp: () => void;
  panels: { left: boolean; right: boolean; bottom: boolean };
  setPanels: (p: { left: boolean; right: boolean; bottom: boolean }) => void;
}

export function Header({ onHelp, panels, setPanels }: Props) {
  const fileName = useEditor((s) => s.fileName);
  const dirty = useEditor((s) => s.dirty);
  const name = useEditor((s) => s.model.name);
  const past = useEditor((s) => s.past);
  const future = useEditor((s) => s.future);
  const analyzing = useEditor((s) => s.analyzing);
  const [theme, setTheme] = useTheme();
  const nextTheme: Record<Theme, Theme> = { system: 'light', light: 'dark', dark: 'system' };
  const themeIcon = { system: '◐', light: '☀', dark: '☾' }[theme];

  useEffect(() => {
    document.title = `${dirty ? '• ' : ''}${name || fileName} — VibeFTA editor`;
  }, [name, fileName, dirty]);

  return (
    <header className="header">
      <div className="brand" title="VibeFTA — fault tree analysis">
        <svg width="22" height="22" viewBox="-22 -4 44 44" aria-hidden>
          <path d="M -19 36 Q -19 13 0 0 Q 19 13 19 36 Q 0 27 -19 36 Z" fill="var(--accent)" />
        </svg>
        <span>VibeFTA</span>
      </div>
      <div className="file">
        <span className="file-name" title={fileName}>{name || fileName}</span>
        <span className="file-sub">{fileName}{dirty && <span className="dirty" title="Unsaved changes"> • edited</span>}</span>
      </div>
      <nav className="toolbar">
        <button className="btn ghost" onClick={newModel} title="New model">New</button>
        <button className="btn ghost" onClick={openFile} title={`Open a .json model (${MOD}O)`}>Open</button>
        <button className="btn ghost" onClick={() => saveFile()} title={`Save (${MOD}S, Shift for Save as)`}>Save</button>
        <button className="btn ghost" onClick={() => useEditor.getState().set({ dialog: 'examples' })}>Examples</button>
        <span className="sep" />
        <button className="icon-btn undo-redo" disabled={!past.length} onClick={() => useEditor.getState().undo()}
          title={past.length ? `Undo ${past[past.length - 1].label} (${MOD}Z)` : 'Nothing to undo'} aria-label="Undo">↶</button>
        <button className="icon-btn undo-redo" disabled={!future.length} onClick={() => useEditor.getState().redo()}
          title={future.length ? `Redo ${future[0].label} (${MOD}⇧Z)` : 'Nothing to redo'} aria-label="Redo">↷</button>
      </nav>
      <div className="spacer" />
      <div className="toolbar">
        <button className={`icon-btn panel-toggle${panels.left ? ' on' : ''}`} title="Outline panel" onClick={() => setPanels({ ...panels, left: !panels.left })} aria-label="Toggle outline">
          <svg width="16" height="16" viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="11" rx="2" fill="none" stroke="currentColor" /><rect x="2" y="3" width="4" height="10" fill="currentColor" opacity=".5" /></svg>
        </button>
        <button className={`icon-btn panel-toggle${panels.bottom ? ' on' : ''}`} title="Tables panel" onClick={() => setPanels({ ...panels, bottom: !panels.bottom })} aria-label="Toggle tables">
          <svg width="16" height="16" viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="11" rx="2" fill="none" stroke="currentColor" /><rect x="2" y="9" width="12" height="4" fill="currentColor" opacity=".5" /></svg>
        </button>
        <button className={`icon-btn panel-toggle${panels.right ? ' on' : ''}`} title="Properties panel" onClick={() => setPanels({ ...panels, right: !panels.right })} aria-label="Toggle properties">
          <svg width="16" height="16" viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="11" rx="2" fill="none" stroke="currentColor" /><rect x="10" y="3" width="4" height="10" fill="currentColor" opacity=".5" /></svg>
        </button>
        <span className="sep" />
        <button className="icon-btn theme-btn" onClick={() => setTheme(nextTheme[theme])} title={`Theme: ${theme} (click to change)`} aria-label="Change theme">{themeIcon}</button>
        <button className="icon-btn help-btn" onClick={onHelp} title="Keyboard shortcuts (?)" aria-label="Keyboard shortcuts">?</button>
        <button className="btn primary" onClick={analyzing ? cancelAnalysis : analyze}
          title={analyzing ? 'Stop the running analysis' : engine.available ? 'Run the analysis' : 'No analysis engine'}>
          {analyzing ? 'Cancel' : 'Analyze'}
        </button>
      </div>
    </header>
  );
}
