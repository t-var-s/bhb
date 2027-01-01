# What BHB needs to know about Blood

Distilled on 2026-12-29 from an examination of https://github.com/anomalyco/blood at commit a3db1a9d42d7fd0599e1c2976e04a060fa50b4a7 (dev), plus a targeted read of release v0.0.26 (commit 5e39bf1df33b6f948a10ad29dc8060682bf0233d). Everything comes from reading source, documentation and GitHub records. The v0.0.26 compiler has since been run for a few small experiments, recorded in implementations.md under First experiments. Refresh this file at each Blood upgrade; the design that follows from it is in implementations.md.

## What it is

- A pre-alpha systems language by Anomaly (the makers of opencode), MIT-licensed, public since 2026-12-22. The compiler front end is self-hosted; see the [current build requirements](../README.md#build).
- Real and large: about 3.7 million lines of Blood, half of them tests, with a standard library, HTTP, a SQLite implementation (bsqlite), a Lua interpreter and many command-line tools.
- Memory safety comes from compile-time ownership, with no garbage collector. Access to files, network, processes and so on is declared as capabilities and checked statically.
- Runs on macOS arm64 and Linux x86-64 and arm64. Windows is experimental.

## Why BHB starts from a value-only subset

- Full PHP needs shared mutable values (references, object handles), copy-on-write arrays, reference counts with prompt destructors, and cycle collection.
- Blood has no equivalents of Rust's Rc, RefCell or Weak, no copy-on-write, and closures that capture values cannot be stored ([ownership-spec rule 15](https://github.com/anomalyco/blood/blob/a3db1a9d42d7fd0599e1c2976e04a060fa50b4a7/docs/features/ownership-spec.md#L130-L138)). Its Shared handle is read-only unless it wraps a Mutex, and must be released explicitly ([std/sync/shared.blood](https://github.com/anomalyco/blood/blob/a3db1a9d42d7fd0599e1c2976e04a060fa50b4a7/std/sync/shared.blood#L132-L191)).
- Blood's own [Lua interpreter](https://github.com/anomalyco/blood/blob/a3db1a9d42d7fd0599e1c2976e04a060fa50b4a7/pkg/lua/types.blood#L577-L586) uses tables of integer handles. BHB also took this approach. Blood checks ownership of the tables. The interpreter must ensure that each handle still points to the right value.
- BHB gives scripts by-value arrays while sharing storage until a write. Its [collector](../src/collect.blood) moves live values and updates handles. The details are in [Program and request state](implementations.md#program-and-request-state).
- Leaving out PHP references and user-defined objects limits the ways scripts can share mutable state. Supporting them would raise questions about aliases, cycles and object lifetimes. The cost of doing so with the current interpreter is unknown.

## Risks accepted by choosing Blood

- The examination advised against Blood for a PHP runtime meant to be kept, and found it reasonable for a disposable, narrowly scoped experiment. BHB takes the narrow scope.
- Soundness is not established. Five ownership-checker advisories were published on 2026-12-28, four of them use-after-free accepted in safe code: [GHSA-3fm7-8g2x-5g6g](https://github.com/anomalyco/blood/security/advisories/GHSA-3fm7-8g2x-5g6g), [GHSA-7v7q-6j9q-867j](https://github.com/anomalyco/blood/security/advisories/GHSA-7v7q-6j9q-867j), [GHSA-g3q9-9p8c-499c](https://github.com/anomalyco/blood/security/advisories/GHSA-g3q9-9p8c-499c), [GHSA-grfh-x6xf-757m](https://github.com/anomalyco/blood/security/advisories/GHSA-grfh-x6xf-757m), and a read after return, [GHSA-8f2p-m5hr-pj66](https://github.com/anomalyco/blood/security/advisories/GHSA-8f2p-m5hr-pj66). SECURITY.md says the checker still accepts some unsafe programs and gives no list.
- Churn is extreme and is stated policy before 1.0. Releases v0.0.20 to v0.0.26 removed 2,026 and changed 3,137 public API items in six days, including silent changes of meaning.
- One release a day in the first week. Release tags sit on a production branch, not on dev.
- Outside pull requests are refused; issues are accepted. One account writes most of the code and merges almost all of it, largely through agents.
- Every build descends from a compiler binary that was never public. Linux binaries are unsigned and macOS binaries are signed ad hoc only.
- There is no language specification beyond the ownership rules, and coding models know essentially no Blood. Agents must read the guide of the pinned version.
- TLS and cryptography are labeled pre-alpha and unaudited by Anomaly.

## Upgrade to v0.0.30 on 2027-01-01

[Blood v0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30) fixes [a borrowed local outliving its backing storage](https://github.com/anomalyco/blood/security/advisories/GHSA-q6xh-4cr9-gqgc). This restarts the 30-day observation period. The new checker accepted BHB. Arm64 requires newer Clang for stack probes.

Counts below are removals, changes and additions in the published api-diff for each whole namespace, including submodules. These conservative counts include APIs BHB does not call.

- v0.0.27 — std 1/11/21, http 26/64/3, bsqlite 1/4/5. Grants now name the source. bsqlite needs Random and explicit seeding for SQL random functions.
- v0.0.28 — all three 0/0/0.
- v0.0.29 — std 3/31/160, http 0/19/2, bsqlite 0/6/0. The standalone scan benchmark now reads EXPLAIN rows through query_params because write_tsv_params changed its descriptor type. The macOS WAL default changed to NORMAL. BHB keeps per-commit flushes with FULL.
- v0.0.30 — all three 0/0/0.

## Facts the design depends on, at v0.0.26

- Traps: integer overflow, out-of-bounds indexing and division by zero trap by default. A trap in any HTTP handler ends the whole server process with status 101 and loses every open request ([pkg/http/README.md, Traps and recoverable failures](https://github.com/anomalyco/blood/blob/v0.0.26/pkg/http/README.md)).
- Stack overflow is not recoverable. Pool workers get 8 MiB stacks ([std/rt/sync.blood](https://github.com/anomalyco/blood/blob/v0.0.26/std/rt/sync.blood)).
- Caches must live outside the checkout. A BLOOD_PKG_CACHE or BLOOD_CACHE_DIR inside the project, or inside its enclosing Git work tree, is refused ([compiler/drive_core/paths.blood](https://github.com/anomalyco/blood/blob/v0.0.26/compiler/drive_core/paths.blood#L2088-L2100)).
- Child processes: std.sys offers children with piped input and output, timed reads and waits, and abort ([std/sys/process/capture.blood](https://github.com/anomalyco/blood/blob/v0.0.26/std/sys/process/capture.blood)).
- Memory counters: std.perf.heap_bytes() gives the bytes a thread has allocated so far. It is cumulative and never goes down, so it measures allocation, not live memory ([std/perf.blood](https://github.com/anomalyco/blood/blob/v0.0.26/std/perf.blood)).
- Maps: std.OrderedMap keeps insertion order but uses an unseeded hash that its documentation says must not receive untrusted keys. std.SecureMap uses seeded SipHash but keeps no order.
- pkg/http: the server listens on 127.0.0.1 by default, buffers request bodies up to 1 MiB by default, decodes urlencoded forms, and runs handlers from a poll loop. It has no documented static file server. std.mime maps file extensions to media types.
- bsqlite:
  - its clock is frozen at 2026-12-15 16:00:00 UTC until the caller sets it;
  - Database.set_busy_timeout exists and feeds the wait deadlines of its lock code; the default is no waiting. It does not cover opening a database, and it is not enough in rollback-journal mode (measured, see implementations.md);
  - query_params accepts ?, ?NNN and named parameters, with values passed by position;
  - values are Null, Int(i64), Real(f64), Text and Blob; changes() and last_insert_rowid() exist;
  - foreign keys are off by default on each connection, as in SQLite;
  - the default constructors use an all-zero hash key; the *_with_key variants take a random one, recommended when querying untrusted data;
  - only UTF-8 databases are supported;
  - concurrent writers in separate processes slowed down beyond two at a time on Linux, cause not yet confirmed (measured, see [Bloodbook over HTTP](benchmark-history.md#3-bloodbook-over-http));
  - the Bloodbook search takes about 1.4 times as long as in SQLite, a DEFAULT on an integer column slows scans that read it about 7 times in tables of six columns ([issue 13279](https://github.com/anomalyco/blood/issues/13279)), opening for writing costs more as the file grows, and v0.0.28 performs like v0.0.26 (measured, see [bsqlite without BHB](benchmark-history.md#5-bsqlite-without-bhb));
  - it is changing fast: 71 commits to pkg/bsqlite in the three days after v0.0.26, several cutting commit and WAL write costs, and releases v0.0.27 and v0.0.28 since v0.0.26.

## Where to read first

- docs/guide (14 short cards) and skills/blood, at the pinned version
- apps/bjq: a tree-walking evaluator with explicit depth limits
- pkg/lua: step, memory and depth limits with no capabilities
- pkg/bsqlite/README.md and pkg/http/README.md
