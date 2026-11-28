// IEC 61025 fault tree symbols, drawn in a local frame: x in [-20, 20], y in [0, 36]
// (output at the top, inputs at the bottom).

import type { GateType } from '../model/types';

const OR = 'M -19 36 Q -19 13 0 0 Q 19 13 19 36 Q 0 27 -19 36 Z';
const AND = 'M -18 36 V 17 A 18 17 0 0 1 18 17 V 36 Z';
const XOR_ARC = 'M -19 41 Q 0 32 19 41';
const NOT = 'M -15 36 L 15 36 L 0 9 Z';
const HOUSE = 'M 0 1 L 18 13 L 18 35 L -18 35 L -18 13 Z';
const TRANSFER = 'M 0 2 L 19 35 L -19 35 Z';

export function GateShape({ type, k, n }: { type: GateType; k?: number; n?: number }) {
  const bubble = <circle className="sym-bubble" cx={0} cy={-4} r={4} />;
  switch (type) {
    case 'and':
      return <path className="sym" d={AND} />;
    case 'nand':
      return <>{bubble}<path className="sym" d={AND} /></>;
    case 'or':
      return <path className="sym" d={OR} />;
    case 'nor':
      return <>{bubble}<path className="sym" d={OR} /></>;
    case 'xor':
      return <><path className="sym" d={OR} /><path className="sym-line" d={XOR_ARC} /></>;
    case 'iff':
      return <>{bubble}<path className="sym" d={OR} /><path className="sym-line" d={XOR_ARC} /></>;
    case 'not':
      return <><circle className="sym-bubble" cx={0} cy={4.5} r={4.5} /><path className="sym" d={NOT} /></>;
    case 'atleast':
      return (
        <>
          <path className="sym" d={OR} />
          <text className="sym-text" x={0} y={26} textAnchor="middle">{`${k ?? '?'}/${n ?? '?'}`}</text>
        </>
      );
  }
}

export function BasicShape({ ccf }: { ccf?: boolean }) {
  return (
    <>
      <circle className="sym" cx={0} cy={18} r={17} />
      {ccf && <circle className="sym-line" cx={0} cy={18} r={12.5} />}
    </>
  );
}

export const HouseShape = () => <path className="sym" d={HOUSE} />;
export const TransferShape = () => <path className="sym" d={TRANSFER} />;
export const MissingShape = () => (
  <>
    <rect className="sym" x={-17} y={2} width={34} height={32} rx={4} strokeDasharray="4 3" />
    <text className="sym-text" x={0} y={23} textAnchor="middle">?</text>
  </>
);

/** A small icon (16×16) for lists and tables. */
export function MiniIcon({ kind, type }: { kind: string; type?: GateType }) {
  return (
    <svg className={`mini mini-${kind}`} width={16} height={16} viewBox="-22 -8 44 52" aria-hidden>
      {kind === 'gate' && type ? <GateShape type={type} k={undefined} n={undefined} /> : null}
      {kind === 'basic' && <BasicShape />}
      {kind === 'house' && <HouseShape />}
      {kind === 'transfer' && <TransferShape />}
      {kind === 'param' && <text className="sym-text" x={0} y={30} textAnchor="middle" fontSize={34}>π</text>}
      {kind === 'ccf' && <><circle className="sym" cx={-7} cy={18} r={11} /><circle className="sym" cx={7} cy={18} r={11} /></>}
    </svg>
  );
}
