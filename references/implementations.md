# BHB implementations

Technical decisions and candidates that follow from specifications.md. The toolchain, interpreter through built-ins and includes, local development server, SQLite through PDO and test runner are in place. The remaining language features are still in design. Facts about Blood refer to commit a3db1a9d42d7fd0599e1c2976e04a060fa50b4a7 of https://github.com/anomalyco/blood (2026-12-29) or to release v0.0.26. They come from reading, except where this file says measured. They are collected in blood.md.

## Toolchain

- Implementation language: Blood.
- Pin one exact Blood compiler release (v0.0.26 at the time of writing) and upgrade only through the process under "Keeping up with Blood". Blood has no backward compatibility before 1.0, and in its first public week it removed or changed thousands of public API items.
- Blood requires Clang 16 or later, or libLLVM 18 or later, and a prebuilt Blood compiler from Anomaly. It targets macOS arm64 and Linux x86-64 and arm64; Windows is experimental.
- The toolchain lives inside the project; see "Project-level toolchain" below.

## Keeping up with Blood

The specification decides that BHB keeps a small scope and adds no features until Blood is predictable. This is the process that makes that workable.

### Project-level toolchain

Blood has its own version manager (a toolchain pin in workspace.blood, compilers in ~/.blood/toolchains, packages cached in ~/.cache/blood). BHB uses the pin but keeps the compiler and the Blood clone inside the project, so each BHB checkout carries exactly the Blood it was tested with. The caches are the one exception: Blood refuses a cache inside the checkout or its Git work tree, so BHB gives them a directory of their own outside it.

Layout (toolchain/ and vendor/ are git-ignored; bin/setup rebuilds toolchain/ on a fresh checkout, and bin/setup --source also rebuilds vendor/):

- toolchain.yaml (committed): the pinned version, the release tag's commit SHA, and the SHA-256 of every release asset BHB uses, copied at pin time rather than trusted from the release on each download.
- workspace.blood (committed): toolchain: "0.0.26", the same version as toolchain.yaml.
- package.lock (committed): Blood's lock of pkg/http and its four dependencies, built against the pinned tag.
- toolchain/v0.0.26/: the extracted release archive for this machine (about 133 MiB for macOS arm64). It includes the compiler, the precompiled std, and share/ with that release's UPGRADE.md, api-diff.txt, rewrite migrations and agent skill.
- toolchain/archives/: the downloaded archives themselves, kept so the toolchain can be rebuilt offline if a release ever disappears.
- vendor/blood.git: a bare clone of anomalyco/blood holding at least the pinned release tag. Release tags are cut on a production branch and are not on dev, so bin/setup --source fetches the tag explicitly.
- vendor/blood/: a worktree of the pinned tag from that clone, for reading std, packages, docs and the language guide at exactly the pinned version. Its AGENTS.md and CLAUDE.md are written for people changing Blood itself and do not apply to BHB.
- ~/.cache/bhb/blood/ (outside the project): Blood's package and build caches, used by no other project and safe to delete. Setting BHB_CACHE_DIR moves them to $BHB_CACHE_DIR/blood, for machines whose home folder has little space.

The wrapper script bin/blood is the only way the project runs Blood. It:

- checks that the toolchain binary reports the version in toolchain.yaml, and refuses otherwise;
- sets BLOOD_TOOLCHAIN=local so Blood never switches to another installed compiler;
- sets BLOOD_PKG_OFFICIAL_REPO to vendor/blood.git, so Blood's own packages (pkg/http, pkg/bsqlite) come from the local clone at the pinned tag (Blood's packages guide documents a clone's full path as a valid value);
- sets BLOOD_CACHE_DIR to the absolute path of ~/.cache/bhb/blood, or $BHB_CACHE_DIR/blood when that is set, which covers both the package cache and the build store, and unsets any inherited BLOOD_PKG_CACHE;
- sets BLOOD_OFFLINE=1, so builds and tests never reach the network. Running it with BHB_UPGRADE=1 lifts that for an upgrade, and for the first package fetch into an empty cache: Blood refuses that fetch offline even though the packages come from vendor/blood.git.

The test harness, the benchmarks and any coding agent call bin/blood, never a blood found on PATH.

Agents working on BHB read the language guide and skill from vendor/blood (docs/guide, skills/blood) and toolchain/v0.0.26/share, never from the live GitHub repository or from memory. Blood's documentation changes with every release, and models know essentially no Blood.

Host requirement: Clang 16 or later. This machine has Apple clang 21.

Checked on 2026-12-29 on macOS arm64: the release archive runs from the project directory with these settings, bsqlite installs from the bare clone at the pinned commit, and nothing is written to ~/.blood or ~/.cache/blood. The archive's SHA-256 matches the release. No build provenance is published for it, so the hash proves only that the file is the one Anomaly released.

Checked again on 2026-12-30 on Ubuntu 26.04 x86-64 with Clang 21.1.8: bin/setup --source, the first package fetch and a release build worked unchanged. The build took 80 seconds on a fanless four-core machine. That machine's home folder is meant for configuration only, so runs there set BHB_CACHE_DIR to a folder on its data drive. The cache held 294 MiB after one release build.

### Patching Blood locally

Blood refuses outside pull requests, so a bug BHB cannot work around might stay unfixed upstream for a while.

