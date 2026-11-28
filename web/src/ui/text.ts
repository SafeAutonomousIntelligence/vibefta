// Text measuring and wrapping for SVG labels (SVG has no automatic wrapping).
let ctx: CanvasRenderingContext2D | null | undefined;
const cache = new Map<string, number>();

export const FONT_FAMILY =
  '-apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, "Helvetica Neue", Arial, sans-serif';

export function textWidth(s: string, px: number, weight = 400): number {
  const key = `${px}|${weight}|${s}`;
  const hit = cache.get(key);
  if (hit !== undefined) return hit;
  if (ctx === undefined) ctx = typeof document !== 'undefined' ? document.createElement('canvas').getContext('2d') : null;
  let w: number;
  if (ctx) {
    ctx.font = `${weight} ${px}px ${FONT_FAMILY}`;
    w = ctx.measureText(s).width;
  } else w = s.length * px * 0.56;
  if (cache.size > 20000) cache.clear();
  cache.set(key, w);
  return w;
}

/** Greedy word wrap into at most `maxLines`, with an ellipsis when it does not fit. */
export function wrap(text: string, maxW: number, px: number, maxLines: number, weight = 400): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let cur = '';
  const fit = (s: string) => textWidth(s, px, weight) <= maxW;
  const hardBreak = (w: string): string => {
    // a single word longer than the line: cut it
    let s = w;
    while (s.length > 1 && !fit(s)) s = s.slice(0, -1);
    return s;
  };
  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    const next = cur ? `${cur} ${w}` : w;
    if (fit(next)) { cur = next; continue; }
    if (cur) { lines.push(cur); cur = ''; }
    if (lines.length === maxLines) break;
    if (fit(w)) cur = w;
    else {
      const part = hardBreak(w);
      lines.push(part);
      words.splice(i + 1, 0, w.slice(part.length));
    }
    if (lines.length === maxLines) break;
  }
  if (cur && lines.length < maxLines) lines.push(cur);
  const used = lines.join(' ').replace(/\s/g, '').length;
  if (used < text.replace(/\s/g, '').length && lines.length) {
    let last = lines[lines.length - 1];
    while (last.length > 1 && !fit(last + '…')) last = last.slice(0, -1);
    lines[lines.length - 1] = last.trimEnd() + '…';
  }
  return lines;
}

export function ellipsize(s: string, maxW: number, px: number, weight = 400): string {
  if (textWidth(s, px, weight) <= maxW) return s;
  let t = s;
  while (t.length > 1 && textWidth(t + '…', px, weight) > maxW) t = t.slice(0, -1);
  return t + '…';
}
