# VibeFTA web editor

A browser editor for fault trees in **Risk-MEF JSON** (`docs/FORMAT.md`). The tree is laid out
automatically every time; layout is never stored in model files. The analysis runs in the
browser: the C++ engine compiled to WebAssembly (about 1 MB) in a Web Worker, so the page never
blocks and no server is needed. Its reports are identical to the CLI's (`tests/wasm/check_wasm.sh`).

## Run (Docker, no Node on the host)

```sh
# once: install dependencies into web/node_modules
docker run --rm -v "$PWD":/work -w /work/web fta-dev npm install

# the engine as WebAssembly (web/src/engine/wasm/vibefta.{mjs,wasm}); again after engine changes
scripts/build_wasm.sh
tests/wasm/check_wasm.sh        # WASM reports == native reports on the examples

# dev server on http://localhost:5173
docker run -d --name fta-web -p 5173:5173 -v "$PWD":/work -w /work/web fta-dev npm run dev
docker rm -f fta-web            # stop it

# checks and the production build (static files in web/dist, any web server can host them)
docker run --rm -v "$PWD":/work -w /work/web fta-dev npm run typecheck
docker run --rm -v "$PWD":/work -w /work/web fta-dev npm test
docker run --rm -v "$PWD":/work -w /work/web fta-dev npm run build
```

Run these from the repository root. `npm run examples` rewrites `public/examples/*.json` in the
canonical style (needed after adding a converted model:
`./build/dev/vibefta convert tests/models/aralia/X.xml web/public/examples/X.json`).

## Using it

- **Keyboard first.** Select a node, then `O` `A` `K` `X` `N` add an OR / AND / k-of-n / XOR / NOT
  gate, `B` a basic event and `H` a house event. The label editor opens straight away: type, `Enter`.
  `Enter` again adds a sibling. `Space` edits the label, `F2` renames the id (all references follow),
  `Shift+O/A/K/X/N` changes the gate type, `Delete` removes the node, the arrows move around,
  `−`/`+` collapse or expand, `F` fits, `Ctrl/⌘+Z` and `Ctrl/⌘+Shift+Z` undo and redo. `?` lists all keys.
- **Mouse.** Drag to pan, wheel or pinch to zoom, double-click to edit a label. Click a transfer
  triangle to jump to the subtree it refers to. Hover a linked copy (⧉) to see every occurrence.
- **Panels.** Left: outline and search. Right: properties of the selection (or of the model).
  Bottom: basic events, parameters and house events as spreadsheet-like tables (sortable; paste
  blocks from Excel or CSV — with a header row such as `id, probability` rows are matched by id
  and missing ones are created), the CCF group editor, Problems and Results.
- **Files.** Open/Save use the File System Access API when the browser has it (Chrome, Edge),
  otherwise a file picker and a download. The current model is also autosaved in the browser.

## Architecture (about one page)

```
src/model/    pure TypeScript, no React — tested with vitest
  types.ts      normalized model: one map of elements (ids share one namespace) + file order
  json.ts       strict JSON parser: duplicate keys are errors, line/column in messages, key order kept
  io.ts         loadModel(text) → Model (all problems in one LoadError); saveModel(Model) → text
  expr.ts       light expression checker (syntax, known functions, referenced names)
  ops.ts        edit operations Model → Model (add, rename everywhere, delete with orphan pruning, …)
  graph.ts      parents, tops, cycles
  validate.ts   problems with severity and element id (undefined names, cycles, k range, arity,
                missing quantification, CCF rules, expressions, unused elements)
src/layout/layout.ts   drawn tree + tidy layout
src/store.ts   zustand store: model, selection, history, UI state
src/commands.ts  user commands shared by keys, buttons and panels (add, delete, navigate, files, analyze)
src/derived.ts memoized layout/validation keyed on the immutable model
src/engine/engine.ts  Engine interface, WasmEngine and MockEngine
src/ui/        React components: Canvas (SVG), Outline, Properties, BottomPanel, GridTable, Dialogs
```

**Model and undo.** The model is immutable; each edit is a named command `(Model) → Model`.
History entries keep the model before and after, so undo/redo is exact and cheap (structural
sharing). Consecutive edits of the same field coalesce into one step. "Dirty" means the model
differs from the one last loaded or saved.

**Load/save.** The reader follows FORMAT.md and the engine reader (`core/src/io_json.cpp`):
unknown top-level sections and unknown fields are refused with a clear message; dynamic gates are
refused. Nested inline gates become gates with the ids the engine uses (`<parent>#n`) and are
written back inline; naming one (F2) turns it into a normal gate. The writer uses the engine's
style (one element per line, a blank line between sections, the same field order); numbers are
written shortest-round-trip, in exponent form below 1e-3 (`5e-6`, `1e-4`) and as plain integers
otherwise (`1000`). All gallery examples round-trip byte for byte (tested).

**Layout.** From the tops, a depth-first walk builds the drawn tree: a gate shared by several
parents is expanded at its first occurrence and drawn as a transfer triangle elsewhere; basic and
house events are drawn as linked copies; a gate that reaches itself is drawn as a cycle marker.
d3-hierarchy's tidy tree (Reingold–Tilford/Buchheim, linear time) places the nodes on rows.
To keep wide trees compact, the leaf children of a gate (3+, or 2+ in trees above 60 nodes) are
stacked in one column hanging from a bracket; in the tidy tree the column is a chain, so it
reserves its space at every depth and nothing can overlap it (tested on every example).
Connectors are orthogonal. Collapsed gates show the number of hidden elements.

**Rendering.** Plain SVG. Only nodes inside the viewport are rendered; below 50 % zoom the text is
replaced by one large label and below 14 % by coloured blocks. ~4600 drawn nodes (nus9601) render
in 15–30 ms per frame; an edit (layout + validation) takes ~60 ms. Positions animate for 280 ms
after an edit (skipped for very large trees and with reduced motion). Colours use the Okabe–Ito
colour-blind-safe palette; light and dark themes follow the system, with a toggle.

## Engine

`src/engine/engine.ts` defines `Engine`; `WasmEngine` serializes the model with `saveModel()` and
posts it to `src/engine/worker.ts`, which calls the C function `vibefta_analyze(model_json,
options_json)` (`wasm/vibefta_wasm.cpp`) and returns the engine's JSON report, mapped to `Results`
(FORMAT.md §8): `probability` and `method`, `cutSets.list` (clicking a cut set highlights its
events), `importance` (FV, Birnbaum, RAW, RRW) and `gates`. The browser build is single-threaded
(no COOP/COEP headers needed) and uses a node budget of 16 M BDD nodes per module (about 1 GB);
larger models report "budget exceeded" — use the CLI for them. **Cancel** stops a running analysis
by terminating the worker; a fresh one starts on the next run.
