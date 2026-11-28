// A small strict JSON parser.
// Why not JSON.parse? FORMAT.md requires duplicate keys to be an error, and users deserve
// line/column numbers. Objects are returned as Maps so key order is kept exactly
// (plain JS objects reorder integer-like keys such as "1").

export type JValue = null | boolean | number | string | JValue[] | JObject;
export type JObject = Map<string, JValue>;

export class JsonError extends Error {
  constructor(message: string, public line: number, public column: number) {
    super(`line ${line}, column ${column}: ${message}`);
  }
}

export function parseJson(text: string): JValue {
  let i = 0;
  if (text.charCodeAt(0) === 0xfeff) i = 1; // BOM

  const fail = (msg: string, at = i): never => {
    let line = 1;
    let col = 1;
    for (let j = 0; j < at && j < text.length; j++) {
      if (text[j] === '\n') { line++; col = 1; } else col++;
    }
    throw new JsonError(msg, line, col);
  };

  const ws = () => {
    for (;;) {
      const c = text[i];
      if (c === ' ' || c === '\n' || c === '\r' || c === '\t') i++;
      else break;
    }
  };

  const str = (): string => {
    const start = i;
    i++; // opening quote
    let out = '';
    for (;;) {
      if (i >= text.length) fail('unterminated string', start);
      const c = text[i];
      if (c === '"') { i++; return out; }
      if (c === '\\') {
        const e = text[i + 1];
        const map: Record<string, string> = { '"': '"', '\\': '\\', '/': '/', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t' };
        if (e in map) { out += map[e]; i += 2; continue; }
        if (e === 'u') {
          const hex = text.slice(i + 2, i + 6);
          if (!/^[0-9a-fA-F]{4}$/.test(hex)) fail('bad \\u escape');
          out += String.fromCharCode(parseInt(hex, 16));
          i += 6;
          continue;
        }
        fail('bad escape');
      }
      if (c < ' ') fail('control character in string');
      out += c;
      i++;
    }
  };

  const num = (): number => {
    const m = /^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?/.exec(text.slice(i, i + 64));
    if (!m) fail('invalid number');
    i += m![0].length;
    return Number(m![0]);
  };

  // iterative-enough: depth is bounded by a cap to avoid stack overflow on hostile input
  const value = (depth: number): JValue => {
    if (depth > 200) fail('nesting too deep');
    ws();
    const c = text[i];
    if (c === '{') {
      i++;
      const obj: JObject = new Map();
      ws();
      if (text[i] === '}') { i++; return obj; }
      for (;;) {
        ws();
        if (text[i] !== '"') fail('expected a key in double quotes');
        const keyAt = i;
        const key = str();
        if (obj.has(key)) fail(`duplicate key "${key}"`, keyAt);
        ws();
        if (text[i] !== ':') fail('expected ":"');
        i++;
        obj.set(key, value(depth + 1));
        ws();
        if (text[i] === ',') { i++; continue; }
        if (text[i] === '}') { i++; return obj; }
        fail('expected "," or "}"');
      }
    }
    if (c === '[') {
      i++;
      const arr: JValue[] = [];
      ws();
      if (text[i] === ']') { i++; return arr; }
      for (;;) {
        arr.push(value(depth + 1));
        ws();
        if (text[i] === ',') { i++; continue; }
        if (text[i] === ']') { i++; return arr; }
        fail('expected "," or "]"');
      }
    }
    if (c === '"') return str();
    if (c === '-' || (c >= '0' && c <= '9')) return num();
    if (text.startsWith('true', i)) { i += 4; return true; }
    if (text.startsWith('false', i)) { i += 5; return false; }
    if (text.startsWith('null', i)) { i += 4; return null; }
    return fail(i >= text.length ? 'unexpected end of file' : `unexpected character "${c}"`);
  };

  const v = value(0);
  ws();
  if (i < text.length) fail('unexpected content after the end of the document');
  return v;
}

export const isObj = (v: JValue | undefined): v is JObject => v instanceof Map;
