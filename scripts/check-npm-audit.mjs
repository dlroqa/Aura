// Gate for the full `npm audit` (development and build tools included).
//
// Fails when the audit reports any advisory that is not listed in security/npm-audit-accepted.json,
// or any critical advisory. Each accepted advisory has a recorded exposure analysis (docs/SECURITY.md,
// KI-003); a new advisory, even in an already-listed package, therefore fails CI until a person has
// investigated it. Accepted entries that no longer appear are reported so the list can shrink.
//
// Usage: node scripts/check-npm-audit.mjs <npm-audit.json> <accepted.json>
import { readFileSync } from 'node:fs';

const [auditPath, acceptedPath] = process.argv.slice(2);
if (!auditPath || !acceptedPath) {
  console.error('usage: check-npm-audit.mjs <npm-audit.json> <accepted.json>');
  process.exit(2);
}
const audit = JSON.parse(readFileSync(auditPath, 'utf8'));
const accepted = JSON.parse(readFileSync(acceptedPath, 'utf8'));
if (!audit.vulnerabilities || !audit.metadata) {
  console.error('Not an npm audit --json report (npm audit itself may have failed).');
  process.exit(2);
}
const acceptedIds = new Map(accepted.advisories.map((a) => [a.ghsa, a]));

const found = new Map();
for (const [pkg, vuln] of Object.entries(audit.vulnerabilities)) {
  for (const via of vuln.via) {
    if (typeof via !== 'object') continue;
    const ghsa = via.url.split('/').pop();
    found.set(ghsa, { pkg, severity: via.severity, title: via.title });
  }
}

let failed = false;
for (const [ghsa, f] of found) {
  const ok = acceptedIds.has(ghsa) && f.severity !== 'critical';
  if (!ok) failed = true;
  console.log(
    `${ok ? 'accepted' : 'NEW     '} ${f.severity.padEnd(8)} ${ghsa} ${f.pkg}: ${f.title}`,
  );
}
for (const ghsa of acceptedIds.keys()) {
  if (!found.has(ghsa)) console.log(`resolved          ${ghsa} (remove from the accepted list)`);
}
console.log(`totals: ${JSON.stringify(audit.metadata.vulnerabilities)}`);
if (failed) {
  console.error(
    'Unreviewed or critical advisories found. Investigate before accepting (docs/SECURITY.md).',
  );
  process.exit(1);
}
