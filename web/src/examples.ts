// The example gallery. Files live in public/examples/ (normalized by `npm run examples`).

export interface Example {
  file: string;
  name: string;
  description: string;
  tags: string[];
}

export const EXAMPLES: Example[] = [
  { file: 'robot.json', name: 'Mobile robot', tags: ['FORMAT.md', 'CCF', 'k/n', 'NOT'],
    description: 'The example from the format specification: rates, a 2-out-of-3 vote, a house event and a beta-factor CCF group.' },
  { file: 'pressure_tank.json', name: 'Pressure tank', tags: ['classic', 'NUREG-0492'],
    description: 'The textbook pressure tank rupture tree from the Fault Tree Handbook.' },
  { file: 'sensors_2oo3.json', name: '2oo3 high-pressure trip', tags: ['SIS', 'CCF', 'proof test'],
    description: 'Safety instrumented function: 2oo3 transmitters and 1oo2 valves with common cause failures.' },
  { file: 'cooling.json', name: 'Two-train cooling', tags: ['shared gates', 'repairable'],
    description: 'Redundant trains sharing a power bus and a tank: transfers and repeated events.' },
  { file: 'chinese.json', name: 'Aralia: chinese', tags: ['Aralia', '36 gates'],
    description: 'Benchmark tree from the Aralia collection (CC-BY-SA).' },
  { file: 'baobab1.json', name: 'Aralia: baobab1', tags: ['Aralia', '84 gates', 'k/n'],
    description: 'Benchmark tree with many shared gates and 3-out-of-4 votes (CC-BY-SA).' },
  { file: 'das9601.json', name: 'Aralia: das9601', tags: ['Aralia', '288 gates', 'XOR', 'NOT'],
    description: 'Larger benchmark tree with XOR, NOT and voting gates (CC-BY-SA).' },
  { file: 'nus9601.json', name: 'Aralia: nus9601', tags: ['Aralia', '~3000 nodes', 'stress test'],
    description: 'A large tree (1515 gates, 1567 basic events) to try the editor at scale (CC-BY-SA).' },
];
