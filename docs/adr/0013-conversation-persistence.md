# ADR-0013: Conversation persistence, storage tiers, retention and deletion

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) Covers owner decision D-4 and the three-tier
storage direction (storage Option C, O-6 scope, O-12). History is **not** memory (M4). Access to
history is governed by ADR-0014, which must be approved first. M1A implements §1–§7 (server warm tier
foundation) and the tier **interfaces**; M1B implements §8–§13. Authoritative M1 specification:
`milestones/M1.md`; design detail and alternatives: `proposals/m1-harness-architecture.md` §9.

Revision history: rev. 1 (2026-12-14, `388ab06`; WAL replaced by the rollback journal in `79977da`).
Rev. 2 (this text) folds the 2026-12-15 revision note (`b062215`) into the decision and resolves record
authority, deletion propagation, offline stale data, revocation, storage limits and archive failure
recovery (§8–§13). **Schema revision addendum (2026-12-15, owner-authorised *KI-035 schema migration 2*):**
persisted ordering sequences, schema version 2 — see *Schema revision addendum* at the end; it amends §2.

## Context
- M1 stores conversations on the server (source of truth). No new service; no new dependency.
- Owner decision D-4 (2026-12-14): history is kept **until explicitly deleted**, with delete-one and
  delete-all controls, and deletion limitations documented accurately.
- VERIFIED FACT (Python 3.14 `sqlite3` docs): `autocommit` "currently defaults to
  LEGACY_TRANSACTION_CONTROL. The default will change to False in a future Python release". A
  connection used from another thread raises `ProgrammingError` unless `check_same_thread=False`, in
  which case "write operations may need to be serialized by the user".
- VERIFIED FACT (sqlite.org `wal.html`; context for rejecting WAL): in WAL mode "the changes are appended into a separate WAL
  file"; a checkpoint "does not normally truncate the WAL file … it merely causes SQLite to start
  overwriting the WAL file from the beginning"; the WAL file is deleted when the last connection
  closes cleanly. A WAL-reset corruption bug is "fixed in version 3.51.3 (2026-03-13) and later".
- VERIFIED FACT (sqlite.org `lang_vacuum.html`): "Running VACUUM will clean the database of all traces
  of deleted content", as "an alternative to setting PRAGMA secure_delete=ON". It needs up to about
  twice the database size in free space.
- From a summary of `pragma.html` (not quoted verbatim, re-check before implementation):
  `secure_delete=ON` overwrites deleted content with zeros in ordinary tables; `FAST` leaves traces on
  freelist pages; FTS shadow tables are not covered; the default is compile-time, normally off.