- First, report it upstream as an issue (issues are accepted) and work around it in BHB's host adapters.
- If a Blood package must be patched, commit the fix on a local branch in vendor/blood.git and point that one dependency at it with a Git source (url set to the clone's file:// path, rev set to the patched commit, path set to the package folder). Record every patch, with its upstream issue, in implementations.md. Rebase or drop each patch at every upgrade.
- Never patch the compiler itself. Rebuilding it requires Anomaly's prebuilt seed compiler and the full self-hosting build, which is far outside BHB's scope.

### Cadence

- Upgrade Blood on a fixed schedule, for example every two weeks, not on every release. Blood shipped one release a day in its first week.
- Upgrade immediately, outside the schedule, when a Blood security advisory affects the ownership checker or a module BHB uses.
- Skipping releases is fine. Upgrade straight to the newest release and apply the rewrite rules of every release in between.

### Procedure for one upgrade

1. Fetch the new release tag into vendor/blood.git, download the release archive, check its SHA-256 against the release's SHA256SUMS.txt, then record the hashes and the tag's commit in toolchain.yaml and update workspace.blood. This step alone runs with network access.
2. Read UPGRADE.md and api-diff.txt of every release since the pinned one (shipped in each archive's share/), especially the Breaking sections, and note the items that touch modules BHB uses.
3. Run blood pkg update, then blood rewrite with the migrations those releases ship.
4. Fix what remains by hand, inside the host adapter modules wherever possible (see below).
5. Run the whole tests.yaml suite, the PHP oracle check and a fixed-length fuzzing run. All three must pass before the upgrade lands.
6. Record the release's api-diff counts for the modules BHB uses. Those counts are the evidence for the predictability criteria in specifications.md.
7. Run both benchmarks (see Benchmarks) and record the results. Investigate any slowdown above 10% before the upgrade lands.
8. Land the upgrade as a single commit, separate from any other change, with a message such as "upgrade blood to v0.0.30". It contains toolchain.yaml, workspace.blood, package.lock and the code changes. Git history is then the upgrade log.

### Keeping the Blood surface small

- All use of Blood's std and pkg modules goes through a few BHB host modules, starting with src/host.blood for arguments, files and standard streams; HTTP and SQLite get their own. The interpreter core depends only on those and on basic language features. A breaking change in Blood then lands in one adapter instead of across the interpreter.
- Write the interpreter core with Blood's plainest features: structs, enums, match, functions, Vec, OrderedMap, Bytes. Avoid compile-time code generation, custom derives, and effects beyond what the host modules need. Those are the parts most likely to change.
- The Blood modules BHB uses define which api-diff entries count for the predictability criteria. Planned list for the first version, to be corrected once code exists:
  - std collections (Vec, std.SecureMap), std.bytes, std/text/float.blood (shortest round-trip floats), std file system and clock services
  - pkg/http (local server only)
  - pkg/bsqlite

### Keeping the tests independent of Blood

- Write the test harness in Python, run with uv, not in Blood. A Blood upgrade must never be able to break the thing that checks the upgrade.
- tests.yaml never mentions Blood. It describes BHB's behavior only, so it stays valid across upgrades and across a possible future change of implementation language.

## First slice

The first milestone renders bench/table.bhb. Parsing covers template text and code islands, escaped output, echo, comments, variables and assignments, scalar values, arithmetic, string concatenation and simple interpolation including one array level.

- Lists and ordered maps support nested assignment, compound assignment, append, unset, isset and empty.
- Expressions include comparison, short-circuit logic, and, or, xor, conditional expressions, null coalescing and assignment, prefix and postfix increment and decrement, and strict match.
- if, elseif, else, while, for and foreach by value accept braced and alternative template syntax. break and continue accept literal loop levels.
- The second milestone adds the string, HTML, URL, array and JSON sections of Built-in functions for the first version in specifications.md. It also adds include, require, include_once, require_once, bare return and exit without an argument.
- The third milestone adds a loopback web server, mutable $_GET, $_POST and $_SERVER arrays, request_body(), header() and http_response_code(). Under run, these arrays and the body start empty. The CLI writes only the rendered body.
- The fourth milestone adds file-backed SQLite through prepared PDO statements, positional and named parameters, associative fetches and transactions.
- User functions, exceptions, file and date functions and the remaining planned functions are refused at parse time with a message saying they are not implemented yet.

### Limits

- The memory estimate is 128 MiB per render. It includes the source, program, variable slots, registers, request strings, arrays, indexes and buffered output. Arrays are charged on creation, insertion, list promotion, indexing and separation. At loop boundaries the evaluator reclaims unreachable storage after at least 2 MiB of growth. The next interval scales with the live heap and shrinks as the memory limit approaches. Temporary tracing tables, allocator overhead and unused buffer capacity mean that this estimate can differ from process RSS. A single iteration can still hit the limit before the next collection.
- Parser frames, expression chains and nested blocks have a limit of 4,096. Parsing, evaluation, comparison and JSON traversal use loops. In release tests, 4,096 nested parentheses, unary operators, array literals and if blocks each ran successfully. Each failed with depth-limit at 4,097. JSON encoding accepts 512 nested containers. Decoding at PHP's default depth of 512 accepts 511 nested containers because the root takes one level. A render may suspend up to 4,096 callers for includes.
- Source and instruction costs accumulate across all files. Range checks the endpoint distance and step, computes the element count without overflowing signed integers and checks the estimated array size before allocation. Array traversal, sorting comparisons and JSON tokens count toward the step limit. String expansion checks the remaining budget before writing each span.
- SQL requests check elapsed time at method calls, after execution and every 256 rows. A 24-second budget leaves room for a five-second lock wait before the server kills a worker at 30 seconds. Each statement charges for SQL length, parameter count and returned cells. The memory estimate covers SQL, binding metadata, statement slots, buffered rows and a 1 MiB allowance per writer. Internal bsqlite allocations and execution inside one engine call have separate engine limits. See SQLite through bsqlite under Open points.
- The default is 20 million steps, counting dispatched instructions and additional work during traversal. A table render used 39,011 instructions on 2026-12-29. An empty infinite while loop stopped in about 60 ms on an Apple M4. A budget of 10 million steps initially interrupted the array growth fixture before its memory error. The higher limit leaves room for both tests and roughly 500 table renders worth of instructions.
- String construction and array separation charge extra steps for each 128 bytes of work. This limits repeated copying even when the copied values die quickly.

## Command line

bhb bench FILE --iterations N parses once, runs one untimed warmup like bench/render-loop.php, then times N fresh renders and reports milliseconds per render, output bytes and iterations. N must be positive.

bhb run FILE [--data DIR] holds the output back until the script ends. The application directory is the folder containing FILE.

bhb serve DIRECTORY [--port N] [--data DIR] binds 127.0.0.1 on port 8080 by default. Port 0 asks the operating system for a free port. The server prints the URL to standard error once bound. SIGINT and SIGTERM stop admission and drain the server. An unavailable port or an invalid directory gives a diagnostic and status 2. Both commands interpret an explicit relative data directory against the launching process's working directory. The default is data inside the application directory.

- Success: the body on standard output, nothing on standard error, exit status 0.
- BHB error: nothing on standard output, exit status 1, and one line on standard error, PATH:LINE: CATEGORY: MESSAGE. PATH is relative to the application directory. The categories follow tests.yaml, with path-outside-application-directory added for the include boundary. Example: index.bhb:1: undefined-variable: $nope is read before it is assigned
- Wrong usage, or a FILE that cannot be read: exit status 2 and a message on standard error starting with "bhb: ".
- Any other exit status is a bug in BHB. A Blood trap exits with 101.

## Interpreter shape

### Built-ins and includes

- The parser resolves built-in names and checks arity, including in unreachable code. PHP-order functions rearrange the argument register indices after compiling the arguments in written order. The evaluator checks types, allowing silent weak scalar conversions and rejecting conversions that warn or lose information. String operations use bytes, ASCII case conversion and non-overlapping matches. Array operations construct new lists or ordered maps and share nested arrays until a write. Sorting uses an index vector and the evaluator's comparison rules.
- JSON encoding supports the four specified flags combined with integer bitwise OR. json_parse and json_decode with a literal true use an explicit container stack, validate UTF-8 and Unicode escapes and build request arrays directly. Duplicate object keys keep their first position and last value. Integers outside the signed 64-bit range become floats. Invalid JSON stops the render with json-syntax.
- The CLI takes the folder of the entry file as the application directory. The parser records each literal include site. A work list resolves these sites relative to their containing files and parses all dependencies before execution, even in unreachable branches. All files share the variable slots and literal pool. The upper 32 bits of each source location identify its file and the lower 32 bits hold its line number.
- Include names must be relative UTF-8 paths to .bhb files, at most 4,096 bytes before and after normalization. Parent segments within the application are allowed. BHB walks the normalized path from an open application directory handle, refusing symbolic links at every step. It compares each directory's device and inode with those of data. The leaf must be a regular file. Blood requires std.os.Libc for directory handles. The only imported symbol in BHB is fchdir for SQLite.
- A missing include is a file-not-found error for both include and require. A blocked path gives path-outside-application-directory or include-from-data-directory. Each distinct device and inode pair has one program entry and one diagnostic path, using the first spelling encountered. The once forms skip previously entered files, including the entry file. Ordinary recursive inclusion fails with depth-limit. The evaluator uses a stack of return positions and resets all inclusion state between renders. Include expressions, return values and exit arguments are refused during parsing.

### Program and request state

- The parser compiles directly to a flat register program. Expression frames handle precedence and delimiters. A separate stack keeps blocks open across template tags. Forward branches are resolved when the corresponding block or lazy expression closes. A final pass preloads literal registers, skips inert nodes and combines simple variable and index reads.
- The evaluator borrows that immutable program. Each render starts with fresh variables, registers, string and array storage, step counter and output buffer. Each node names a source line and the next instruction. Branches can jump back into a loop or skip unevaluated operands. Output instructions distinguish raw echo, escaped echo and literal source spans.
- A PDO value or PDOStatement value holds a request-local index. Slots are never reused. The collector finds live statements in variables, foreach snapshots and nested arrays, then traces their bound scalar arrays and unread results. Dead statement slots drop SQL, bindings and results. A separate linear vector owns the open database connections and their directory descriptors. The evaluator drains it on every return path, including exit, errors and limits. Closing rolls back an unfinished transaction.
- A value is a small copyable enum. Strings and arrays use indices into request vectors. Those indices stay stable between collections. The Blood ownership checker cannot prove index validity, so the evaluator tests also run with collection forced on every loop back-edge.
- Only a jump from a loop body or continue to its next iteration can trigger collection. Expressions have finished at these points. The collector resets temporary registers to their initial values and retains each active foreach source and cursor, identified by whether the destination lies in that loop. A jump inside a match expression cannot trigger collection. An include is a statement, so every suspended caller is also between expressions. The collector records each suspended include position by file and retains the foreach snapshots surrounding those positions. Re-entering an active file is forbidden.
- A function call or an include as an operand could leave a temporary live in a suspended expression. Resetting the registers during a loop in that callee would lose the temporary. Before adding user functions, keep a separate register frame per activation and trace live caller registers, locals and arguments, or restrict collection to points where no such values exist.
- The collector starts with variables and active foreach snapshots. An iterative work list visits each live array once, including its values and keys. Each old index maps to one new index, preserving aliases. String literals keep fixed indices. The collector moves live buffers and rewrites all reachable indices before resuming execution. The secure indexes own their key bytes and store positions within an array, so moving an array does not invalidate its lookup index.
- A discarded string append into a variable creates an exclusive buffer. Later appends can grow it in place until a read can expose the value or another assignment replaces it. The compiler recognizes $s = $s . x when no intervening store can change $s. It also reuses the temporary result of a concatenation as the left operand of the next join.
- For the first four distinct identifier-like string keys of an array literal, the parser can prove that each insertion adds a field. It emits a direct insertion with an untrusted key. A repeated key, a dynamic or numeric key, or a fifth key goes through ordinary insertion for the rest of that literal.
- Arrays start as a vector of values with implicit keys. A gap, unset or non-list key adds parallel keys in insertion order. Up to four positions use a bounded scan. Larger maps have a std.SecureMap index. One random SipKey per process seeds the indexes, variable lookup and literal interning. Removal releases the key and leaves a skipped slot. After removal, maps with at least 32 slots and more than half their slots vacant are rebuilt in order. The greatest integer key is remembered across removal, and an append past PHP_INT_MAX fails.
- Copies share array storage until a write. Reading an array into a potentially escaping value marks it shared. Foreach retains its original snapshot and a cursor. Writing through a shared path shallow-copies each shared array along that path and marks its children shared. Other rows and strings stay in place. Direct key lookup and count can inspect a variable without marking its container shared.
- Every string value carries a flag saying whether its text comes from the source code. String literals set it, and joining strings (., .=, interpolation) keeps it only when every part has it. Everything else clears it: input, files, database results, conversions from other types, array keys and results of built-in functions. PDO's prepare refuses a string without the flag. The flag is invisible to scripts and does not affect comparison.
- Parsing finishes before anything runs, so unsupported features anywhere in the program are refused before the first statement.
- Output goes to one response buffer, which is sent only when the script ends normally or through exit. A bare return ends the current file, resuming the caller when there is one. An error discards the buffer. The CLI writes a diagnostic to standard error.
- When exception handling is added, the evaluator will need two separate failure paths for BHB exceptions, which try can catch, and fatal errors (language errors and limit hits), which pass through every try and finally without running them.
- Array keys follow PHP normalization: an integer-like string such as "1" becomes the integer 1, and integral floats and bools used as keys are converted. Null keys and fractional floats cause a type-error because PHP 8.6 reports a deprecation. String offsets are unsupported. Optional reads of a string with an integer or integer-like key give a type-error, while other string keys count as absent.
- Built-in functions live in one table mapping each canonical name to its host implementation. Familiar PHP names are entries in the same table, marked as aliases of a canonical entry, or as separate entries when their argument order or comparison differs. Names that cannot exist (sort, ksort) map to an error that names the replacement.
- tests/polyfill.php mirrors the canonical names that PHP lacks, for the PHP oracle. Familiar names need no polyfill because they are PHP's own functions. A future test should check the polyfill against the completed table.
- When closures are admitted (deferred until Blood is predictable), they will be data in the interpreter (a function reference plus copied captured values). They do not depend on Blood gaining storable closures.
- Map built-in exception types to a BHB-level throw mechanism in the evaluator, not to Blood's typed failures one for one.

## Safety mechanics

- One process per request is the main line of defence. A trap, a stack overflow, runaway memory or an endless loop costs that request only. See Local web server.
- The interpreter should still never trap. A trap loses the file and line of the BHB error, and bhb run and bhb bench have no parent process to report it. Use checked operations (checked_add, get_view instead of indexing and similar) throughout the evaluator, and turn every failure into a BHB error.
- The server's parent process must not trap, because a trap there still ends the server and drops every open request. Keep it small: it parses HTTP, maps paths, serves static files and passes requests on. It never parses or runs BHB code.
- Count steps, allocated bytes and call depth in the evaluator itself, so that these limits give a proper BHB error. The parent enforces the elapsed-time limit by ending the child.
- Confine file paths to the application's data directory. Open files relative to a directory handle, one path component at a time, refusing symbolic links (std.os has open_dir_at_nofollow and related calls), instead of checking a path string and then opening it. That avoids both spelling tricks on case-insensitive disks and links swapped in between check and use. Blood itself had advisories this month about writes through planted links (GHSA-hx98-jqvw-jc2w), so this deserves its own tests.
- To decide whether a file lies in the data directory (for serving and for include), compare the device and inode of its parent folders with those of the data directory, not path text.
- Treat any file whose real name ends in .bhb, in any letter case, as source: run it or refuse it, never serve it as a static file.

## SQLite

BHB uses Blood's pkg/bsqlite with a random SipKey. Both the CLI and the server use the same evaluator. The database engine reads and writes SQLite 3 files. No system SQLite library is linked.

- Only new PDO('sqlite:NAME') constructs a connection. PDO accepts prepare, beginTransaction, commit, rollBack and lastInsertId. Statements accept execute, fetch, fetchAll and rowCount. Method names are case-insensitive. Fetches require the associative mode, PDO::FETCH_ASSOC. The missing mode would mean FETCH_BOTH in PHP. Handles support identity and truth tests. Their numeric indices are invisible to scripts.
- A constructor checks the name and directory. It opens no database until needed. The request retains one read-only database at the end of the vector, after all writers. Each read checks the directory and file identities again. Reusing the reader for the same PDO connection and file saves an open and close on prepare and execute. Switching to another connection or starting a write pops and closes the reader first, so reader locks cannot block promotion to a writer. Each executed query still gets a fresh snapshot. Preparing a write, beginning a transaction or needing to create a missing database opens a checked writer, retained for that connection until request end. Later reads use that same writer. lastInsertId returns a string, initially "0". The underlying statement is prepared to validate SQL and arity, then prepared again for execution because the connection may have changed.
- One active bsqlite statement would block every other operation on the same connection. Instead execute drains it into request arrays and calls finish before returning. On failure it calls cancel. Each statement handle has its own cursor, change count and parameter snapshot. A partly read result stays stable across writes. fetch moves out one row and returns false at the end. fetchAll takes the remaining rows. Executing again resets the cursor and reuses the previous bindings if the argument is omitted.
- prepare checks the source flag before opening the database. A missing flag gives sql-not-from-source and suggests binding values. The SQL scanner skips strings, quoted identifiers and comments. Each ? gets one position. Each distinct :name gets one position in order of appearance. Repeated names use one value. A keyed execute argument accepts name and :name. A list uses zero-based positions. The prepared engine parameter count must agree. Numbered positions and other placeholder forms are refused. SQL nesting is capped at 128 parentheses. Scripts cannot change connection settings through PRAGMA or attach databases.
- PHP 8.6.1 and BHB bind every non-null parameter as text. True becomes "1" and false becomes "". SQLite then applies column affinity. Invalid UTF-8 parameters fail with database-error. Result integers and floats stay numeric, NULL becomes null and text and blobs become untrusted byte strings. Later columns overwrite earlier ones of the same name.
- Every open has a five-second busy timeout and retries busy opens every two milliseconds for up to five seconds. Foreign keys are on. Writers use WAL, converting an existing rollback-journal file on the first writable open. Read-only use leaves the journal mode alone. No synchronous setting is changed. beginTransaction uses BEGIN IMMEDIATE so concurrent readers that intend to write acquire their turn before reading. BHB sets UTC wall time before each execution.
- A database failure ends the request. The error keeps the bsqlite error value alongside its database-error category and message. Constraint errors identify the kind, including FOREIGN KEY, NOT NULL and UNIQUE. bsqlite supplies no offending column. A script cannot yet catch the error.

### Database paths

The data directory must already exist. A missing directory gives instructions to create it or pass --data DIR. Absolute paths, empty components, dot and parent components, URI options, embedded NULs and memory databases are refused. Each directory below the configured root is opened relative to its parent without following links. The main file and any -wal, -shm and -journal sidecars must be regular files with exactly one link.

bsqlite accepts only paths. BHB calls fchdir on the checked directory descriptor and passes only the leaf name to bsqlite. It walks the path again after opening and compares device and inode for the directory and existing file. Creation is lazy in bsqlite, so BHB rechecks after WAL setup too. A writer retains its directory descriptor for later operations and close. The application and data paths used during execution are absolute. Only the single-request process changes working directory. Running multiple evaluators on threads in one process would violate this assumption.

## Sessions (deferred; design kept for later)

- Store sessions in a dedicated table (for example bhb_sessions with id, data, expires_at) in a SQLite database in the data directory, through the same bsqlite layer as PDO. Either use a separate sessions.db or the application's own database; a separate file keeps session writes from contending with application writes.
- Serialize $_SESSION with BHB's own JSON encoding. It only ever holds BHB values, which have no objects, so PHP's serialize format is unnecessary.
- Generate session IDs from a cryptographically secure random source and compare them in constant time. Regenerate the ID on session_regenerate_id and delete the row on session_destroy.
- Delete expired rows opportunistically on session_start, with a bounded batch size, so no cleanup process is needed.

## JSON

- json_parse uses the lexical and Unicode helpers in std.json. Both JSON functions work directly with BHB values. json_encode follows these PHP rules
  - an array with keys 0 to n-1 in order becomes a JSON array; anything else becomes an object;
  - "/" is escaped unless JSON_UNESCAPED_SLASHES is given;
  - non-ASCII characters are escaped as \u sequences unless JSON_UNESCAPED_UNICODE is given;
  - floats use the shortest form that reads back to the same value (PHP's serialize_precision of -1); a float with an integral value prints without ".0" unless JSON_PRESERVE_ZERO_FRACTION is given.
- Blood's shortest round-trip float formatting (std/text/float.blood) covers the last point.

## Local web server (first version)

The parent runs pkg/http's BoundServer with a plain TCP listener and run_on_signals. It handles HTTP/1.x only. No TLS or HTTP/2 session is started. The parent never parses a template. Each dynamic request starts the same executable again and compiles the entry file and its includes from disk. A request can see edits on the next render.

### Routing and isolation

- Requests to / and paths ending in / select index.bhb. Other paths name files directly. The path is percent-decoded once, preserving literal plus signs. Empty segments, dot files, dot segments, encoded slashes, backslashes, colons, control bytes and segments ending in a dot or space are refused. The decoded relative path may use up to 4,096 UTF-8 bytes.
- The include directory walk opens every component relative to a directory descriptor with symbolic links disabled. It compares each parent directory with the configured data directory by device and inode. Startup also checks the application's ancestors. Non-ASCII URL components must match the name on disk byte for byte, checked in fixed-size directory chunks. Web requests require a regular file with one hard link. Any ASCII spelling of the .bhb extension selects execution. GET and HEAD serve other files up to 8 MiB using std.mime, falling back to application/octet-stream. Larger static files get 413.
- Eight WorkerPool jobs can run concurrently. Up to 64 additional jobs wait, with 503 on overflow. When all eight children are busy, a static GET or HEAD can receive an immediate reply from the reactor. This path closes the connection after the reply. The server accepts up to 128 connections and pauses admission at that limit.
- Each worker uses an absolute executable and application path. It starts the child in the configured data directory if it exists, otherwise in the application directory. The child receives only a private environment marker and needs both that marker and the private argument. The parent sets a 30-second child deadline. It aborts and reaps a child on a pipe error or oversized reply. Disconnects do not cancel an already running child. The parent uses raw pipe reads because the process output text API substitutes malformed UTF-8.
- Completed application requests log the method, up to 256 printable ASCII bytes of the path without the query, and status on standard error. Requests refused by pkg/http before dispatch can lack a log line. Error pages escape the category, file, line and message. A script error discards all output and headers. A crash, timeout or malformed response yields a fresh 500 page. This is a development server. Production mode remains deferred.

### Private protocol

- Both directions begin with the three ASCII bytes BHB and version byte 1. Integers and byte lengths are unsigned 32-bit big-endian. Each byte string has its own length. The receiver checks bounds before slicing, validates text fields and rejects trailing bytes.
- The request carries the absolute application directory, absolute data directory, relative script path, method, form flag, original target, request header block and raw body. The process deadline is enforced by the parent. The executable fixes the other limits for both sides.
- The reply carries the status, header count, name and value pairs and body. A status of zero introduces a diagnostic containing category, relative path, line and message. The parent validates headers again and limits the entire frame to 128 MiB plus 256 KiB. HEAD suppresses the body on the wire. Statuses 204 and 304 discard it before serialization to HTTP.

### Requests and responses

- The HTTP head limit is 64 KiB including the request line, with at most 128 headers. Oversized headers give 431 and an oversized target can give 414. A body over 8 MiB gives 413. Multipart forms give 415. Only POST with application/x-www-form-urlencoded fills $_POST. request_body() retains dechunked bytes for every content type.
- The parent checks at most 1,000 nonempty field pairs across the query and form together and at most 64 nested bracket levels per field. Excess gives 400 before spawning. The same field parser builds request arrays in the child. It handles plus signs, percent escapes, duplicate names, append indices, mixed scalar and array writes, malformed brackets and top-level dot and space conversion. Invalid percent escapes in form bodies remain literal. Blood rejects malformed escapes in a request target with 400 before dispatch.
- The compiler records slots for the three superglobals. They are writable like PHP arrays. Request strings and keys always enter the evaluator with the source flag clear. The collector traces the raw body independently of those variables and retains header storage in the memory estimate. $_SERVER uses loopback for REMOTE_ADDR, exposes the original URI and query, the resolved script name, method and headers, and omits HTTPS.
- The default content type is text/html with charset=UTF-8. header accepts a UTF-8 field line and an optional replacement boolean. It replaces matching names case-insensitively by default. Content-Type always has a single value. Location selects 302 unless the current status is 201 or in the 300 range. Header names must be HTTP tokens. Values reject invalid control bytes. Framing and connection headers belong to the server. Response headers have a 64 KiB budget including 64 bytes per entry.
- http_response_code returns the previous status and accepts a replacement from 100 through 599. An informational status must be followed by a final status of at least 200 before the HTTP response ends.

## Production (deferred until Blood is predictable; candidates)

- The local server hardened for production, behind Caddy or nginx for TLS, compression and static files. It already isolates requests in child processes; the parent still needs a process supervisor.
- CGI: the web server runs bhb once per request. Total isolation between requests and a match for PHP's share-nothing model. The local server's child process already works this way, so CGI is mostly a different way of passing the request in. The owner judged its tooling worse for development, which is why the local server comes first.
- FastCGI: Blood ships no FastCGI package, but the protocol is small. It keeps the process model while removing the startup cost.
- WebAssembly behind a host that speaks CGI over standard I/O. Strong sandboxing, but Blood's WASI target exposes only standard I/O, so files and file-based SQLite would need host-provided interfaces.

## Benchmarks

The specification decides that BHB aims to beat PHP on cold start and on escaped template rendering. The programs live in bench/.

### Rules

- Before timing, check that BHB and PHP produce byte-identical output for the benchmark files.
- Compare against current PHP 8 with opcache enabled. For rendering, report opcache with the JIT off and with the JIT on.
- Run on an otherwise idle machine. Report mean, standard deviation, minimum and maximum, plus machine, OS, PHP version and Blood version.
- Publish every result, including losses and benchmarks where PHP wins. Never quote one number without its comparison and conditions.
- Cold start is measured with hyperfine (-N, at least 5 warmup runs and 50 measured runs). Rendering is measured in process: bench/render-loop.php for PHP, bhb bench for BHB.

### 1. Cold start

- Programs: bench/hello.bhb and bench/hello.php (the same one line of text), and bench/table.bhb and bench/table.php (the rendering template below, run once).
- Commands: hyperfine -N --warmup 5 --runs 50 'bhb run bench/hello.bhb' 'php bench/hello.php', and the same for the table files.
- PHP baseline, measured 2026-12-29 on an Apple M4, macOS 27.3.1, PHP 8.6.1 (Homebrew):
  - php hello.php: 38.6 ms ± 0.6 ms, 24.3 MiB peak memory (40.2 ms and 27.2 MiB with opcache enabled for the CLI)
  - php table.php: 42.8 ms ± 1.1 ms, 24.9 MiB
- BHB's first slice, same machine and date, 50 runs: hello.bhb takes 1.3 ms ± 0.1 ms and 1.7 MiB, against 41.1 ms ± 0.7 ms and 24.3 MiB for PHP in the same run. The first milestone timings below supersede this baseline.
- Linux, measured 2026-12-30 on a fanless four-core x86-64 machine with Ubuntu 26.04 and PHP 8.5.4. Means of 50 runs after 5 warmups, timed from Python because hyperfine is not installed there: hello.bhb 0.9 ms ± 0.0, php hello.php 19.0 ms ± 0.2, php-cgi -q hello.php 21.0 ms ± 0.2, table.bhb 2.7 ms ± 0.1, php table.php 23.8 ms ± 0.2. For scale, sh took 0.6 ms, Perl 1.7 ms and Python 13.2 ms. PHP starts about twice as fast as on the M4, and BHB stays about 20 times as fast as PHP.
- Proposed target: hello.bhb under 5 ms and 5 MiB; table.bhb under 10 ms.
- Why BHB can win: PHP initializes its engine and compiled-in extensions on every start, about 38 ms here before any user code runs. A native BHB binary has nothing comparable to initialize. This matters for scripts and for CGI-style deployment, not against php-fpm, which keeps warm processes.

### 2. Escaped template rendering

- Programs: bench/table.bhb builds 1,000 rows and renders them as an HTML table with four escaped values per row (about 109 KB of output, 4,000 escapes, 1,000 number_format calls). bench/table.php is the same template written the way a careful PHP developer would, with htmlspecialchars around every value.
- Commands: php -d opcache.enable_cli=1 -d opcache.jit=disable bench/render-loop.php bench/table.php 300 (and with -d opcache.jit=tracing -d opcache.jit_buffer_size=64M); bhb bench bench/table.bhb --iterations 300.
- What a render includes: a fresh request state, building the rows, and producing the output, which is then discarded. Parsing is cached, as opcache caches compilation.
- PHP baseline, same machine and date, three runs each:
  - opcache off: 0.519 to 0.539 ms per render
  - opcache on, JIT off: 0.501 to 0.520 ms per render
  - opcache on, JIT tracing: 0.479 to 0.488 ms per render
- Proposed targets: first within 2x of PHP with opcache and the JIT off (1 ms per render), then faster than it.
- Why BHB can win: PHP calls htmlspecialchars as a function and allocates a new string for every value. BHB escapes inside the output node, writing straight into the response buffer. It is a hard target: PHP renders this table in about half a millisecond, and the rest of the evaluator has to stay close to Zend for the escaping advantage to show.

### Milestone 1 measurements

Measured on 2026-12-29, Apple M4, macOS 27.3.1, Blood v0.0.26 release build and PHP 8.6.1 with CLI opcache enabled. cmp verified both bodies before timing. Hello produced 14 bytes and the table produced 109,340 bytes.

In-process table rendering, three runs of 300 iterations, in milliseconds per render. The spread is the sample standard deviation of the three run means.

- BHB ran in 0.4718, 0.4736 and 0.4683 ms, averaging 0.4712 ± 0.0027 ms.
- PHP with JIT disabled ran in 0.513, 0.520 and 0.522 ms, averaging 0.5183 ± 0.0047 ms.
- PHP with tracing JIT and a 64 MiB JIT buffer ran in 0.478, 0.493 and 0.483 ms, averaging 0.4847 ± 0.0076 ms.

Cold start measured with hyperfine -N, five warmups and 50 runs, with PHP's default JIT setting.

- Hello averaged 1.1 ± 0.0 ms for BHB (1.1 to 1.3 ms, 1.8 MiB) and 39.8 ± 0.4 ms for PHP (39.1 to 40.7 ms, 27.2 MiB).
- Table averaged 1.7 ± 0.0 ms for BHB (1.6 to 1.8 ms, 3.1 MiB) and 45.3 ± 0.4 ms for PHP (44.3 to 46.7 ms, 27.9 MiB).

The earliest warmed BHB runs were slower than PHP, at 0.5310 to 0.5577 ms against PHP's 0.509 to 0.516 ms with JIT off. Blood's sampling profile pointed to repeated key normalization, key comparison and instruction dispatch. Interning literals, checking candidate numeric keys before parsing them and skipping inactive instructions reduced that work. The small final advantage over tracing JIT may vary with system load.

After adding collection and reusing exclusive string buffers, the same comparison was repeated with the earlier binary interleaved as a control. Each result covers three runs of 300 renders.

- Earlier BHB ran in 0.4757, 0.4682 and 0.4718 ms, averaging 0.4719 ± 0.0038 ms.
- Revised BHB ran in 0.4629, 0.4528 and 0.4540 ms, averaging 0.4566 ± 0.0055 ms.
- PHP with JIT disabled ran in 0.5130, 0.5110 and 0.5220 ms, averaging 0.5153 ± 0.0059 ms.
- PHP with tracing JIT ran in 0.4730, 0.4890 and 0.4880 ms, averaging 0.4833 ± 0.0090 ms.

Hello cold start over 50 runs stayed at 1.1 ± 0.0 ms and 1.8 MiB for both BHB builds. The earlier build ranged from 1.1 to 1.3 ms and the revised build from 1.1 to 1.2 ms. PHP with CLI opcache enabled averaged 40.0 ± 0.4 ms (39.2 to 41.0 ms, 27.2 MiB).

### Milestone 2 measurements

The same machine and commands produced identical 109,340-byte tables. Three interleaved runs of 300 renders each gave these times per render.

- The previous BHB binary took 0.5049, 0.4616 and 0.4602 ms.
- The second milestone took 0.4573, 0.4463 and 0.4453 ms.
- PHP with JIT disabled took 0.533, 0.504 and 0.506 ms.
- PHP with tracing JIT took 0.497, 0.475 and 0.487 ms.

Hello cold start averaged 1.2 ms for both BHB builds over 50 runs after five warmups. Memory rose from 1.8 to 1.9 MiB. PHP averaged 41.1 ms. The release sampling profile for 1,500 table renders still put instruction dispatch and HTML escaping first. A numeric comparison can go straight to number comparison without preparing an array traversal.

### Milestone 3 measurements

On 2026-12-29, Apple M4, macOS 27.3.1, Blood v0.0.26 release and PHP 8.6.1, cmp verified the identical 109,340-byte table. Three interleaved runs of 300 renders each gave these times per render.

- The previous BHB binary took 0.4529, 0.4505 and 0.4472 ms.
- The server-capable binary took 0.4521, 0.4537 and 0.4561 ms.
- PHP with CLI opcache enabled and JIT disabled took 0.530, 0.516 and 0.528 ms.
- PHP with CLI opcache enabled and tracing JIT took 0.483, 0.476 and 0.490 ms.

Hello cold start over 50 runs after five warmups measured 1.3 ms and 2.3 MiB, up 13.3% in time from the previous binary at a rounded 1.2 ms and 1.9 MiB. PHP took 40.6 ms and 27.2 MiB. The increase also appeared on an invocation without a template. The same executable must contain the HTTP parent and the interpreter. The release sampling profile for 1,500 renders still put instruction dispatch and HTML escaping first. Inlining key lookup and avoiding a lookup on the first insert kept the table close to its previous time.

Local HTTP testing used /usr/sbin/ab with 1,000 requests per run at concurrency 1, 8 and 32 in that order. Both servers ran on loopback with log output redirected. PHP used php -S with PHP_CLI_SERVER_WORKERS unset and CLI opcache off. Each line gives requests per second, rounded to the nearest integer. The static file contained 28 bytes of CSS.

- Static file, separate connections. BHB 7,597, 32,143 and 41,224. PHP 12,341, 36,256 and 36,310.
- Static file, -k. BHB 11,863, 44,918 and 51,159. PHP 14,969, 36,538 and 35,220.
- Hello, separate connections. BHB 670, 3,032 and 3,302. PHP 13,938, 30,942 and 30,953.
- Hello, -k. BHB 693, 3,215 and 3,382. PHP 14,054, 30,779 and 30,358.
- Table, separate connections. BHB 464, 2,242 and 2,396. PHP 1,378, 1,443 and 1,383.
- Table, -k. BHB 484, 2,343 and 2,433. PHP 1,384, 1,443 and 1,439.

All 36 runs completed without failed or non-2xx requests. With -k, ab counted 1,000 keep-alive responses per BHB run and zero for PHP. The child startup cost dominates small templates. Concurrent table rendering benefits from eight workers.

Six additional batches of 2,000 table requests with -k at concurrency 32 completed without failures. After each batch the parent had seven numbered descriptors and no children. Parent RSS went from 6,256 KiB after the first batch to 6,384 KiB after the last two. Pausing all eight children left 64 further requests waiting and returned 503 to eight more. A static request completed in 0.57 ms while all eight were paused. A separate stopped child hit the 30-second deadline and the next request succeeded.

### Milestone 4 measurements

Apple M4, macOS 27.3.1, Blood 0.0.26 and PHP 8.6.1. The table output matched all 109,340 bytes. Three runs of 300 renders each gave these milliseconds per render.

- Milestone 3 measured 0.4559, 0.4577 and 0.4554.
- Milestone 4 measured 0.4485, 0.4544 and 0.4481.
- PHP with CLI OPcache and JIT disabled measured 0.526, 0.528 and 0.530.
- PHP with tracing JIT and a 64 MiB JIT buffer measured 0.490, 0.483 and 0.496.

Two 150-run hyperfine batches in opposite order with ten warmups each gave mean hello.bhb cold starts of 1.343 ms before and 1.377 ms after linking SQLite. Median peak RSS went from 2,336 to 2,560 KiB. PHP averaged 40.92 ms in the first batch. Blood's release profile over 1,500 table renders put 17.3% of samples directly in the evaluator and 9.9% in HTML escaping. Compiling distinct literal fields directly and copying fixed HTML entities reduced the measured instruction count from 18.26 billion to 16.57 billion.

#### Cost of a database request

The following triples are in order of increasing table size. The databases held 1,000, 20,000 and 200,000 rows, occupying 36,864, 516,096 and 5,226,496 bytes. Each figure is the median of 30 loopback requests after two warmups, including a fresh child process and a new HTTP connection, in milliseconds.

- A lookup by primary key and one escaped title took 2.394, 2.351 and 2.342.
- A list of 50 escaped links ordered by descending primary key took 2.434, 2.401 and 2.415.
- A single parameterized insert returning the new ID took 15.930, 18.528 and 17.435.

A separate Blood probe timed each stage inside 25 fresh processes per setting. The same three sizes and order apply. A second experiment held an idle SQLite connection open after a read so the WAL and shared memory files were already present and bsqlite was not the final connection.

- With sidecars already present, checked writer opens took 0.167, 0.248 and 0.988 ms. Trusted opens took 0.169, 0.168 and 0.169 ms. The admission walk therefore cost about 0, 0.08 and 0.82 ms. Read-only opens took 0.173, 0.176 and 0.165 ms.
- Without the other connection, checked writer opens took 0.299, 0.356 and 1.164 ms. Closing a writer after a SELECT took 4.189, 4.257 and 4.352 ms. Closing a reader took 0.104, 0.091 and 0.086 ms.
- A one-row update with no other connection took 5.011, 5.162 and 5.252 ms. With shared files already present it took 0.634, 0.630 and 0.629 ms. The difference of roughly 4.4 to 4.6 ms estimates first-write WAL and shared memory setup including synchronization. It does not isolate individual system calls.
- With shared files present the same update under synchronous=NORMAL took 0.035, 0.035 and 0.036 ms. This puts the default commit flush near 0.60 ms. NORMAL was used only in the probe. It can lose recent commits on power failure.
- Final close after an update took 9.225, 9.304 and 9.227 ms with checkpoint and cleanup, versus about 0.008 ms with another connection. An explicit FULL checkpoint in separate runs took 4.257, 4.247 and 5.086 ms. The explicit checkpoint changes subsequent close costs, so these independent measurements are not additive.

#### Concurrency and file checks

Eight processes each ran 500 inserts, 500 updates and 250 deletes, in groups of 50 iterations per transaction. Starting once in WAL and once in rollback mode gave 2,000 surviving rows with the expected values each time. Both ended in WAL. The system sqlite3 integrity check returned ok. Eight processes each doing 50 read-modify-write transactions reached 400 in all three trials for each starting state of WAL, rollback journal and absent file. Alternating 80 BHB inserts with 80 PHP PDO inserts on one database preserved every intermediate count and the final integrity check passed.

Three truncations and ten single-bit changes were tried on copies of the 20,000-row file. No probe trapped or hung. The trusted writer refused the truncations but accepted three modified files, including one sqlite3 called malformed. Checked BHB opens rejected that file and the truncations with database-error. Two payload changes passed both checks. Structural verification cannot detect arbitrary changes to data.

### 3. Bloodbook over HTTP

Bloodbook is a contact directory with per-contact notes. The BHB and PHP applications in bench/crud share routes, HTML and CSS. Both use a separate setup step to build the schema, foreign key with cascading delete, indexes and sample data. This keeps DDL off read paths. Editing increments a revision even if the submitted values happen to be unchanged. The two apps are local examples without accounts or session protection.

Run uv run bench/crud.py after a release build. Measured on an Apple M4 with macOS 27.3.1, Blood 0.0.26 and PHP 8.6.1. The default run took 47.13 seconds. The harness started three servers on loopback with isolated copies of the app and independent WAL databases of 10,000 contacts and 20,000 notes. The BHB server used eight dynamic request slots. PHP-1 used the default php -S configuration. PHP-8 set PHP_CLI_SERVER_WORKERS=8. On this machine the original process also accepted requests, for nine PHP processes in all. Both PHP runs enabled CLI OPcache, disabled JIT, set file_update_protection to zero for the fresh copies and verified all ten application scripts in opcache_get_status.

The harness first compared response bodies byte for byte, including search and paging variants, Unicode and HTML escaping, validation errors and missing contacts. It checked the status and destination of each redirect and verified note creation, editing and cascading deletion. PHP closes single-row cursors after fetching. Leaving one active across a write produced locked database errors in the first concurrent PHP trial. BHB already drains a statement during execute.

ApacheBench used a fresh connection per request at concurrency 1 and 8. Each measurement used three rounds, rotating the starting server. Per round there were 1,200 requests for CSS, 320 for each of the 50-row list, detail, new form and JSON list, 80 for a name or company search for Silva with company sorting and 112 each for insert and update. The writes POST form data, expect 303 and do not follow the redirect. Every update targets contact 42. The runner checks actual redirect codes because ApacheBench counts 303 and 500 together as non-2xx. Each scenario ends with integrity_check, foreign_key_check, a contact count and a revision check. All passed.

#### Measured results

Each line gives server and concurrency, throughput mean ± sample standard deviation with minimum and maximum, median and 95th percentile latency in milliseconds, total errors and peak sampled RSS. Latencies are medians of the three per-round percentiles. RSS sums the parent and descendants visible to ps during load. It can miss short-lived processes and counts shared pages more than once, particularly for PHP workers and OPcache. Sampling and local traffic also consume CPU on the test machine.

- Static CSS
  - BHB at 1 averaged 7643.7 ± 149.3 requests/s (7481.6–7775.8), 0.1/0.1 ms, 0 errors, 4.8 MiB.
  - PHP-1 at 1 averaged 14781.5 ± 189.9 requests/s (14585.6–14964.6), 0.1/0.1 ms, 0 errors, 30.5 MiB.
  - PHP-8 at 1 averaged 2526.8 ± 25.0 requests/s (2504.5–2553.8), 0.4/0.4 ms, 0 errors, 98.1 MiB.
  - BHB at 8 averaged 27363.7 ± 1079.9 requests/s (26121.0–28074.1), 0.3/0.4 ms, 0 errors, 5.3 MiB.
  - PHP-1 at 8 averaged 34911.8 ± 329.7 requests/s (34553.3–35202.0), 0.2/0.2 ms, 0 errors, 30.6 MiB.
  - PHP-8 at 8 averaged 9194.8 ± 251.3 requests/s (8904.9–9348.3), 0.9/1.6 ms, 0 errors, 98.9 MiB.

- List
  - BHB at 1 averaged 301.1 ± 9.6 requests/s (289.9–306.7), 3.2/3.5 ms, 0 errors, 14.5 MiB.
  - PHP-1 at 1 averaged 1729.5 ± 51.2 requests/s (1673.6–1774.3), 0.5/0.6 ms, 0 errors, 30.6 MiB.
  - PHP-8 at 1 averaged 1082.3 ± 22.0 requests/s (1057.3–1098.4), 0.9/1.1 ms, 0 errors, 107.3 MiB.
  - BHB at 8 averaged 1388.6 ± 47.8 requests/s (1334.0–1422.8), 5.2/8.3 ms, 0 errors, 46.1 MiB.
  - PHP-1 at 8 averaged 1891.9 ± 208.7 requests/s (1651.1–2021.1), 3.8/4.5 ms, 0 errors, 30.6 MiB.
  - PHP-8 at 8 averaged 5006.4 ± 111.4 requests/s (4916.4–5131.1), 1.5/2.5 ms, 0 errors, 107.8 MiB.

- Search
  - BHB at 1 averaged 138.2 ± 1.9 requests/s (136.1–139.9), 7.2/7.6 ms, 0 errors, 12.8 MiB.
  - PHP-1 at 1 averaged 278.8 ± 0.9 requests/s (278.1–279.9), 3.6/3.7 ms, 0 errors, 30.6 MiB.
  - PHP-8 at 1 averaged 236.0 ± 4.1 requests/s (232.1–240.2), 4.2/4.7 ms, 0 errors, 108.4 MiB.
  - BHB at 8 averaged 705.9 ± 4.4 requests/s (700.8–709.0), 10.0/13.6 ms, 0 errors, 50.3 MiB.
  - PHP-1 at 8 averaged 286.7 ± 2.9 requests/s (284.3–289.9), 27.9/28.4 ms, 0 errors, 30.6 MiB.
  - PHP-8 at 8 averaged 1025.5 ± 265.0 requests/s (723.7–1219.9), 5.9/8.9 ms, 0 errors, 108.5 MiB.

- Detail
  - BHB at 1 averaged 358.5 ± 5.1 requests/s (352.7–361.8), 2.7/3.0 ms, 0 errors, 11.6 MiB.
  - PHP-1 at 1 averaged 1941.7 ± 324.9 requests/s (1572.2–2182.9), 0.4/0.5 ms, 0 errors, 30.7 MiB.
  - PHP-8 at 1 averaged 1424.0 ± 52.3 requests/s (1388.7–1484.2), 0.8/0.9 ms, 0 errors, 108.7 MiB.
  - BHB at 8 averaged 1544.7 ± 75.8 requests/s (1479.6–1628.0), 4.3/9.2 ms, 0 errors, 21.3 MiB.
  - PHP-1 at 8 averaged 2588.0 ± 26.0 requests/s (2566.8–2617.0), 2.9/3.5 ms, 0 errors, 30.7 MiB.
  - PHP-8 at 8 averaged 5572.7 ± 275.4 requests/s (5300.6–5851.3), 1.3/2.7 ms, 0 errors, 108.8 MiB.

- Form
  - BHB at 1 averaged 461.5 ± 4.3 requests/s (456.6–464.4), 2.1/2.3 ms, 0 errors, 8.7 MiB.
  - PHP-1 at 1 averaged 6502.2 ± 428.4 requests/s (6214.3–6994.5), 0.1/0.2 ms, 0 errors, 30.8 MiB.
  - PHP-8 at 1 averaged 2068.6 ± 62.6 requests/s (2030.6–2140.9), 0.5/0.5 ms, 0 errors, 108.9 MiB.
  - BHB at 8 averaged 1991.3 ± 28.8 requests/s (1968.0–2023.5), 3.6/5.8 ms, 0 errors, 17.3 MiB.
  - PHP-1 at 8 averaged 10539.3 ± 354.9 requests/s (10320.2–10948.8), 0.7/0.8 ms, 0 errors, 30.8 MiB.
  - PHP-8 at 8 averaged 7711.0 ± 160.3 requests/s (7529.4–7833.0), 1.0/1.7 ms, 0 errors, 108.9 MiB.

- JSON list
  - BHB at 1 averaged 304.9 ± 10.8 requests/s (292.7–312.9), 3.2/3.4 ms, 0 errors, 14.8 MiB.
  - PHP-1 at 1 averaged 1776.5 ± 29.1 requests/s (1742.9–1794.7), 0.5/0.6 ms, 0 errors, 30.8 MiB.
  - PHP-8 at 1 averaged 1184.2 ± 13.4 requests/s (1169.6–1196.0), 0.9/1.0 ms, 0 errors, 109.3 MiB.
  - BHB at 8 averaged 1438.6 ± 25.9 requests/s (1417.2–1467.3), 5.0/8.0 ms, 0 errors, 35.6 MiB.
  - PHP-1 at 8 averaged 2100.9 ± 51.9 requests/s (2054.0–2156.7), 3.6/4.3 ms, 0 errors, 30.8 MiB.
  - PHP-8 at 8 averaged 4331.8 ± 1384.6 requests/s (2744.0–5287.9), 1.4/2.6 ms, 0 errors, 109.4 MiB.

- Insert
  - BHB at 1 averaged 56.2 ± 1.2 requests/s (54.8–57.2), 17.1/21.9 ms, 0 errors, 12.4 MiB.
  - PHP-1 at 1 averaged 1459.8 ± 62.6 requests/s (1396.9–1522.1), 0.7/0.8 ms, 0 errors, 30.9 MiB.
  - PHP-8 at 1 averaged 1098.8 ± 42.5 requests/s (1049.7–1124.9), 1.0/1.1 ms, 0 errors, 110.5 MiB.
  - BHB at 8 averaged 281.2 ± 5.3 requests/s (275.2–285.0), 13.8/99.6 ms, 0 errors, 55.0 MiB.
  - PHP-1 at 8 averaged 1728.1 ± 87.7 requests/s (1643.1–1818.3), 4.5/5.3 ms, 0 errors, 30.9 MiB.
  - PHP-8 at 8 averaged 2486.9 ± 295.2 requests/s (2148.3–2690.2), 0.8/10.3 ms, 0 errors, 110.8 MiB.

- Update
  - BHB at 1 averaged 52.9 ± 0.6 requests/s (52.3–53.4), 18.8/22.0 ms, 0 errors, 12.7 MiB.
  - PHP-1 at 1 averaged 1395.8 ± 47.7 requests/s (1346.0–1441.1), 0.7/0.8 ms, 0 errors, 31.0 MiB.
  - PHP-8 at 1 averaged 1063.8 ± 30.6 requests/s (1038.2–1097.7), 1.0/1.1 ms, 0 errors, 110.8 MiB.
  - BHB at 8 averaged 292.6 ± 4.5 requests/s (287.7–296.4), 12.3/90.1 ms, 0 errors, 58.9 MiB.
  - PHP-1 at 8 averaged 1634.3 ± 36.0 requests/s (1603.0–1673.6), 4.7/5.5 ms, 0 errors, 31.0 MiB.
  - PHP-8 at 8 averaged 2882.8 ± 665.6 requests/s (2361.7–3632.6), 0.9/5.2 ms, 0 errors, 110.9 MiB.

PHP-8 won all dynamic scenarios at both concurrency levels. BHB served concurrent searches faster than PHP-1 and static CSS faster than PHP-8. PHP-1 won static CSS and the new form in both tests. BHB used less sampled memory than PHP-8, but concurrent lists and writes used more than PHP-1. These results compare local development servers. PHP reuses running interpreters and cached code. BHB starts an isolated process and recompiles the template and all its includes per request. Server logs go to a temporary file. Neither benchmark pays for network distance, TLS, authentication or session storage.

#### Writes with matching disk flushes

The write results above mostly compare durability settings, not BHB with PHP. On macOS PHP's SQLite flushes with fsync, which does not make the drive empty its cache. bsqlite uses an ordered barrier for each commit and a full flush (F_FULLFSYNC) around checkpoints. On this machine, medians over 60 writes were about 0.03 ms for fsync, 0.3 ms for the barrier and 4 ms for the full flush. Every request here closes the last connection, so every write pays for a checkpoint.

A later run of the same benchmark added PHP-8F: PHP-8 with PRAGMA checkpoint_fullfsync on, the closest SQLite setting to what bsqlite does. Commits still use the weaker fsync there. It is measured for writes only. Means in requests per second, three rounds, no errors:

- Insert at 1: BHB 55.4, PHP-1 1418.0, PHP-8 1087.9, PHP-8F 78.2.
- Insert at 8: BHB 277.2, PHP-1 1742.4, PHP-8 3079.0, PHP-8F 1494.5.
- Update at 1: BHB 54.0, PHP-1 1423.9, PHP-8 1110.5, PHP-8F 82.1.
- Update at 8: BHB 283.2, PHP-1 1647.5, PHP-8 3309.7, PHP-8F 1639.5.

With matching flushes PHP is about 1.4 to 1.5 times as fast as BHB one request at a time, instead of about 26 times. At concurrency 8 it stays five to six times as fast.

Clients that open a new connection for every request can run out of local ports after about 16,000 requests on macOS. It looks like a failed request but never reaches the server. Separate stress runs totalling 63,205 answered requests, 25,259 of them concurrent updates, had no other failures and passed integrity_check.

#### Linux

The same default run on 2026-12-30, on a fanless four-core x86-64 machine with Ubuntu 26.04, Blood 0.0.26 and PHP 8.5.4. It took 60 seconds. Every body, redirect and write check passed, and so did every integrity check. The machine is slower than the M4 and has half the cores, so the comparison that matters is between servers, not between machines. PHP-8F is identical to PHP-8 here, because SQLite's full flush setting only changes anything on Apple systems. Means in requests per second for BHB, PHP-1 and PHP-8:

- Static CSS at 1: 5,811, 7,646 and 6,538. At 8: 13,836, 14,706 and 11,519.
- List at 1: 219, 1,024 and 975. At 8: 465, 1,128 and 2,253.
- Search at 1: 84, 146 and 144. At 8: 159, 146 and 247.
- Detail at 1: 392, 2,011 and 1,795. At 8: 945, 2,197 and 3,970.
- Form at 1: 561, 3,894 and 3,453. At 8: 1,367, 5,356 and 7,951.
- JSON list at 1: 221, 1,148 and 1,059. At 8: 477, 1,245 and 2,416.
- Insert at 1: 122, 1,902 and 1,701. At 8: 73, 2,135 and 3,462.
- Update at 1: 114, 1,788 and 1,606. At 8: 74, 1,826 and 3,116.

One request at a time, PHP-1 is 4.7 to 6.9 times as fast as BHB on dynamic pages, slightly less than on the M4. BHB's detail and form pages are faster here than on the M4, while PHP's are slower, which suggests starting a process costs less on Linux than on macOS. With four cores, concurrency 8 only doubles throughput for both, and PHP-8 leads BHB by four to five times on lists, details and JSON. BHB again serves concurrent searches faster than PHP-1. Peak sampled memory was 7 to 76 MiB for BHB, 28 MiB for PHP-1 and 116 to 145 MiB for PHP-8.

Writes differ from macOS in two ways:

- Linux has no split between a weak and a full flush, yet PHP still writes about 16 times as fast as BHB one at a time, against about 26 times on macOS. Durability settings explain only part of the gap.
- BHB's writes get slower with concurrency. A separate run of 112 inserts at each level, BHB alone, gave 70, 121, 87 and 85 requests per second at concurrency 1, 2, 4 and 8, with 95th percentiles of 16, 22, 115 and 253 ms. The CPU was only 50 to 60% busy from concurrency 2 upwards, so the requests were mostly waiting. A Python connection kept open on the same database, which stops each request's close from copying the log back, raised single inserts to 96 per second but left the concurrent results unchanged. The likely cause is how writers wait for the lock, either in bsqlite or in BHB's 5-second busy timeout (src/database.blood). It has not been confirmed.

Single-insert results varied between 70 and 122 requests per second across runs.

#### Request costs before and after reader reuse

Temporary instrumented release builds timed 60 sequential loopback requests after five warmups each. The figures below are arithmetic means in milliseconds. In order they measure process launch through child input decoding, loading and compiling all source files, opening the database, preparing and executing queries including row conversion, remaining evaluation and rendering, closing databases, then the remaining HTTP and process overhead including client work and reaping. Small differences in the totals are rounding.

- List before reuse took 4.352 ms (1.451, 0.343, 0.835, 0.550, 0.125, 0.397, 0.649). After reuse it took 3.303 ms (1.358, 0.332, 0.272, 0.496, 0.111, 0.122, 0.612).
- Detail before reuse took 3.691 ms (1.348, 0.391, 0.815, 0.099, 0.101, 0.368, 0.568). After reuse it took 2.736 ms (1.301, 0.378, 0.267, 0.088, 0.091, 0.101, 0.510).
- Insert before reuse took 18.144 ms (1.491, 0.413, 2.195, 4.964, 0.049, 8.337, 0.694). After reuse it took 17.859 ms (1.448, 0.402, 2.141, 4.826, 0.048, 8.341, 0.654). The insert path opens a writer directly. The difference is ordinary timing variation.

Two queries previously opened and closed four readers. Sharing one within a request saved about 0.85 ms of database setup and teardown. No query results or database handles survive the request. The remaining large costs are process isolation for reads and durable commits plus final close for writes.

## Testing

- uv run tests/run.py checks a built BHB against the cases listed in tests/implemented.txt, and --all also tries the rest. The list only grows: a case goes in when it first passes.
- uv run tests/run.py --target php runs the oracle cases under the official php command.
- tests.yaml lists the expectations. Each case gives a BHB source and, where relevant, a request, and expects specific output, status, headers or error.
- Cases marked oracle: php also run under the official php command to confirm equal output. Before running PHP, the harness loads tests/polyfill.php first, sets date.timezone to UTC, rewrites each <?bhb tag to <?php and each <?= expr ?> to <?= html_escape(expr) ?>, matching BHB's escape-by-default rule.
- Cases with status deferred are kept for features postponed until Blood is predictable. The harness skips them.
- Fuzz the parser and evaluator with random and mutated programs to check the never-trap rule: every input ends in output or a BHB error, never a process exit.
- Linux is checked on a fanless x86-64 machine with Ubuntu 26.04, reached over SSH and used only for disposable runs, not development. Copy the tracked files over, set BHB_CACHE_DIR and UV_CACHE_DIR to its data drive, then build and run the suites. On 2026-12-30 every suite passed: 115 BHB cases, 74 oracle cases under PHP 8.5.4 and 39 Blood tests, along with uv run bench/crud.py --verify.

## Open points

Technical unknowns, listed so nobody builds on them unchecked. Decisions that belong to the owner are in specifications.md, under Open questions.

### First experiments (done 2026-12-29)

Throwaway programs built with Blood v0.0.26 on an Apple M4 with macOS. They were not repeated on Linux. Later Linux results are under Cold start and Bloodbook over HTTP.

- Toolchain setup works as designed; see Project-level toolchain.
- Cold start: a Blood hello-world takes 1.2 ms ± 0.3 ms and 1.5 MiB, against 1.1 ms for the same program in C and 38.9 ms for PHP. That leaves almost all of the 5 ms target for BHB's own work.
- Host stack: a minimal recursive evaluator handled a tree 200,000 levels deep and crashed at 400,000 (signal 11, not a trap), on the default 8 MiB stack. A real evaluator uses far more stack per level, so measure again with the real one before choosing the call-depth and expression-nesting limits.
- Child processes: 1.1 ms each, including start and output.
- Escaping: writing 1,000 rows of four escaped cells straight into a byte buffer takes 0.09 ms, against 0.36 ms for the equivalent PHP loop with htmlspecialchars. This covers only the output work, not evaluating the template, but it confirms the premise of the rendering benchmark.

### Interpreter

- The server refuses multiply linked web targets. CLI includes still allow hard-linked files. Two links to one file share the first path's directory for nested includes and the same once marker. PHP can treat them as separate paths. The current CLI assumes that the application directory and the identity of data remain stable for the duration of parsing.
- Sorts use a stable comparison sort. PHP's loose comparison can be non-transitive for heterogeneous values, so different sorting algorithms can order those inputs differently. Keep testing numeric conversions at the limits of 64-bit integers.
- Memory accounting estimates reserved storage. The collector currently runs only at loop back-edges. Check peak memory again as larger straight-line programs and additional built-ins become available. std.perf.heap_bytes() is cumulative and cannot measure the live set.
- Float output uses 14 significant digits. JSON uses shortest round-trip digits with PHP exponent formatting. number_format currently accepts precision from -18 to 18, matching the fixed precision range available in Blood. More differential testing is needed at rounding boundaries.
- Evaluation order can differ for expressions that both read and reassign a variable. For example, with $a initially 1, $a + ($a = 2) gives 3 in BHB and 4 on the current PHP CLI. Avoid depending on the order of those side effects.
- NAN: arithmetic can produce it, as in PHP, but converting it to a string (echo, <?= ... ?>, concatenation, interpolation) is a type-error, because PHP 8.5 and later warn there. INF converts without a warning in PHP and prints as INF or -INF.
- Modulo: operands must be whole numbers within the integer range, written as integers, floats or numeric strings. Anything else is a type-error. PHP warns or reports a deprecation for nearly all of these; the exception is a string just past the limit, such as '9223372036854775808', which PHP silently replaces with PHP_INT_MAX. BHB refuses it too, because the result would be wrong.
- Numeric strings and integer overflow: PHP 8's rules for comparing and converting numeric strings, and for turning integer overflow into floats, have many edge cases. Blood's arithmetic traps on overflow by default, so every BHB arithmetic operation uses checked operations and falls back to floats explicitly.

### SQLite through bsqlite

- PHP allows omitted parameters, generally leaving unbound slots NULL. BHB requires every slot, refuses extras and accepts only UTF-8 text inputs. FETCH_BOTH, arbitrary PRAGMAs, user-defined exceptions and session storage remain outside this subset. The foreign key fixture in tests.yaml needs try and catch. A Blood test checks the underlying error directly.
- Fetches currently buffer all rows during execute, including when a caller will read only one. Use LIMIT for bounded pages. An unbounded 200,000-row list stopped with memory-limit. Cross joins of that table with itself returned database-error within a second and the next HTTP request succeeded. The engine can allocate substantial temporary storage before yielding even one row. A projected cross join reached about 221 MiB RSS, beyond the evaluator's 128 MiB estimate. There is no public bsqlite interrupt hook or per-query memory budget. A single engine call can only be stopped externally by the server deadline. Consider an OS limit or an engine budget before production.
- The configured data directory must be private and stable. The descriptor walk and identity checks do not protect against a local user adding a hard link after admission. The public API exposes no database descriptor to compare directly. Check for a descriptor-based open at future Blood upgrades.
- bsqlite has gaps including recursive CTEs, RIGHT, FULL and NATURAL joins, REGEXP and some correlated subqueries. Error detail can be as short as "not found". Keep checked writer admission. The trusted variant skips B-tree and freelist verification and trusts secondary indexes. A damaged database may produce wrong rows and accept writes.

#### Keeping a database open between requests

An idle external SQLite connection reduced the Bloodbook insert mean from 17.859 to 5.142 ms. The query stage fell from 4.826 to 0.651 ms and final close from 8.341 to 0.017 ms. This was an experiment only. A second sqlite3 process could insert while the connection was idle, but changing journal mode to DELETE failed with database is locked until the idle connection closed. The WAL and shared memory files also stayed present. A developer replacing only the main file could leave the wrong sidecars beside it.

A future experiment could use a separate supervised child holding an idle connection to a specifically configured database, with no open transaction. It would have to detect replacement by device and inode, give up the connection on deletion or external maintenance, and preserve committed data through forced termination and recovery. No such child runs today. Retain the checked admission walk and normal durability settings until those guarantees are demonstrated.

### Local web server

- Decide whether to cancel work on a client disconnect. A running child currently finishes or hits its deadline. Range requests, static caching headers and production error handling remain future work.
- pkg/http rejects malformed percent escapes in the URL before the application can apply PHP field decoding. Its worker request has no peer address, so REMOTE_ADDR assumes the usual loopback client. Check these limits at each Blood upgrade.
- The directory walk assumes that the trusted application root and configured data directory are stable during a request. Before adding file writes, test concurrent replacement of directory entries and data directory creation.

### Testing

- On 2026-12-29 all 74 oracle cases, including the 4 deferred ones, gave the expected result under PHP 8.6.1. HTTP cases run under php-cgi with CGI environment variables, comparing status, headers and body; the rest run under the php command.
- The BHB runner uses a free loopback port per server case, issues real HTTP requests and stops the server in a finally block. The isolation cases use pgrep to identify a live child and send process signals. The listener check uses lsof. The CLI cases still run the binary directly.
- Which PHP version is the oracle? Runs so far used PHP 8.6.1. PHP changes details between versions (the JSON syntax error message changed recently, which is why that test checks the error code instead). Record the oracle's PHP version with each run, and treat tests.yaml as the authority when PHP versions disagree.
- Fuzzing: no fuzzer has been chosen. It must run against the bhb binary from outside (generating sources and checking that every run ends in output or a BHB error), so it does not depend on Blood having fuzzing support.
- Several tests.yaml cases use descriptive expectations (setup, requests, output_matches, files_after and others, defined in its conventions) that the harness implements case by case. It reports the ones it cannot check yet as skipped, with the reason.

