export const SCREENS = ['conversation', 'history', 'memory', 'settings'] as const;
export type Screen = (typeof SCREENS)[number];

export function screenFromHash(hash: string): Screen {
  const name = hash.replace(/^#\/?/, '');
  return (SCREENS as readonly string[]).includes(name) ? (name as Screen) : 'conversation';
}

export function hashFor(screen: Screen): string {
  return `#/${screen}`;
}