- MEASURED (CI container job, spike run [49473104227](https://github.com/dlroqa/Aura/actions/runs/49473104227),
  image `python:3.14-slim-bookworm`): Python 3.14.11 linked to **SQLite 3.40.1** (Debian bookworm's
  system library), compiled with `SECURE_DELETE` (default `secure_delete` = 1), FTS3/4/5 enabled.
  **3.40.1 predates the 3.51.3 WAL-reset fix**, so WAL mode is not used (decision 1). Local
  preflight (uv's Python 3.14.6) had SQLite 3.53.1 with `secure_delete` 0: the two environments
  differ, so tests must set every pragma explicitly and the container is the reference.

## Decision
1. **Storage:** one SQLite file in the existing `aura-data` volume, stdlib `sqlite3`, **rollback
   journal (`journal_mode=DELETE`), not WAL**, `autocommit=False`, `PRAGMA secure_delete=ON` and
   `foreign_keys=ON` set explicitly on every connection. A single connection used from one worker
   thread (single owner, low concurrency; WAL's concurrent readers are not needed). Start-up reads
   the pragmas back and refuses to run if `journal_mode` is not `delete` or `secure_delete` is not 1.
   Alternative (not proposed): a newer SQLite through a different base image or a bundled wheel
   (another dependency); revisit only if measured contention requires WAL.
2. **Schema** (version table + ordered SQL migrations, no ORM): `conversations` (id, created, updated,
   title, profile_id) and `messages` (id, conversation_id → cascade, role, content, status
   `complete | partial | cancelled | failed`, created, profile_id, model, finish_reason, device_id).
   No full-text index (FTS shadow tables are outside `secure_delete`).
   Migrations are forward-only, each in one transaction, preceded by an automatic snapshot with the
   stdlib online backup API (`sqlite3.Connection.backup`, never a raw copy of the live file); start-up
   refuses a database whose schema is newer than the code (prevents a rollback from corrupting data).
   Rollback = previous image + pre-migration snapshot; data written after the migration is lost, and
   this is stated before any release that migrates.
3. **Retention:** kept until the owner deletes it (D-4). No automatic expiry in M1.
4. **Deletion:**
   - *Delete one conversation* (`sensitive`, ADR-0014): delete its rows in one transaction
     (`secure_delete` zeroes the freed content in the database file).
   - *Delete all* (`admin` with user-presence proof, ADR-0014): delete all rows, then `VACUUM`. The
     response reports completion only after both succeed.
   - Both refuse while a turn of an affected conversation is streaming (cancel first, then delete).
5. **What deletion means (KNOWN LIMITATION, shown in the UI and in `SECURITY.md`):** the content is
   removed from Aura's database file and cannot be retrieved through Aura. It is **not** a forensic
   guarantee:
   - the rollback journal of the deleting transaction held the original pages and is removed by
     unlinking, so their blocks may remain on disk (UNVERIFIED detail of SQLite's journal; re-read
     `atomiccommit.html` before implementation);
   - copies made before deletion survive: host or volume backups (for example Time Machine on the
     temporary MacBook Air), file-system snapshots, and the volume of any earlier host;
   - SSDs and copy-on-write file systems (APFS) may keep old physical blocks after SQLite overwrites
     them (ENGINEERING HYPOTHESIS; not testable by Aura);
   - a third-party provider keeps prompts under its own policy (part of D-1); Aura cannot delete them;
   - in M1A the client keeps only the open conversation in memory. From M1B the iPhone cache (§9) and
     the optional CloudKit archive (§10) are deleted as described in §11; a device that never
     reconnects keeps its class-A cache until it is wiped.
6. **Encryption at rest:** not in M1. Relies on host disk encryption (deployment requirement,
   `proposals/backend-hosting.md`). KNOWN LIMITATION.
7. **Logs** contain ids, timings and statuses only: no message content, no titles.

### Three tiers (M1B unless marked M1A)
8. **Tiers and authority.** Hot = bounded in-memory state only (server process: turn context, tool
   state, retrieval and internet results; iPhone process: open conversation, stream buffer, pending
   confirmations); never written to disk; size-capped (proposed 32 MiB server total, per-entry cap),
   TTL (turn state until the terminal event, retrieval 5 min, internet results 15 min), LRU; purged on
   restart, revocation and deletion of the related records. **Caps and the `HotStore` interface are
   M1A.** Warm = this ADR's server SQLite, the **only authority** for every record; each record has
   `id`, `version`, `updated_at`; M1B adds `preferences`, `memories` (basic, user-confirmed),
   `archive_index`, `tombstones` and a monotonically increasing `change_log`. Cold = optional archive
   (§10). One authoritative location per record at any time; the server always keeps at least an
   index row. Record states: `active` → `archiving` → `archived` (server stub: id, title, dates,
   CloudKit record name, checksum, size) → `restoring` → `active`; any → `deleted` (tombstone).
9. **iPhone cache (O-6 scope decided: M1B).** A separate small SQLite file in Application Support,
   `NSFileProtectionComplete`, excluded from backup, `PRAGMA secure_delete=ON` set and read back on
   every open (the simulator default is FAST: MEASURED, simulator SQLite 3.54.0, iOS run 49484208759;
   the device default is UNVERIFIED), closed on `protectedDataWillBecomeUnavailable`. Holds a
   preferences snapshot and recently viewed conversations only (proposed 20 conversations / 20 MiB,
   LRU; no memories). **Read-only and never authoritative:** filled read-through, refreshed by
   `GET /api/sync?since=<seq>`; tombstones applied before upserts; a sequence gap or schema mismatch
   drops and rebuilds it. **Offline stale data:** every cached item shows its last-sync time; items
   older than the maximum staleness (proposed 30 days, O-6p) are not shown and are deleted. This bound
   is client-enforced (KNOWN LIMITATION).
10. **Cold archive (O-5; optional; core never depends on it).** `ArchiveStore` interface with a null
   implementation (**M1A**). If O-5 chooses M1B and the iCloud entitlement is separately approved: the
   iPhone writes and reads **CloudKit records** in a custom zone `AuraArchive` of the user's private
   database (content fields in `encryptedValues`, behaviour UNVERIFIED until the spike). **Never a
   synchronised SQLite file; never iCloud Drive.** The server never receives iCloud credentials.
   Fallback if O-5 declines: defer to M4 or a server-side encrypted archive (needs its own decision).
11. **Deletion propagation.** Delete one: server deletes rows (`secure_delete`), writes a tombstone,
   purges hot entries; the initiating iPhone drops it from its cache at once, other devices at their
   next sync; an archived record stays `cold_delete_pending` (shown as "pending iCloud deletion")
   until an iPhone confirms the CloudKit deletion. Delete all: same for every record, then `VACUUM`,
   cache file deleted, `AuraArchive` zone deleted (one operation; declared in the SDK, behaviour
   verified in the spike). Turning the cold tier off offers "delete archived iCloud items" first.
12. **Revocation and storage limits.** On any `unauthorized` response, unpair or delete-all, the app
   deletes the cache file and clears hot state before showing pairing. Server: a soft budget (prompt
   the user) and a hard cap that refuses new writes with `storage_full` (507); **nothing is deleted
   silently**. iPhone cache: LRU within its cap. CloudKit quota errors (`CKErrorQuotaExceeded`,
   declared in the SDK) leave the warm copy intact and show archive as unavailable.
13. **Archive failure recovery.** Archiving is two-phase under a server lease (one iPhone at a time,
   expiring): iPhone fetches the bundle → writes the record → confirms record name + checksum →
   server replaces the content with the stub. Any failure or lease expiry leaves the warm copy
   intact and returns the record to `active`. Restore is the reverse; the server confirms
   rehydration before the iPhone deletes the record. A CloudKit record found for an `active` record is
   stale (server wins) and deleted during reconciliation. After a server restore from an older
   backup, missing stubs can be re-created from the zone listing.

## Consequences
- Delete-all pauses writes while `VACUUM` runs (single owner, small database: acceptable; measured in
  CI).
- Real conversational data remains NOT AUTHORISED (D-7); until then the database holds synthetic or
  diagnostic text only.

## Verification
- pytest: history survives restart; delete one / delete all remove rows; after deletion a byte search
  of the database file finds no canary string (synthetic) for both paths; delete refused while
  streaming; start-up refuses wrong `journal_mode`/`secure_delete`; no content in logs. Run in the
  container too (CI), because its SQLite differs from the test runner's.
- CI spike: container SQLite version and compile options recorded (done, run 49473104227).
- M1A: migration fixtures, pre-migration snapshot, newer-schema refusal, online-backup restore +
  `integrity_check`, hot-tier caps (`milestones/M1.md` A-9, A-10).
- M1B: tombstone ordering, gap rebuild, cache file protection/backup exclusion/`secure_delete`
  read-back, purge on 401, soft budget and hard cap, archive state machine against a fake
  `ArchiveStore` (B-A2…B-A4).
- Device M1-4 / M1-5 (M1A); D-B2, D-B3, D-B6 (M1B).

## Schema revision addendum — persisted ordering (schema version 2, KI-035)
Status: **APPROVED by the owner 2026-12-15** (*Owner authorization — KI-035 schema migration 2*). Amends
§2. Implemented as forward-only migration 2; migration 1 is unchanged.

**Problem (VERIFIED FACT).** Schema 1 ordered conversations by `updated_at` and messages by
`created_at` (millisecond ISO strings), with random UUIDs and the message role as tie-breakers. Writes
within one millisecond, or after the wall clock moved backwards, came back in the wrong order. CI run
[49667759542](https://github.com/dlroqa/Aura/actions/runs/49667759542) (`0ac6f35`) failed
`test_repository_round_trip_delete_one_and_delete_all` this way (KI-035).

**A. Decision.**
- `messages.seq` and `conversations.activity_seq`: `INTEGER NOT NULL CHECK (> 0)` in `STRICT` tables;
  unique indexes `messages_by_conversation_seq (conversation_id, seq)` (per-conversation retrieval) and
  `conversations_by_activity (activity_seq)` (history list). The schema-1 timestamp indexes are dropped.
- **One allocator for both tables**, in the same transaction as the write (single connection, single
  worker thread): `next = max(conversations.activity_seq) + 1`. Creating a conversation stores `next` as
  its `activity_seq`; inserting a message stores `next` as its `seq` and sets its conversation's
  `activity_seq` to the same value. Invariant: a conversation's `activity_seq` ≥ every `seq` of its
  messages, so one indexed `max()` is above every surviving value in both tables; empty and recently
  active conversations are ordered against each other on the same scale.
- Reads: history list `ORDER BY activity_seq DESC`; a conversation `ORDER BY seq`; context window
  `ORDER BY seq DESC LIMIT n`, returned oldest first.
- Timestamps remain actual wall-clock values for display and are never rewritten. UUIDs and API fields
  are unchanged; the sequence values are not exposed by the API.

**B. Backfill of existing rows (deterministic; best-effort where history is ambiguous).**
- Messages are ordered by `rowid`, i.e. the single writer's insertion order (one active turn per
  conversation; the user row is written at turn start, the assistant row at turn end). Exception that
  keeps turn relationships: an assistant row is never placed before the user row of the same
  `turn_id` (its key is raised to that user row). Then one sequence `1…M` is assigned.
- Empty conversations have no messages to place them, so they are placed by timestamp: after the last
  message whose running-maximum `created_at` is not later than the conversation's `created_at` (ties:
  `created_at`, then `rowid`). A conversation with messages takes its newest message's sequence.
- Limits (ENGINEERING HYPOTHESIS): `VACUUM` may renumber rowids of tables without an `INTEGER PRIMARY
  KEY` (documented by SQLite); in practice it copies rows in rowid order, preserving relative order, and
  only *delete all* ran `VACUUM` in schema 1 (after deleting every row). The position of an empty
  conversation relative to messages written in the same millisecond, or under a clock that moved
  backwards, cannot be recovered with certainty.

**C. Semantics.** These are internal ordering values, not synchronization cursors. After a deletion a
value may be reused; only the order of surviving rows is guaranteed. They are **not** the M1B cache
synchronization cursor or the deletion-propagation change log (§8–§11 keep their own requirements).

**D. Migration safeguards (migration 2).** The tables are rebuilt (SQLite cannot add a `NOT NULL` or
`UNIQUE` column in place): new tables are filled, the **child table is dropped before the parent** so no
`ON DELETE CASCADE` fires under `foreign_keys=ON`, and the rename rewrites the new child's `REFERENCES`
clause (SQLite ≥ 3.26 with `legacy_alter_table` off; container 3.40.1). Helper tables are `TEMP`, hold
ids, rowids and timestamps only (no content) and are dropped. Unchanged from §2: pre-migration online-backup
snapshot (0600 in a 0700 directory), one transaction including the `schema_version` update, refusal of a
newer schema, rollback journal, `secure_delete=ON` (the dropped pages are zeroed), `foreign_keys=ON`.
Added for every migration: `PRAGMA foreign_key_check` before commit (violations → rollback), and the
KI-033 rollback handling (a `SQLITE_FULL` that SQLite already rolled back is reported as itself, not as
"no transaction is active"). After a migration run that left free pages, a `VACUUM` returns them; a
`SQLITE_FULL` there is logged and not fatal (the migration is already committed; free pages are zeroed).

**E. Verification.** `tests/unit/test_ordering.py` (identical timestamps, backward clock, interleaved
activity, empty conversations, multi-turn order, `LIMIT` selection, context assembly, restart, deleting
the newest + `VACUUM`, delete all, backup/restore; all 15 fail on the schema-1 code at `0ac6f35`,
MEASURED locally), `tests/unit/test_migration_v2.py` (v1→v2 backfill with exact expected sequences,
constraints, indexes, rewritten foreign key, cascade and `secure_delete` after the rebuild, snapshot
identical to v1 by `iterdump`, restore-and-remigrate, `SQLITE_FULL` during migration, mid-migration
failure, foreign-key check), and `tests/container/storage_check.py` against the image's SQLite in CI.
