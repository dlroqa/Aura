import { rmSync } from 'node:fs';
import { TOKENS_FILE } from './paths';

/** Runs once per test run: start every run with an empty, test-only token store. */
export default function globalSetup(): void {
  rmSync(TOKENS_FILE, { force: true });
  rmSync(`${TOKENS_FILE}.lock`, { recursive: true, force: true });
}
