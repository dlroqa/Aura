# ADR-0013: Conversation history persistence, retention and deletion

Status: **PROPOSED (2026-12-14) — awaiting owner approval.** Covers owner decision D-4. History is
**not** memory (M4). Access to history is governed by ADR-0014, which must be approved first.

## Context
- M1 stores conversations on the server (source of truth). No new service; no new dependency.
- Owner decision D-4 (2026-12-14): history is kept **until explicitly deleted**, with delete-one and
  delete-all controls, and deletion limitations documented accurately.
- VERIFIED FACT (Python 3.14 `sqlite3` docs): `autocommit` "currently defaults to
  LEGACY_TRANSACTION_CONTROL. The default will change to False in a future Python release". A
  connection used from another thread raises `ProgrammingError` unless `check_same_thread=False`, in
  which case "write operations may need to be serialized by the user".
- VERIFIED FACT (sqlite.org `wal.html`): in WAL mode "the changes are appended into a separate WAL
  file"; a checkpoint "does not normally truncate the WAL file … it merely causes SQLite to start
  overwriting the WAL file from the beginning"; the WAL file is deleted when the last connection
  closes cleanly. A WAL-reset corruption bug is "fixed in version 3.51.3 (2026-03-13) and later".
- VERIFIED FACT (sqlite.org `lang_vacuum.html`): "Running VACUUM will clean the database of all traces
  of deleted content", as "an alternative to setting PRAGMA secure_delete=ON". It needs up to about
  twice the database size in free space.
- From a summary of `pragma.html` (not quoted verbatim, re-check before implementation):
  `secure_delete=ON` overwrites deleted content with zeros in ordinary tables; `FAST` leaves traces on
  freelist pages; FTS shadow tables are not covered; the default is compile-time, normally off.
- MEASURED (local preflight only): Python 3.14.6 with SQLite 3.53.1, `secure_delete` 0 by default.
  The **container's** SQLite version is measured in CI (spike), because it must be ≥ 3.51.3 for WAL.

## Decision
1. **Storage:** one SQLite file in the existing `aura-data` volume, stdlib `sqlite3`, WAL mode,
   `autocommit=False`, `PRAGMA secure_delete=ON`, `foreign_keys=ON`. One writer connection used from
   a single worker thread (writes serialised); readers on separate connections. Start-up refuses a
   SQLite version older than 3.51.3.
2. **Schema** (version table + ordered SQL migrations, no ORM): `conversations` (id, created, updated,
   title, profile_id) and `messages` (id, conversation_id → cascade, role, content, status
   `complete | partial | cancelled | failed`, created, profile_id, model, finish_reason, device_id).
   No full-text index (FTS shadow tables are outside `secure_delete`).
3. **Retention:** kept until the owner deletes it (D-4). No automatic expiry in M1.
4. **Deletion:**
   - *Delete one conversation* (`sensitive`, ADR-0014): delete its rows in one transaction, then
     `PRAGMA wal_checkpoint(TRUNCATE)`.
   - *Delete all* (`admin` with user-presence proof, ADR-0014): delete all rows, checkpoint, then
     `VACUUM`. The response reports completion only after these steps succeed.
   - Both refuse while a turn of an affected conversation is streaming (cancel first, then delete).
5. **What deletion means (KNOWN LIMITATION, shown in the UI and in `SECURITY.md`):** the content is
   removed from Aura's database and from its WAL after the checkpoint, and cannot be retrieved
   through Aura. It is **not** a forensic guarantee:
   - copies made before deletion survive: host or volume backups (for example Time Machine on the
     temporary MacBook Air), file-system snapshots, and the volume of any earlier host;
   - SSDs and copy-on-write file systems (APFS) may keep old physical blocks after SQLite overwrites
     them (ENGINEERING HYPOTHESIS; not testable by Aura);
   - a third-party provider keeps prompts under its own policy (part of D-1); Aura cannot delete them;
   - the client never stores history persistently (only the open conversation, in memory), so there
     is nothing to delete on the iPhone.
6. **Encryption at rest:** not in M1. Relies on host disk encryption (deployment requirement,
   `proposals/backend-hosting.md`). KNOWN LIMITATION.
7. **Logs** contain ids, timings and statuses only: no message content, no titles.

## Consequences
- Delete-all pauses writes while `VACUUM` runs (single owner, small database: acceptable; measured in
  CI).
- Real conversational data remains NOT AUTHORISED (D-7); until then the database holds synthetic or
  diagnostic text only.

## Verification
- pytest: history survives restart; delete one / delete all remove rows; after deletion a byte search
  of the database file **and** the WAL file finds no canary string (synthetic) for both paths;
  delete refused while streaming; old SQLite refused; no content in logs.
- CI spike: container SQLite version and compile options recorded.
- Device M1-4 / M1-5: history after force-quit; gone after delete and relaunch.
