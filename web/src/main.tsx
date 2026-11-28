import { createRoot } from 'react-dom/client';
import { App } from './App';
import { useEditor } from './store';
import { loadModel, saveModel } from './model/io';
import { loadExample } from './commands';
import './styles.css';

// Autosave the current model in this browser so a reload never loses work.
const AUTOSAVE = 'fta.autosave';
function restore(): boolean {
  try {
    const raw = localStorage.getItem(AUTOSAVE);
    if (!raw) return false;
    const { fileName, text, dirty } = JSON.parse(raw);
    useEditor.getState().load(loadModel(text), fileName);
    if (dirty) useEditor.setState({ dirty: true });
    return true;
  } catch {
    return false;
  }
}
if (!restore()) loadExample('robot.json');

let timer = 0;
useEditor.subscribe((s, prev) => {
  if (s.model === prev.model && s.fileName === prev.fileName && s.dirty === prev.dirty) return;
  clearTimeout(timer);
  timer = window.setTimeout(() => {
    try {
      const st = useEditor.getState();
      localStorage.setItem(AUTOSAVE, JSON.stringify({ fileName: st.fileName, text: saveModel(st.model), dirty: st.dirty }));
    } catch { /* storage full or blocked: autosave is a convenience */ }
  }, 400);
});
window.addEventListener('beforeunload', (e) => {
  if (useEditor.getState().dirty) {
    try { localStorage.setItem(AUTOSAVE, JSON.stringify({ fileName: useEditor.getState().fileName, text: saveModel(useEditor.getState().model), dirty: true })); } catch { /* ignore */ }
  }
  void e;
});

createRoot(document.getElementById('root')!).render(<App />);
