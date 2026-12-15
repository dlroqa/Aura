/** Paths shared by the Playwright config and specs. */
export const ROOT = new URL('../../', import.meta.url).pathname;
/** Hashed device tokens for the e2e server (test-only, recreated per run, never committed). */
export const TOKENS_FILE = `${ROOT}test-results/e2e-tokens.json`;
