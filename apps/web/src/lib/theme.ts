export type ThemePreference = 'system' | 'light' | 'dark';
export type ResolvedTheme = 'light' | 'dark';

const KEY = 'aura.theme';
const VALUES: readonly ThemePreference[] = ['system', 'light', 'dark'];

export function loadThemePreference(
  storage: Pick<Storage, 'getItem'> = localStorage,
): ThemePreference {
  const v = storage.getItem(KEY);
  return VALUES.includes(v as ThemePreference) ? (v as ThemePreference) : 'system';
}

export function saveThemePreference(
  pref: ThemePreference,
  storage: Pick<Storage, 'setItem'> = localStorage,
): void {
  storage.setItem(KEY, pref);
}

export function resolveTheme(pref: ThemePreference, systemPrefersDark: boolean): ResolvedTheme {
  if (pref === 'system') return systemPrefersDark ? 'dark' : 'light';
  return pref;
}
