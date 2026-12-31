# BHB implementations

Technical decisions and candidates that follow from specifications.md. The interpreter, experimental embedding interface, command line, development server and test tools share a pinned Blood release. Facts about Blood refer to commit a3db1a9d42d7fd0599e1c2976e04a060fa50b4a7 of https://github.com/anomalyco/blood (2026-12-29) or to release v0.0.26. They come from reading, except where this file says measured. They are collected in blood.md.

## Toolchain

- Implementation language: Blood.
- Pin one exact Blood compiler release (v0.0.26 at the time of writing) and upgrade only through the process under "Keeping up with Blood". Blood has no backward compatibility before 1.0, and in its first public week it removed or changed thousands of public API items.
- Blood requires Clang 16 or later, or libLLVM 18 or later, and a prebuilt Blood compiler from Anomaly. It targets macOS arm64 and Linux x86-64 and arm64; Windows is experimental.
- The toolchain lives inside the project; see "Project-level toolchain" below.

## Keeping up with Blood

The [feature freeze](specifications.md#scope) keeps the current behavior under maintenance. Keep the toolchain pinned and run the upgrade checks below.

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

Checked on macOS arm64: the release archive runs from the project directory with these settings, bsqlite installs from the bare clone at the pinned commit, and nothing is written to ~/.blood or ~/.cache/blood. The archive's SHA-256 matches the release. No build provenance is published for it, so the hash proves only that the file is the one Anomaly released.

Also checked on Ubuntu 26.04 x86-64 with Clang 21.1.8: bin/setup --source, the first package fetch and a release build worked unchanged. The build took 80 seconds on a fanless four-core machine. That machine's home folder is meant for configuration only, so runs there set BHB_CACHE_DIR to a folder on its data drive. The cache held 294 MiB after one release build.

### Reporting issues upstream

Start in the local issues/ directory. It is ignored by Git. Record the symptom in BHB, the version and platform, a minimal reproduction and the results. For a database issue, compare [Bloodbook over HTTP](benchmarks.md#bloodbook-and-sqlite) with [bsqlite without BHB](benchmark-history.md#5-bsqlite-without-bhb) to isolate the cause. Distinguish the version pinned by BHB from any other version tested separately.

Check the upstream tracker for the same cause. Prepare a comment with the new evidence if a report already exists, or draft a new issue. After posting to GitHub, keep the link with the local investigation. In tracked documents link to the public discussion and record which BHB test or measurement to repeat on upgrade. Keep unpublished hypotheses distinct from reported problems.

### Patching Blood locally

Blood refuses outside pull requests, so a bug BHB cannot work around might stay unfixed upstream for a while.

- First, [report it upstream](#reporting-issues-upstream) and work around it in BHB's host adapters.
- If a Blood package must be patched, commit the fix on a local branch in vendor/blood.git and point that one dependency at it with a Git source (url set to the clone's file:// path, rev set to the patched commit, path set to the package folder). Record every patch, with its upstream issue, in implementations.md. Rebase or drop each patch at every upgrade.
- Never patch the compiler itself. Rebuilding it requires Anomaly's prebuilt seed compiler and the full self-hosting build, which is far outside BHB's scope.

### Cadence

- Upgrade Blood on a fixed schedule, for example every two weeks, not on every release. Blood shipped one release a day in its first week.
- Upgrade immediately, outside the schedule, when a Blood security advisory affects the ownership checker or a module BHB uses.
- Skipping releases is fine. Upgrade straight to the newest release and apply the rewrite rules of every release in between.

### Procedure for one upgrade

1. Run the [invocation checks](benchmarks.md#invocation-checks) on the current release build to capture a baseline. Fetch the new release tag into vendor/blood.git, download the release archive, check its SHA-256 against the release's SHA256SUMS.txt, then record the hashes and the tag's commit in toolchain.yaml and update workspace.blood. This step alone runs with network access.
2. Read UPGRADE.md and api-diff.txt of every release since the pinned one (shipped in each archive's share/), especially the Breaking sections, and note the items that touch modules BHB uses.
3. Run bin/blood pkg update, then bin/blood rewrite with the migrations those releases ship.
4. Fix what remains by hand, inside the host adapter modules wherever possible (see below).
5. Rebuild in release mode. Run bin/blood check, bin/blood lint and all [correctness checks](../README.md#test), including the rebuilt timeline and Bloodbook hosts, the focused HTTP pass for PDO, recovery, Bloodbook verification, PHP reference cases and both fuzzers. Resolve failures and account for any skipped cases before landing the upgrade.
6. Record the release's api-diff counts for the modules BHB uses. Those counts are the evidence for the predictability criteria in specifications.md.
7. Repeat the invocation checks on the new build and compare with the baseline. Record cold start, warm calls, executable size and peak memory. Investigate sustained memory growth and reproducible regressions in representative workloads. Select extra measurements only for a relevant change or a specific regression.
8. Land the upgrade as a single commit, separate from any other change, with a message such as "upgrade blood to v0.0.30". It contains toolchain.yaml, workspace.blood, package.lock and the code changes. Git history is then the upgrade log.

### Keeping the Blood surface small

- All use of Blood's std and pkg modules goes through a few BHB host modules, starting with src/host.blood for files and cli/command.blood for arguments and standard streams. HTTP lives only in the bhb.cli package and SQLite gets its own modules. The interpreter core depends only on those and on basic language features. A breaking change in Blood then lands in one adapter instead of across the interpreter.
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
- The second milestone adds the string, HTML, URL, array and JSON sections of Built-in functions in specifications.md. It also adds include, require, include_once, require_once, bare return and exit without an argument.
- The third milestone adds a loopback web server, mutable $_GET, $_POST and $_SERVER arrays, request_body(), header() and http_response_code(). Under run, these arrays and the body start empty. The CLI writes only the rendered body.
- The fourth milestone adds file-backed SQLite through prepared PDO statements, positional and named parameters, associative fetches and transactions.
- Files can declare named functions at top level. Calls pass arguments by value, support constant defaults and return a value or null. Function bodies can cross template tags.
- File functions, UTC dates and times, type checks, integer parsing, numeric helpers raw value dumps and exceptions with try, catch, finally and throw are available.

### Limits

The defaults are a core technical decision of the implementation, not part of the specification, and can change as measurements improve:

- 20 million steps
- 128 MiB of estimated memory
- 30 seconds per request on the server
- 8 MiB per request body
- 1,000 input fields and 64 levels of field nesting
- 4,096 levels of expression and block nesting
- 4,096 simultaneous user function calls

How each one is counted:

- The memory estimate is 128 MiB per render. It includes the source, program, variable slots, registers, call frames, request strings, arrays, indexes and buffered output. Arrays are charged on creation, insertion, list promotion, indexing and separation. At loop boundaries the evaluator reclaims unreachable storage after at least 2 MiB of growth. The next interval scales with the live heap and shrinks as the memory limit approaches. Temporary tracing tables, allocator overhead and unused buffer capacity mean that this estimate can differ from process RSS. A single iteration can still hit the limit before the next collection.
- Parser frames, expression chains and nested blocks have a limit of 4,096. Parsing, evaluation, comparison and JSON traversal use loops. In release tests, 4,096 nested parentheses, unary operators, array literals and if blocks each ran successfully. Each failed with depth-limit at 4,097. JSON encoding accepts 512 nested containers. Decoding at PHP's default depth of 512 accepts 511 nested containers because the root takes one level. A render may suspend up to 4,096 callers for includes.
- The 4,096-call limit keeps a simple recursive countdown below 2 MiB of extra resident memory and 1 ms on the Apple M4. The release build took 0.2889 ms at 4,096 calls and 0.0001 ms at one call. Peak resident memory rose from 2,752,512 to 4,358,144 bytes, about 392 bytes and 71 ns per additional level including return. These are medians of five runs of a one-parameter countdown adding one on the way back, using bench with 300 iterations for time and /usr/bin/time -l with run for memory. Call 4,097 failed with depth-limit. The evaluator charges 128 bytes per active frame plus 48 per saved slot or register, including during collection. Wider frames can reach the memory limit first.
- Source and instruction costs accumulate across all files. Range checks the endpoint distance and step, computes the element count without overflowing signed integers and checks the estimated array size before allocation. Array traversal, sorting comparisons and JSON tokens count toward the step limit. String expansion checks the remaining budget before writing each span.
- SQL requests check elapsed time at method calls, after execution and every 256 rows. A 24-second budget leaves room for a five-second lock wait before the server kills a worker at 30 seconds. Each statement charges for SQL length, parameter count and returned cells. The memory estimate covers SQL, binding metadata, statement slots, buffered rows and a 1 MiB allowance per writer. Internal bsqlite allocations and execution inside one engine call have separate engine limits. See SQLite through bsqlite under Open points.
- The default is 20 million steps, counting dispatched instructions and additional work during traversal. A table render used 39,011 instructions. An empty infinite while loop stopped in about 60 ms on an Apple M4. A budget of 10 million steps initially interrupted the array growth fixture before its memory error. The higher limit leaves room for both tests and roughly 500 table renders worth of instructions.
- String construction and array separation charge extra steps for each 128 bytes of work. This limits repeated copying even when the copied values die quickly.

## Command line

bhb bench FILE --iterations N parses once, runs one untimed warmup like bench/render-loop.php, then times N fresh renders and reports milliseconds per render, output bytes and iterations. N must be positive.

bhb run FILE [--data DIR] holds the output back until the script ends. The application directory is the folder containing FILE.

bhb serve DIRECTORY [--port N] [--data DIR] binds 127.0.0.1 on port 8080 by default. Port 0 asks the operating system for a free port. The server waits for all eight database processes before binding the port and printing the URL to standard error. SIGINT and SIGTERM stop admission and drain the server. An unavailable port or an invalid directory gives a diagnostic and status 2. Both commands interpret an explicit relative data directory against the launching process's working directory. The default is data inside the application directory.

- Success: the body on standard output, nothing on standard error, exit status 0.
- BHB error: nothing on standard output, exit status 1, and one line on standard error, PATH:LINE: CATEGORY: MESSAGE. PATH is relative to the application directory. The categories follow tests.yaml, with path-outside-application-directory added for the include boundary. Example: index.bhb:1: undefined-variable: $nope is read before it is assigned
- Wrong usage, or a FILE that cannot be read: exit status 2 and a message on standard error starting with "bhb: ".
- Any other exit status is a bug in BHB. A Blood trap exits with 101.

## Interpreter shape

### Built-ins and includes

- The parser resolves built-in names and checks arity, including in unreachable code. PHP-order functions rearrange the argument register indices after compiling the arguments in written order. The evaluator checks types, allowing silent weak scalar conversions and rejecting conversions that warn or lose information. String operations use bytes, ASCII case conversion and non-overlapping matches. Array operations construct new lists or ordered maps and share nested arrays until a write. Sorting uses an index vector and the evaluator's comparison rules.
- is_array, is_string and is_int inspect the stored type. is_numeric also accepts decimal strings with surrounding ASCII whitespace. int_parse accepts integers or signed decimal text in the 64-bit range, with optional plus or minus, leading zeros and no whitespace. An array gives type-error and other invalid inputs give value-error.
- min and max take a nonempty array or several values. They compare with the evaluator's loose PHP ordering and preserve the selected type. With two arguments PHP 8.6 chooses the second on a tie for min and the first for max. Array and longer forms retain the first equal value. floor, ceil and round return floats, including negative zero. round compares the original magnitude with the decimal halfway point and rounds ties away from zero. Only the optional precision is supported.
- var_dump writes raw bytes to the response, including string keys and values. It walks arrays with a stack, prints byte lengths and uses the same shortest round-trip digits as JSON with uppercase exponents. PDO handles display as BHB(PDO) and BHB(PDOStatement). An exception shows only its class, for example BHB(ValueError).
- time reads whole Unix seconds from the host wall clock. date uses UTC and the same clock when the timestamp is absent or null. It divides signed seconds into days and nonnegative seconds within the day. The Gregorian calendar repeats every 146,097 days, so only the remainder enters Blood's civil calendar and the year gains 400 per full cycle. This covers the full signed 64-bit timestamp range. Unsupported ASCII letters are refused while parsing literal formats and at the call for computed formats. A backslash quotes the next byte and a final backslash emits a NUL as in PHP.
- JSON encoding supports the four specified flags combined with integer bitwise OR. json_parse and json_decode with a literal true use an explicit container stack, validate UTF-8 and Unicode escapes and build request arrays directly. Duplicate object keys keep their first position and last value. Integers outside the signed 64-bit range become floats. JSON failures raise JsonException with category json-syntax. The JSON_ERROR_ constants pair NONE, DEPTH, STATE_MISMATCH, CTRL_CHAR, SYNTAX, UTF8, INF_OR_NAN, UNSUPPORTED_TYPE and UTF16 with 0, 1, 2, 3, 4, 5, 7, 8 and 10 respectively.
- The CLI takes the folder of the entry file as the application directory. The parser records each literal include site. A work list resolves these sites relative to their containing files and parses all dependencies before execution, even in unreachable branches. All files share the top-level variable slots and literal pool. The upper 32 bits of each source location identify its file and the lower 32 bits hold its line number.
- Include names must be relative UTF-8 paths to .bhb files, at most 4,096 bytes before and after normalization. Parent segments within the application are allowed. BHB walks the normalized path from an open application directory handle, refusing symbolic links at every step. It compares each directory's device and inode with those of data. The leaf must be a regular file. Blood requires std.os.Libc for directory handles. The only imported symbol in BHB is fchdir for SQLite.
- A missing include is a file-not-found error for both include and require. A blocked path gives path-outside-application-directory or include-from-data-directory. Each distinct device and inode pair has one program entry and one diagnostic path, using the first spelling encountered. The once forms skip previously entered files, including the entry file. Repeating an ordinary include of a file with functions fails with duplicate-function. Other recursive inclusion fails with depth-limit. The evaluator uses a stack of return positions and resets all inclusion state between renders. Include expressions, includes in functions, return values outside functions and exit arguments are refused during parsing.

### User-defined functions

- Calls and declarations share a case-insensitive name index. A forward call makes an entry that a declaration fills in. Each file has a first declaration index for detecting repeated includes. Duplicate declarations, reserved names and declarations inside blocks fail during parsing. Once all files have been parsed, preparation checks every call for an unknown name or wrong argument count, including calls in unreachable code. The evaluator checks the declaring file has been entered before jumping to its body.
- A jump bypasses each declaration in the ordinary instruction stream. A call enters just after that jump. Parameters occupy the first local slots. A guard skips the instructions for a default when an argument was supplied, including null. The parser accepts only constant expressions for defaults. This constructs a new array on each use. The closing brace compiles to a bare return.
- Each function has its own variable index. Only $_GET, $_POST and $_SERVER reuse slots across scopes. Calls copy values, including the source flag on strings. Arrays keep their existing storage until a write separates them. A call can modify a superglobal, so preparation treats calls as stores when combining variable reads with key lookups or appends.
- The evaluator uses a vector of call frames. Entering a function saves and clears that function's local slots and exclusive string flags, then binds the arguments. All other slots remain in place. A return reads its result, restores the saved slots and registers, then writes the result at the call site and resumes at its successor. Restoring one frame is independent of delivering the result.

### Program and request state

- The parser compiles directly to a flat register program. Expression frames handle precedence and delimiters. A separate stack keeps blocks open across template tags. Forward branches are resolved when the corresponding block or lazy expression closes. A final pass preloads literal registers, skips inert nodes and combines simple variable and index reads.
- The evaluator borrows that immutable program. Each render starts with fresh variables, registers, string and array storage, step counter and output buffer. Each node names a source line and the next instruction. Branches can jump back into a loop or skip unevaluated operands. Output instructions distinguish raw echo, escaped echo and literal source spans. A direct field lookup with a literal identifier followed by output can run in one dispatch. Both steps still count and each keeps its source line for diagnostics.
- A PDO value or PDOStatement value holds a request-local index. Slots are never reused. The collector finds live statements in variables, foreach snapshots and nested arrays, then traces their bound scalar arrays and unread results. Dead statement slots drop SQL, bindings and results. The database service owns the connections and directory descriptors for the duration of the request.
- A value is a small copyable enum. Strings and arrays use indices into request vectors. Those indices stay stable between collections. The Blood ownership checker cannot prove index validity, so the evaluator tests also run with collection forced on every loop back-edge.
- Only a jump from a loop body or continue to its next iteration can trigger collection. The current expression has finished at these points. The collector resets temporary registers to their initial values and retains each active foreach source and cursor, identified by whether the destination lies in that loop. A jump inside a match expression cannot trigger collection. An include suspends its caller between expressions. The collector records each suspended include position by file and retains the foreach snapshots surrounding those positions. Re-entering an active file is forbidden.
- A call can suspend an unfinished expression. The parser records the start of that expression and preparation links the call to its enclosing foreach loops. Each frame saves the register prefix from the start of the expression to the call, including arguments, and each enclosing foreach source and cursor. This conservatively retains intermediate values in the prefix. It avoids copying unrelated statements or adding an offset calculation to ordinary register accesses. Recursion can overwrite those same registers. The collector relocates values in every saved frame before resetting the current registers.
- The Blood tests and uv run tests/generate.py --seed 731 --count 5000 exercise both normal collection and collection at every loop back-edge. The generator mixes ordinary calls, loops, recursion, suspended expressions, throws, catches, rethrows and exits through finally. It runs each program through PHP with tests/polyfill.php and compares both BHB outputs. A test-only run option, --collect-every-loop, selects a zero interval in the same binary without an environment variable or a second build.
- The collector starts with variables, saved frames and active foreach snapshots. An iterative work list visits each live array once, including its values and keys. Each old index maps to one new index, preserving aliases. String literals keep fixed indices. The collector moves live buffers and rewrites all reachable indices before resuming execution. The secure indexes own their key bytes and store positions within an array, so moving an array does not invalidate its lookup index.
- A discarded string append into a variable creates an exclusive buffer. Later appends can grow it in place until a read can expose the value or another assignment replaces it. The compiler recognizes $s = $s . x when no intervening store can change $s. It also reuses the temporary result of a concatenation as the left operand of the next join.
- For the first four distinct identifier-like string keys of an array literal, the parser can prove that each insertion adds a field. It emits a direct insertion with an untrusted key. A repeated key, a dynamic or numeric key, or a fifth key goes through ordinary insertion for the rest of that literal.
- Arrays start as a vector of values with implicit keys. A gap, unset or non-list key adds parallel keys in insertion order. Up to four positions use a bounded scan. Larger maps have a std.SecureMap index. One random SipKey per process seeds the indexes, variable lookup and literal interning. Removal releases the key and leaves a skipped slot. After removal, maps with at least 32 slots and more than half their slots vacant are rebuilt in order. The greatest integer key is remembered across removal, and an append past PHP_INT_MAX fails.
- Copies share array storage until a write. Reading an array into a potentially escaping value marks it shared. Foreach retains its original snapshot and a cursor. Writing through a shared path shallow-copies each shared array along that path and marks its children shared. Other rows and strings stay in place. Direct key lookup and count can inspect a variable without marking its container shared.
- Every string value carries a flag saying whether its text comes from the source code. String literals set it, and joining strings (., .=, interpolation) keeps it only when every part has it. Everything else clears it: input, files, database results, conversions from other types, array keys and results of built-in functions. PDO's prepare refuses a string without the flag. The flag is invisible to scripts and does not affect comparison.
- Parsing finishes before anything runs, so unsupported features anywhere in the program are refused before the first statement.
- Output goes to one response buffer, which is sent only when the script ends normally or through exit. A bare return ends the current function or, outside a function, the current file. An error discards the buffer. The CLI writes a diagnostic to standard error.
- Array keys follow PHP normalization: an integer-like string such as "1" becomes the integer 1, and integral floats and bools used as keys are converted. Null keys and fractional floats cause a type-error because PHP 8.6 reports a deprecation. String offsets are unsupported. Optional reads of a string with an integer or integer-like key give a type-error, while other string keys count as absent.
- Built-in functions live in one table mapping each canonical name to its host implementation. Familiar PHP names are entries in the same table, marked as aliases of a canonical entry, or as separate entries when their argument order or comparison differs. Names that cannot exist (sort, ksort) map to an error that names the replacement.
- tests/polyfill.php mirrors the canonical names that PHP lacks, for the PHP oracle. Familiar names need no polyfill because they are PHP's own functions. A future test should check the polyfill against the completed table.
- When closures are admitted (deferred until Blood is predictable), they will be data in the interpreter (a function reference plus copied captured values). They do not depend on Blood gaining storable closures.

### Exceptions

- The parser resolves built-in class names case-insensitively. Throwable is catch-only. Exception covers JsonException and RuntimeException, which also covers PDOException. Error covers TypeError, ValueError, UnhandledMatchError and ArithmeticError, which also covers DivisionByZeroError. A catch can list several classes separated by | and omit the variable.
- An exception value is an index into a request vector. It is truthy and compares by identity. The record stores its class, origin, diagnostic category, message, code and previous exception. The last three fields are available through getMessage, getCode and getPrevious. Message strings have no source mark. Throw accepts an expression and is itself an expression. Throwing any other value raises Error.
- Each try has a compiled list of catch targets, an optional finally target and a continuation. Entering a try pushes a handler with the current call and include depths. A throw restores the saved caller state and clears the active flags of exited includes, retaining their once flags. Only a handler still in the try body considers its catches, in source order. A handler in catch can still run its finally.
- Normal completion, a jump across protected blocks, a return and a throw all use the same iterative unwinder. It saves the pending action on the handler before entering finally. A return captures its value first and stops unwinding at its own call or file boundary. Break and continue carry a count of the regions they leave. They can target loops inside finally. Leaving finally that way or returning from finally is refused at parse time. A new exception escaping finally replaces a pending throw and appends the pending exception to its previous chain. Equal tails mean the chains overlap, so the link is skipped to avoid a cycle.
- The collector traces pending returns and throws alongside suspended callers and follows previous links iteratively. A handler counts as 128 bytes and an exception as 160 bytes in addition to its strings. Catch matching and chain traversal consume steps.
- The ordinary dispatch loop has no per-instruction check for exceptions. A Blood failure leaves dispatch. If a handler exists, the evaluator can turn the failure into a BHB value and resume at a catch or finally. Invalid operands and arguments raise TypeError or ValueError. Division and modulo by zero raise DivisionByZeroError. An unmatched value raises UnhandledMatchError. JSON raises JsonException. File operations raise RuntimeException and PDO raises PDOException, including when opening a database fails a path check.
- Language errors, refused features, failed includes and evaluator limits end evaluation without running catch or finally. The type-error category also covers three fatal refusals, namely string offsets, server-owned headers and header limits. Input validation precedes execution and final response validation follows it. Exit ends the response immediately. A caught failure preserves output and earlier side effects. Operations that borrow a buffer from a variable restore it before propagating a failure.
- An uncaught built-in failure retains its original category, line and message even after a rethrow. An uncaught script exception reports uncaught-exception at the constructor with the class and message. Diagnostic text uses replacement characters for malformed UTF-8 and is bounded to 64 KiB. The stored message remains available in full to a catch.

## Embedding

A Blood application loads a BHB file and calls its functions through the experimental interface in [src/embed.blood](../src/embed.blood). The [example host](../examples/host/README.md) uses only those items. The [embedding skill](../skills/bhb-embed/SKILL.md) documents them for agents.

### Why embed BHB

We started with standalone PHP-inspired pages. The [original Bloodbook list](../bench/crud/bhb/parts/list.bhb) reads request fields, chooses the search order and queries SQLite. Extracting the decision into a function let us test it with plain inputs. The page still had database access. Moving HTTP and SQL into [a Blood host](#a-host-that-owns-sqlite) let us give the function no grants at all.

The same interface handled three jobs. The timeline rule returned ranges, a transformation prepared values for a caller, and the invoice template rendered escaped HTML from supplied items while returning totals. The [embedding cases](tests.yaml) cover the inputs, results, diagnostics, includes, grants and reloads. Ordinary functions and arrays were enough for all three.

Bloodbook extended the approach to writes. A rule proposes changes and the application enforces its own constraints. Neither rule needed host callbacks. The [agent trials](../bench/trials/README.md) showed that an agent could change both rules while the application ran and leave them editable. One trial also showed why the host must explain its own constraints. A company change could produce a valid proposal with a note that the database would reject on a later edit.

We kept the separate development server for templates, request isolation and the standalone Bloodbook comparison. Its database processes and the reasons for keeping them are documented in [Database processes](#database-processes) and the [benchmark history](benchmark-history.md).

### Package and services

- Two workspace packages share the bhb namespace. The bhb package in src/ holds the interpreter and the embedding interface. Its manifest declares .Clock, .Stdio, .Fs and .Random, depends only on bsqlite and declares the fchdir symbol. The bhb.cli package at the project root holds the command line, the local server and its database processes in cli/, and alone depends on http and declares .Net, .Process, .Env and .Scheduler. Blood approves grants only in the root manifest and checks them against the root package's capabilities, so the package that needs http has to be the root.
- A host depends on bhb with Dep { name: "bhb", source: .Path { path: ".../src" }, caps: [.Clock, .Stdio, .Fs, .Random], allow_ffi: true }. Its own caps add .Env when its main provides std.sys.Host. bsqlite declares .Stdio, so the library cannot drop it.
- Blood lets one package see another's items only when they are pub. The CLI and server use 36 interpreter items that are therefore pub: Program, State, Error, DatabaseError, WebInput, the Database service with Sessions, LocalDatabase, DatabaseBudget, SqlParameter, SqlRows and Transaction, compile_entry, evaluate, run_program, render, execute, absolute_path, the include walk (open_include, data_identity, check_app_root, forbidden_path), field parsing (fields, unquote_bytes, valid_header), escape_html, type_error, sql_error, database_deadline, compile_test, and the constants NONE, MEMORY_LIMIT, STEP_LIMIT, BODY_LIMIT, HEAD_LIMIT and COLLECTION_INTERVAL. They are not part of the embedding interface and may change without notice. A host should use only the items in src/embed.blood. Directory, BHB's extern service for fchdir, is public because Blood lets only main and tests provide an extern service and the CLI's main lives in the other package.
- header() validates names and values in the interpreter with the token and field-value rules of pkg/http, so the library does not depend on http.
- Blood links only reachable code. Embedded scripts never get a database, so a host links the interpreter without SQLite. bsqlite accounts for most of the size of the CLI. See [Embedding](benchmarks.md#embedding) in the benchmarks.
- load and refresh need std.sys.Fs, std.sys.FsSys, std.sys.Random and std.os.Libc. invoke needs std.sys.Clock and std.os.Libc. load stores absolute paths, so refresh does not depend on the working directory. Providing std.os.Libc requires ffi: Ffi {} in the host's manifest and allow_ffi on its bhb dependency.
- The names share the bhb namespace with the interpreter. A separate namespace such as bhb.embed would need every interpreter item it uses written with its full name.

### Calling convention

- load reads the entry file and its literal includes, parses and prepares them once and appends one inert node to the program. The program's last register then receives the value of a host call.
- The application folder, which includes stay inside, is the entry file's folder by default. Options.root names another one, as bhb serve does for its pages. The entry path is then relative to the root and opened with the same walk as an include, refusing absolute paths, parent segments, symbolic links and the data folder.
- invoke builds a fresh request state, runs the entry file's top level and then calls the named function. An empty name runs only the top level. Function names are case-insensitive. A missing function is unknown-function and a wrong number of arguments is argument-count at the declaration, both before anything runs.
- The call pushes a frame whose return site is that inert node, binds the converted arguments to the parameter slots and resumes dispatch at the function body. The ordinary return path writes the result to the node's register and continues at NONE, which ends dispatch. Uncaught exceptions, limits and language errors reach the host as diagnostics. exit ends the call with a null value and sets exited. A top-level exit skips the function.
- The frame saves no register prefix and has no enclosing foreach, so the collector treats it like any other frame. The Blood tests repeat a call with collection at every loop back-edge.
- The outcome holds the returned value, the collected output and whether the script exited. The host decides whether output, the value or both matter. The invoice case in tests.yaml checks both its HTML and its totals.
- Diagnostics carry the file name relative to the script's folder, the line, the category from tests.yaml and the message. Line 0 means the problem has no source location, such as an unknown function.

### Values

- Data has Null, Bool, Int, Float, Text with bytes, List and Map with ordered entries. Keys are integers or byte strings. Text keys follow PHP key normalization on the way in, so "7" becomes 7.
- A returned array becomes a List when its keys are 0, 1, 2 and so on in order, as json_encode decides between an array and an object. Otherwise it becomes a Map. Holes left by unset are skipped.
- Arguments are copied into request storage and charged to the memory estimate. Results are copied out with a separate budget equal to the memory limit, counting text values and text keys, because arrays that share storage inside the script become independent copies. Both directions refuse more than 512 levels of nesting. PDO handles and exceptions cannot cross the boundary and give type-error.
- json encodes Data like json_encode without flags. parse_json uses the script decoder, so the host and json_parse agree on numbers and duplicate keys.

### Host access

- Grants cover read access to files, write access to files and the clock, and default to nothing. Read and write access are separate, so a script can produce a report without inspecting existing files. time and date read the system clock, a fixed timestamp or nothing.
- Embedded scripts never get a database. An experimental invoke_with_database once opened SQLite in the data folder. It was removed because direct access couples a script to the storage model, a database grant is coarser than the checks a host can apply to a returned plan, and SQLite's fchdir changed the working directory of the whole host process. The inventory still reports new PDO, the precheck refuses it with permission-denied and the evaluator receives a database service that refuses every operation. The CLI and server keep PDO. In the CLI, SQLite's date functions see the script's clock because the database budget carries it to every statement. Embedded scripts never receive an HTTP request, so $_GET, $_POST, $_SERVER, request_body, header and http_response_code are refused.
- Before running, invoke checks uses reachable from the entry file’s top level and the named function. It rejects the first ungranted use that is not marked conditional with permission-denied at its source location. In that case no script code runs.
- Conditional uses depend on runtime values. A conditional clock read, a limit or another failure can end a call after a permitted write. Earlier writes persist. A Blood trap can end the host process. Only run trusted, reviewed scripts and includes in process.
- The same grants are checked again at each operation. File functions, the clock, request functions and PDO fail with permission-denied when they are not granted.
- Options.steps lowers the step budget for each call by starting the counter that much below the fixed limit. The memory limit stays at 128 MiB. Each call starts with the full budget, including after a failure.
- The data folder is resolved against the application root and made absolute at load. File functions follow the same path rules as the CLI.

### Effect inventory

- Each node of a prepared program belongs to a function body, found from the jump that skips the body, or to the top level of its file. File functions, time, date, request functions, the superglobals and new PDO record a use with the source line and the function containing it. Calls and literal includes add edges between scopes.
- A use reached from any scope counts, even in an unreachable branch, so the check can refuse a script that would never perform the operation. A date call with a timestamp expression is conditional because only a null timestamp reads the clock. Conditional uses are reported and left to the runtime check.
- describe lists each declared function with its parameters, required count, location and reachable uses, plus the uses of the entry file's top level. Each use says whether the current grants cover it. Describing grants nothing.
- Other PDO methods need a connection, and only new PDO creates one, so the inventory records the connection. It does not distinguish reads from writes or report which SQL a script prepares.

### A host that owns SQLite

[examples/bloodbook](../examples/bloodbook/README.md) is the smallest application we found that uses the interface for something real. A Blood http.App layer in the bloodbook_host package, which depends on bhb, bsqlite and http, serves Bloodbook's /api/ and a contact edit flow. Two rules decide: search_plan in search.bhb and propose_edit in edit.bhb.

- The layer keeps both loaded scripts in a std.sync.Mutex and refreshes a rule before each request that uses it. A refresh failure keeps the previous version and is logged once. A successful reload replaces the program even if its next call fails. The mutex also serializes requests, including writes.
- The host decodes queries and form bodies with http.parse_query_pairs into a map of text. A later field replaces an earlier one with the same name, and a name with brackets is refused with 400, which matches Bloodbook for the fields the rules read. It does not reproduce PHP's renaming of dots and spaces in names.
- The rules run with no grants and 100,000 steps. Every answer is checked before use, and an unusable one gives 500 with the reason logged.
- Search accepts a UTF-8 term of at most 4,096 bytes, a sort key from a fixed list and a page from 1 to 9,999,999. The sort key selects one of three ORDER BY clauses written in the host. Each request opens the database read-only with a per-process hash key, runs a prepared count and a prepared page query with a fixed page size and closes it. The host builds bhb.Data from the rows and encodes it with bhb.json, so its bodies match Bloodbook's json_encode output.
- Preview reads the contact, passes it with the form fields to propose_edit and returns either the rule's field errors with 422 or the checked proposal with a field-by-field diff. The proposal must name the same contact and the revision the rule was given.
- Apply accepts a proposal from the client without rerunning the rule. The host keeps no preview record. It cannot verify that the proposal was reviewed or that it came from the rule. The X-Bloodbook-Role header simulates an editor role for local tests. The host checks the contact ID, allowed fields, UTF-8 values within 160 bytes, a nonempty name and at most five nonempty notes of up to 500 bytes. It builds the UPDATE from its own column names and binds every value.
- Apply opens a writer, starts BEGIN IMMEDIATE and checks the current revision. On a match it updates the fields, increments the revision, inserts notes and commits together. If a note insert hits a constraint, the host checks for the same body on that contact in the transaction. A match rolls back the transaction and returns 409 duplicate-note. Other constraint failures return 409 conflict. Closing the writer rolls back any uncommitted changes.
- A revision mismatch leaves the record untouched. The reply is 409 stale unless the revision is exactly one higher and every proposed value and note is already present. The host then returns 200 with already_applied. This compares the resulting state and cannot identify who made the change.
- Opening a writer runs bsqlite's full admission check, which costs more than opening a reader. That is acceptable for edits but would matter for frequent writes. See [the earlier writer measurements](benchmark-history.md#3-bloodbook-over-http).
- [tests/bloodbook_host.py](../tests/bloodbook_host.py) compares search with Bloodbook on 17 requests over 10,000 contacts, edits both rules while the host runs and exercises preview, authorization, retries, concurrent proposals, rollback, invalid proposals and refused rules.

### Reloading

- The program records the status of each source file before reading it. refresh compares size, modification time, inode and device for each file. If any changed or disappeared, it loads the entry again and replaces the script only on success. A failed reload leaves the previous version callable and returns the diagnostic. The next refresh tries again while the files still differ.
- A host calls refresh when it chooses, typically before a call. A call already running keeps the program it borrowed.

## Safety mechanics

- One process per request is the main line of defence. A trap, a stack overflow, runaway memory or an endless loop costs that request only. See Local web server.
- The interpreter should still never trap. A trap loses the file and line of the BHB error, and bhb run and bhb bench have no parent process to report it. Use checked operations (checked_add, get_view instead of indexing and similar) throughout the evaluator, and turn every failure into a BHB error.
- The server's parent process must not trap, because a trap there still ends the server and drops every open request. Keep it small: it parses HTTP, maps paths, serves static files and passes requests on. It never parses or runs BHB code.
- Count steps, allocated bytes and call depth in the evaluator itself, so that these limits give a proper BHB error. The parent enforces the elapsed-time limit by ending the child.
- Confine file paths to the application's data directory. Open files relative to a directory handle, one path component at a time, refusing symbolic links (std.os has open_dir_at_nofollow and related calls), instead of checking a path string and then opening it. That avoids both spelling tricks on case-insensitive disks and links swapped in between check and use. Blood itself had advisories this month about writes through planted links (GHSA-hx98-jqvw-jc2w), so this deserves its own tests.
- To decide whether a file lies in the data directory (for serving and for include), compare the device and inode of its parent folders with those of the data directory, not path text.
- Treat any file whose real name ends in .bhb, in any letter case, as source: run it or refuse it, never serve it as a static file.

## Files and allowed folders

The same admission check serves file functions and PDO, each with its own list of allowed folders. An allowed folder has a path, a relative prefix and permission to read, to read and write, or to hold SQLite databases. The longest matching prefix wins before permissions are checked. File functions get the data directory, with an empty prefix and both permissions. PDO gets only the database folder, described below. No script can change either list.

Names are relative UTF-8 paths of at most 4,096 bytes. Empty components, a leading slash, dot and parent components, colons, NULs and symbolic links are refused with path-outside-data-directory. The diagnostic includes the requested name and allowed folders. A missing data directory gives advice to create it or pass --data. The configured folder itself may be a symbolic link, because the host chooses it and scripts cannot create links. Each further directory is opened relative to its parent's handle with symbolic links disabled. The host is responsible for the ancestors of the configured folder.

- file_get_contents reads raw bytes without the source mark. It checks the size against the remaining memory before allocating. file_exists accepts directories and returns false only for a missing leaf or parent below the configured folder. A missing entry in other operations gives file-not-found.
- file_put_contents accepts strings, numbers, booleans and null and returns the byte count. Zero flags replace the contents and FILE_APPEND uses the operating system's append mode. Arrays and other flags are refused. Reads and writes count toward the step and memory limits. A short read, failed or short write, or close error gives file-error. A failed write can leave partial contents.
- file_delete and unlink return true on success. Directories, special files and multiply linked files cannot be read, written or removed. File opens use nonblocking mode and refuse symbolic links. The descriptor must identify a regular file with one link. Creation uses exclusive open in the checked parent. Replacement truncates the same descriptor only after inspection. Deletion rechecks the directory entry against the descriptor and calls unlinkat in the open parent.
- Outside the database folder, a SQLite header or a name ending in -wal, -shm or -journal is ordinary data, because PDO never opens it.

### Database folder

Databases live in data/sqlite, which only PDO can reach, so nothing a script writes with file functions can become a database or a file bsqlite reads beside one.

- PDO names resolve inside the database folder: sqlite:app.db opens data/sqlite/app.db. The folder is opened from the data directory's handle with symbolic links disabled. If it is missing, the first PDO use creates it with mode 0700, provided the data directory exists. Folders inside it are allowed but must already exist.
- File functions refuse the database folder with file-error. A name whose first component is sqlite in any ASCII case is refused, which also covers a file that would stop the folder from being created. After opening the first directory of a name, BHB compares its device and inode with the database folder's, because a case-insensitive disk can reach the folder through spellings that differ by more than ASCII case, such as ſqlite on APFS.
- An operator who adds a database copies it into data/sqlite. A file named like the database folder or a symbolic link in its place stops PDO with path-outside-data-directory.

## SQLite

The evaluator asks Blood's Database service to open a PDO name, check SQL and its placeholder count, execute with parameters, begin, commit or roll back a transaction and read the last insert id. The service passes plain data. A connection is a request-local number. Parameters are null or UTF-8 text. An execution returns column names, cells in row order and a change count. Cells are null, integers, floats or bytes. The evaluator normalizes column names as array keys, converts the cells to BHB values and owns the fetch cursors.

- bhb run and bhb bench provide LocalDatabase around each evaluation. In bhb serve, the request process uses RemoteDatabase and the database process provides LocalDatabase across requests. LocalDatabase uses Blood's pkg/bsqlite with a random SipKey to read and write SQLite 3 files. No system SQLite library is linked.
- The layer keeps a linear DatabaseSession in a mutex so its operations can change the same session. In run and bench, leaving the layer ends the request, including on exit, errors and limits. A database process ends each session as described below. A deferred call consumes the mutex and drains the session's linear vector of databases and directory descriptors. Closing rolls back any unfinished transaction.
- DatabaseBudget carries the remaining bytes and steps and the request's database deadline. The handler reserves the writer allowance on first open, even when the following SQL fails. It checks row costs while stepping, including the array layout implied by the column names, and checks the deadline every 256 rows. For a successful result it releases the row reservation so the evaluator charges once as it builds the arrays. On failure it returns the costs incurred up to cancellation.

- Only new PDO('sqlite:NAME') constructs a connection. PDO accepts prepare, beginTransaction, commit, rollBack and lastInsertId. Statements accept execute, fetch, fetchAll and rowCount. Method names are case-insensitive. Fetches require the associative mode, PDO::FETCH_ASSOC. The missing mode would mean FETCH_BOTH in PHP. Handles support identity and truth tests. Their numeric indices are invisible to scripts.
- A constructor checks the name and directory. It opens no database until needed. The request retains one read-only database at the end of the vector, after all writers. Each read checks the directory and file identities again. Reusing the reader for the same PDO connection and file saves an open and close on prepare and execute. Switching to another connection or starting a write releases the reader first. A database process can keep it for reuse, but closes it before opening a writer for that file. Each executed query still gets a fresh snapshot. Preparing a write, beginning a transaction or needing to create a missing database takes a writer for that connection until request end. run and bench always open a fully checked writer. Database processes can reuse a writer as described below. Later reads use that same writer. The underlying statement is prepared to validate SQL and arity, then prepared again for execution because the connection may have changed.
- One active bsqlite statement would block every other operation on the same connection. Instead the local handler reads all the rows and calls finish before returning them. On failure it calls cancel. Each statement handle has its own cursor, change count and parameter snapshot. A partly read result stays stable across writes. fetch moves out one row and returns false at the end. fetchAll takes the remaining rows. Executing again resets the cursor and reuses the previous bindings if the argument is omitted.
- Each PDO connection starts with zero changes and lastInsertId equal to the string "0". Both handlers use the same accounting. After a write attempt, a change in bsqlite's total_changes tells BHB to copy changes, the direct row count. The difference itself can include work by triggers and foreign keys. A zero in changes clears the count even when the total is unchanged. Otherwise the previous count on this PDO stands. This keeps DDL from picking up an earlier request's count.
- A statement starts with rowCount zero. On successful execution it records zero if it returned any rows, or the PDO connection's current count otherwise. As in PHP, CREATE TABLE or a SELECT with no rows can report the previous write's count. A failed execution leaves the statement's last successful count intact.
- BHB copies bsqlite's last_insert_rowid after each write attempt, including failures. Only a top-level rowid insert sets it. An ignored insert, the update branch of an upsert, a trigger's own insert and a WITHOUT ROWID table leave it alone. An insert that fails partway through can leave the id of the last row inserted before the failure. Rolling back a transaction restores the data and leaves both counters alone.
- prepare checks the source flag before opening the database. A missing flag gives sql-not-from-source and suggests binding values. The SQL scanner skips strings and comments and reads quoted identifiers as a unit. Each ? gets one position. Each distinct :name gets one position in order of appearance. Repeated names use one value. A keyed execute argument accepts name and :name. A list uses zero-based positions. The prepared engine parameter count must agree. Numbered positions and other placeholder forms are refused. SQL nesting is capped at 128 parentheses. Scripts cannot change connection settings through PRAGMA or attach databases.
- prepare refuses calls to changes(), total_changes() and last_insert_rowid() with unsupported-feature and points to rowCount and lastInsertId. The scanner recognizes function names regardless of case, quoting, whitespace or comments before the opening parenthesis. The names remain available as table and column names. When a PDO takes a database, BHB also checks stored SQL in sqlite_schema for these calls, since a view or trigger created outside BHB can read the same counters. Both handlers refuse a database with such a definition.
- PHP 8.6.1 and BHB bind every non-null parameter as text. True becomes "1" and false becomes "". SQLite then applies column affinity. Invalid UTF-8 parameters fail with database-error. Result integers and floats stay numeric, NULL becomes null and text and blobs become untrusted byte strings. Later columns overwrite earlier ones of the same name.
- Every open has a five-second busy timeout and retries busy opens every two milliseconds for up to five seconds. Foreign keys are on. Writers use WAL, converting an existing rollback-journal file on the first writable open. Read-only use leaves the journal mode alone. No synchronous setting is changed. beginTransaction uses BEGIN IMMEDIATE so concurrent readers that intend to write acquire their turn before reading. BHB sets UTC wall time before each execution.
- PDOException carries the string code 23000 for a constraint failure and HY000 otherwise. The bsqlite error identifies the constraint kind, including FOREIGN KEY, NOT NULL, CHECK and UNIQUE, without the offending column. A failed prepare releases the provisional statement. A failed execution cancels the native statement and leaves the connection, transaction and prepared query available where SQLite allows it. An open transaction still rolls back on request cleanup.

### Database paths

The admission check under Files and allowed folders also refuses SQLite URI options and memory databases. The main file and any -wal, -shm and -journal sidecars must be regular files with exactly one link.

bsqlite accepts only paths. BHB calls fchdir on the checked directory descriptor and passes only the leaf name to bsqlite. It walks the path again after opening and compares device and inode for the directory and existing file. Creation is lazy in bsqlite, so BHB rechecks after WAL setup too. A writer retains its directory descriptor for later operations and close. The application and data paths used during execution are absolute. Only the single-threaded process that opens the database changes working directory. Running multiple evaluators on threads in one process would violate this assumption.

### Database processes

bhb serve keeps SQLite connections open between requests and starts a fresh interpreter for each dynamic request. A separate task in the server scope supervises eight single-threaded copies of the executable. Each needs --bhb-database-v1 and BHB_DATABASE=1, takes a private socket path and the absolute data directory, and runs only the database service. The parent never calls bsqlite or changes directory.

- The server creates a random directory under /tmp with mode 0700. It first walks the ancestors of /tmp by device and inode to exclude the application and data directories. Short names leave room for macOS's socket path limit and Blood's temporary staging path. Each child publishes its numbered socket atomically with mode 0600, then acknowledges readiness on standard output. The server waits for all eight before announcing the HTTP port.
- The eight HTTP workers claim the lowest free bit in an atomic mask. Each passes the corresponding socket path in its request frame and releases the bit after receiving the response or handling failure. Sequential requests normally use slot zero. Scripts have no network access. Every interpreter uses RemoteDatabase. It connects to the assigned socket only if the compiled program contains a PDO constructor, so a page without PDO can run even if a database process stalls. There is one accepted socket per session and one outstanding operation at a time.
- Each direction uses a big-endian unsigned 32-bit payload length capped at 128 MiB plus 256 KiB. Payloads start with BDB and version byte 1, then operation, remaining bytes, remaining steps, absolute monotonic deadline in nanoseconds and writer bytes charged by this operation. Fields are unsigned 32-bit big-endian except for the 64-bit deadline. Text and byte strings have 32-bit lengths. Decoders check bounds, tags, counts, UTF-8 where required, budget changes and exact consumption.
- Operations are end (0), open (1), check (2), execute (3), begin (4), commit (5), rollback (6) and last insert id (7). Open carries the relative name. Other calls except end carry the request-local connection number. Check and execute add SQL, a write flag and parameter count. Execute adds null (0) or text (1) per binding.
- A reply echoes the operation with the revised budget. Status 0 means success. Open and last insert id return a 64-bit number. Execute returns the 64-bit change count, counted column names and counted cells in row order. Cell tags are null (0), signed integer (1), float (2) and bytes (3). Numeric values use their 64-bit big-endian bit patterns. Failure statuses distinguish a BHB error (1), a PDO error (2) and a constraint (3), followed by category and message. The interpreter supplies the original file and line.
- Leaving RemoteDatabase with an open socket sends end and waits for acknowledgement, including on exit, errors and limits. End or a disconnected peer drains the active connections, rolls back unfinished transactions and clears the request-local handles. Failed rollbacks and poisoned connections force a close. The child keeps up to eight idle databases, one connection per name. The first use of an existing database can keep a reader without changing its journal mode. The first write replaces the reader with a WAL writer, which also serves later reads. Separate active PDO writers use separate connections. Writer charges, foreign keys, busy waits, UTC and BEGIN IMMEDIATE follow the local handler.
- Each time a child needs a new writer, it opens the database with open_rw_with_key for full admission and closes it. A failed check gives database-error and leaves no writer to reuse. The child walks the path again and compares the directory and file by device and inode with those seen before the check. Only a match permits open_rw_trusted_with_key. It repeats the comparison after that open and caches the identity it verified. A mismatch fails the request. A busy open retries from the full check. For a missing file, PDO first creates it through the ordinary writer and WAL setup, then closes it and follows the same steps on the existing file. There is no record of admission independent of a kept connection. Even a failed insert id reset forces the next writer through the full check.
- Only PDO can reach data/sqlite from a script. Between full checks the child relies on that protection and on the operator keeping the directory private and stable. When another connection commits, the kept writer still refreshes its snapshot and catalog but skips the B-tree and freelist walk and assumes secondary indexes agree with their tables. A disk fault, an outside tool or a bug can damage the file in place. The writer can return wrong rows or accept writes before the next full check, for example on first write after a restart or file replacement. Stop the server before changing files. Ordinary readers never run the walk.
- The choice of connection is independent of the program's literals and its use of counters. Only the PDO values described under SQLite reach a script. Native change counts can remain on the writer. A nonzero native insert id needs extra care because inserting the same id again and updating a row on conflict can leave exactly the same three native counters.
- bsqlite has no setter for the insert id. Before keeping a writer with a nonzero id, the child starts a separate transaction, creates a uniquely named table, inserts rowid zero and rolls back. The table disappears and the zero survives. This adds a short write lock after an insert without committing any data. The child disables waiting for that lock, restores the five-second timeout and closes the writer if the reset fails, leaves a transaction open or fails to produce zero.
- At session start the child walks each cached path again, including sidecar checks, and compares directory and main file by device and inode. A missing, changed or invalid path retires that connection. The next writer repeats full admission. When the main file alone is removed or replaced in the same folder, the child moves any -wal and -shm files whose identities still match its old connection into a new private .bhb-replaced-… folder there. This keeps the old log for recovery and prevents replay on the replacement. This only works for sidecars the slot has seen. Stop the server for maintenance or backups. Open descriptors retain their access after a permission change, and the check for counter calls in externally supplied schema runs when a PDO acquires the file. Replacing a file and its sidecars while other processes are using them cannot be made atomic by these checks.
- Nonblocking socket operations poll against the database deadline. The evaluator's remaining memory and steps go to the child and back, including costs on failure. The interpreter has 24 seconds for database work and the server retains the 30-second request deadline. A missing or unreadable database reply gives database-error. A timeout, broken protocol, crash or killed interpreter requests a forced restart before slot release. The supervisor checks children with try_wait every five milliseconds, reaps and replaces exited children even when idle, and bounds readiness waits. It never retries SQL after a lost reply.
- SIGINT and SIGTERM drain the request pool before the supervisor closes each database child's standard input. The listener polls that pipe too, so EOF ends the loop and the local layer closes the kept connections normally for checkpointing. The supervisor allows two seconds per child before aborting, reaps the children and leaves socket removal to the parent.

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

The parent runs pkg/http's BoundServer with a plain TCP listener and run_on_signals. It handles HTTP/1.x only. No TLS or HTTP/2 session is started. The parent supervises the eight database processes described above and never parses a template. Each dynamic request starts the same executable again and compiles the entry file and its includes from disk. A request can see edits on the next render.

### Routing and isolation

- Requests to / and paths ending in / select index.bhb. Other paths name files directly. The path is percent-decoded once, preserving literal plus signs. Empty segments, dot files, dot segments, encoded slashes, backslashes, colons, control bytes and segments ending in a dot or space are refused. The decoded relative path may use up to 4,096 UTF-8 bytes.
- The include directory walk opens every component relative to a directory descriptor with symbolic links disabled. It compares each parent directory with the configured data directory by device and inode. Startup also checks the application's ancestors. Non-ASCII URL components must match the name on disk byte for byte, checked in fixed-size directory chunks. Web requests require a regular file with one hard link. Any ASCII spelling of the .bhb extension selects execution. GET and HEAD serve other files up to 8 MiB using std.mime, falling back to application/octet-stream. Larger static files get 413.
- Eight WorkerPool jobs can run concurrently. Each dynamic request reserves one supervised database slot while the interpreter runs. On failure the worker waits up to two seconds for a restart before releasing the slot. Up to 64 additional jobs wait, with 503 on overflow. When all eight children are busy, a static GET or HEAD can receive an immediate reply from the reactor. This path closes the connection after the reply. The server accepts up to 128 connections and pauses admission at that limit.
- Each worker uses an absolute executable and application path. It starts the child in the configured data directory if it exists, otherwise in the application directory. The child receives only a private environment marker and needs both that marker and the private argument. It retains file access for templates, includes and file functions. It has neither the Directory service for fchdir nor the FsSys service for resolving the working directory. The parent sets a 30-second child deadline. It aborts and reaps a child on a pipe error or oversized reply. Disconnects do not cancel an already running child. The parent uses raw pipe reads because the process output text API substitutes malformed UTF-8.
- Completed application requests log the method, up to 256 printable ASCII bytes of the path without the query, and status on standard error. Requests refused by pkg/http before dispatch can lack a log line. Error pages escape the category, file, line and message. A script error discards all output and headers. A crash, timeout or malformed response yields a fresh 500 page. This is a development server. Production mode remains deferred.

### Private protocol

- Both directions begin with the three ASCII bytes BHB and version byte 2. Integers and byte lengths are unsigned 32-bit big-endian. Each byte string has its own length. The receiver checks bounds before slicing, validates text fields and rejects trailing bytes.
- The request carries the absolute application directory, absolute data directory, absolute database socket path, relative script path, method, form flag, original target, request header block and raw body. An empty socket path is a bad frame. The parent enforces the process deadline. The executable fixes the other limits for both sides.
- The reply carries the status, header count, name and value pairs and body. A status of zero introduces a diagnostic containing category, relative path, line and message. The parent validates headers again and limits the entire frame to 128 MiB plus 256 KiB. HEAD suppresses the body on the wire. Statuses 204 and 304 discard it before serialization to HTTP.

### Requests and responses

- The HTTP head limit is 64 KiB including the request line, with at most 128 headers. Oversized headers give 431 and an oversized target can give 414. A body over 8 MiB gives 413. Multipart forms give 415. Only POST with application/x-www-form-urlencoded fills $_POST. request_body() retains dechunked bytes for every content type.
- The parent checks at most 1,000 nonempty field pairs across the query and form together and at most 64 nested bracket levels per field. Excess gives 400 before spawning. The same field parser builds request arrays in the child. It handles plus signs, percent escapes, duplicate names, append indices, mixed scalar and array writes, malformed brackets and top-level dot and space conversion. Invalid percent escapes in form bodies remain literal. Blood rejects malformed escapes in a request target with 400 before dispatch.
- The compiler records slots for the three superglobals. They are writable like PHP arrays. Request strings and keys always enter the evaluator with the source flag clear. The collector traces the raw body independently of those variables and retains header storage in the memory estimate. $_SERVER uses loopback for REMOTE_ADDR, exposes the original URI and query, the resolved script name, method and headers, and omits HTTPS.
- The default content type is text/html with charset=UTF-8. header accepts a UTF-8 field line and an optional replacement boolean. It replaces matching names case-insensitively by default. Content-Type always has a single value. Location selects 302 unless the current status is 201 or in the 300 range. Header names must be HTTP tokens. Values reject invalid control bytes. Framing and connection headers belong to the server. Response headers have a 64 KiB budget including 64 bytes per entry.
- http_response_code returns the previous status and accepts a replacement from 100 through 599. An informational status must be followed by a final status of at least 200 before the HTTP response ends.

## Benchmarks

The [current benchmarks](benchmarks.md) cover cold start, warm evaluations and memory. The [historical comparisons](benchmark-history.md) explain the local server design and the decision to retire BHB's CGI mode and Apache harness. The local server remains useful for browser development, request isolation and exercising the remote database service.

Run Bloodbook with --verify for correctness. Reserve --measure and standalone bsqlite experiments for specific investigations. PHP supplies expected responses for the shared CRUD application. The load test measures BHB alone.

## Testing

- uv run tests/run.py checks a built BHB against the cases listed in tests/implemented.txt, and --all also tries the rest. Server cases use plain bhb serve. PDO cases use bhb run with the local handler. Embed cases run through build/bhb-host lines, which keeps one script loaded across a case's calls and edits. Build it with bin/blood build --release bhb_host.main -o build/bhb-host.
- uv run tests/run.py --pdo-http selects only the PDO cases and sends them through bhb serve. ID filters narrow that selection further. Both runs check the same bodies or error categories. For the two GET cases, bhb run reads the query fields from a JSON fixture as untrusted data. The concurrent writer case starts two scripts or two HTTP requests and checks both committed rows.
- uv run tests/bloodbook_host.py builds nothing. It needs build/bhb and build/bloodbook-host, seeds a temporary Bloodbook database and checks the Bloodbook host against bhb serve, including rule edits while it runs and the edit flow.
- uv run tests/database_processes.py checks isolation, recovery, replacement, concurrent writes, deadlines and shutdown. It finds the database processes by reading full command lines from ps, which works the same on macOS and Linux, while pgrep -l prints only the process name on Linux.
- The isolation case checks different inputs, a failed call and a replay through the server. The [evaluator test](../src/evaluator_tests.blood) also runs that sequence against one prepared program in one process. A process per request could otherwise hide stale interpreter state.
- uv run tests/run.py --target php checks shared behavior against PHP. Only the PHP side of HTTP comparisons needs php-cgi.
- tests.yaml lists the expectations. Each case gives a BHB source and, where relevant, a request, and expects specific output, status, headers or error.
- Mark a case oracle: php only when the expected behavior is shared. Check BHB-specific results directly against tests.yaml. Before running PHP, the harness loads tests/polyfill.php first, sets date.timezone to UTC, rewrites each <?bhb tag to <?php and each <?= expr ?> to <?= html_escape(expr) ?>, matching BHB's escape-by-default rule.
- Cases with status deferred are kept for features postponed until Blood is predictable. The BHB runner skips them. The PHP reference run also checks deferred examples marked for PHP, so we can validate their expected results in advance.
- uv run tests/generate.py --seed N --count N writes valid random programs and compares BHB with PHP. uv run tests/mutate.py --seed N --seconds N damages the programs in tests.yaml and checks the never-trap rule: every input ends in output or a BHB error, never a crash.
- Linux is checked on a fanless x86-64 machine with Ubuntu 26.04, reached over SSH and used only for disposable runs, not development. Copy the tracked files over, point BHB_CACHE_DIR, UV_CACHE_DIR, UV_PYTHON_INSTALL_DIR, XDG_CACHE_HOME and TMPDIR at its data drive, then build with its Clang 21 and run the suites. The last recorded Linux run, before retiring CGI and narrowing --pdo-http, passed the following checks. 61 Blood tests, 319 BHB cases through bhb run and again through --pdo-http, 131 oracle cases under PHP 8.5.4 with one skipped for needing PHP 8.6, tests/database_processes.py, 1,000 generated programs, 30 seconds of mutation and tests/file_access.py, along with uv run bench/crud.py --verify. /tmp there is a RAM disk, so TMPDIR on the data drive also decides whether benchmark databases pay for disk flushes.

## Open points

Technical unknowns, listed so nobody builds on them unchecked. Decisions that belong to the owner are in specifications.md, under Open questions.

### First experiments (done)

Throwaway programs built with Blood v0.0.26 on an Apple M4 with macOS. They were not repeated on Linux. Later Linux results are in [the archive](benchmark-history.md).

- Toolchain setup works as designed; see Project-level toolchain.
- Cold start: a Blood hello-world takes 1.2 ms ± 0.3 ms and 1.5 MiB, against 1.1 ms for the same program in C and 38.9 ms for PHP. That leaves almost all of the 5 ms target for BHB's own work.
- Host stack: a minimal recursive evaluator handled a tree 200,000 levels deep and crashed at 400,000 (signal 11, not a trap), on the default 8 MiB stack. A real evaluator uses far more stack per level, so measure again with the real one before choosing the call-depth and expression-nesting limits.
- Child processes: 1.1 ms each, including start and output.
- Escaping: writing 1,000 rows of four escaped cells straight into a byte buffer takes 0.09 ms, against 0.36 ms for the equivalent PHP loop with htmlspecialchars. This covers only the output work, not evaluating the template, but it confirms the premise of the rendering benchmark.

### Interpreter

- The writing skill uncovered an argument-count discrepancy. time and request_body take zero arguments, but the interpreter accepted one and ignored it. When fixing this, test both direct calls and unreachable branches.
- The server refuses multiply linked web targets. CLI includes still allow hard-linked files. Two links to one file share the first path's directory for nested includes and the same once marker. PHP can treat them as separate paths. The current CLI assumes that the application directory and the identity of data remain stable for the duration of parsing.
- Sorts use a stable comparison sort. PHP's loose comparison can be non-transitive for heterogeneous values, so different sorting algorithms can order those inputs differently. Keep testing numeric conversions at the limits of 64-bit integers.
- Memory accounting estimates reserved storage. The collector currently runs only at loop back-edges. Check peak memory again as larger straight-line programs and additional built-ins become available. std.perf.heap_bytes() is cumulative and cannot measure the live set.
- Float output uses 14 significant digits. JSON uses shortest round-trip digits with PHP exponent formatting. number_format currently accepts precision from -18 to 18, matching the fixed precision range available in Blood. More differential testing is needed at rounding boundaries.
- Evaluation order can differ for expressions that both read and reassign a variable. For example, with $a initially 1, $a + ($a = 2) gives 3 in BHB and 4 on the current PHP CLI. Avoid depending on the order of those side effects.
- NAN: arithmetic can produce it, as in PHP, but converting it to a string (echo, <?= ... ?>, concatenation, interpolation) is a type-error, because PHP 8.5 and later warn there. INF converts without a warning in PHP and prints as INF or -INF.
- Modulo: operands must be whole numbers within the integer range, written as integers, floats or numeric strings. Anything else is a type-error. PHP warns or reports a deprecation for nearly all of these; the exception is a string just past the limit, such as '9223372036854775808', which PHP silently replaces with PHP_INT_MAX. BHB refuses it too, because the result would be wrong.
- Numeric strings and integer overflow: PHP 8's rules for comparing and converting numeric strings, and for turning integer overflow into floats, have many edge cases. Blood's arithmetic traps on overflow by default, so every BHB arithmetic operation uses checked operations and falls back to floats explicitly.

### SQLite through bsqlite

- Keep tracking [index ordering during search](https://github.com/anomalyco/blood/issues/6598#issuecomment-8237592749) and [scans of columns with defaults](https://github.com/anomalyco/blood/issues/13279) using the [standalone results](benchmark-history.md#5-bsqlite-without-bhb). The latter affected a sum over revision outside the directory's normal queries. If [repeated validation under the write lock](https://github.com/anomalyco/blood/issues/2393#issuecomment-8258910078) becomes cheaper, compare fully checked writers again before simplifying the server.
- [Linux measurements](benchmark-history.md#linux-with-database-processes) traced slower concurrent writes to the full file check at every open. Database processes improved writes four to six times on the same RAM disk. A decline from four clients to eight alone does not justify a writer scheduler. Prioritize data integrity, rollback and recovery. Investigate lock duration and time waiting for locks when a real workload stalls.
- PHP allows omitted parameters, generally leaving unbound slots NULL. BHB requires every slot, refuses extras and accepts only UTF-8 text inputs. FETCH_BOTH, arbitrary PRAGMAs, user-defined exceptions and session storage remain outside this subset.
- Fetches currently buffer all rows during execute, including when a caller will read only one. Use LIMIT for bounded pages. An unbounded 200,000-row list stopped with memory-limit. Cross joins of that table with itself returned database-error within a second and the next HTTP request succeeded. The engine can allocate substantial temporary storage before yielding even one row. A projected cross join reached about 221 MiB RSS, beyond the evaluator's 128 MiB estimate. There is no public bsqlite interrupt hook or per-query memory budget. A single engine call can only be stopped externally by the server deadline. Consider an OS limit or an engine budget before production.
- The configured data directory must be private and stable. The descriptor walk and identity checks do not protect against a local user adding a hard link after admission. The public API exposes no database descriptor to compare directly. Check for a descriptor-based open at future Blood upgrades.
- bsqlite has gaps including recursive CTEs, RIGHT, FULL and NATURAL joins, REGEXP and some correlated subqueries. Error detail can be as short as "not found". Keep full admission on ordinary writers. Only database processes use a lighter writer after a full check of the same file, with the risks described under Database processes. Readers never run the walk, so wrong rows from a damaged file are already possible on reads.

#### Keeping a database open between requests

An idle external SQLite connection reduced the Bloodbook insert mean from 17.859 to 5.142 ms. The query stage fell from 4.826 to 0.651 ms and final close from 8.341 to 0.017 ms. This was an experiment only. A second sqlite3 process could insert while the connection was idle, but changing journal mode to DELETE failed with database is locked until the idle connection closed. The WAL and shared memory files also stayed present. A developer replacing only the main file could leave the wrong sidecars beside it.

bhb serve now keeps its own connections open without changing the flush settings. The Mac comparisons, including idle memory, are in [Bloodbook over HTTP](benchmark-history.md#3-bloodbook-over-http).

### Local web server

- Decide whether to cancel work on a client disconnect. A running child currently finishes or hits its deadline. Range requests, static caching headers and production error handling remain future work.
- pkg/http rejects malformed percent escapes in the URL before the application can apply PHP field decoding. Its worker request has no peer address, so REMOTE_ADDR assumes the usual loopback client. Check these limits at each Blood upgrade.
- Run uv run tests/file_access.py after building to exercise directory and leaf replacement with symbolic links during reads, writes, creation and deletion. It also checks blocked includes after a script writes a template, hard links, FIFOs, file size limits, the database folder under several spellings and a separate data directory. On macOS and Linux, the replacement test left outside files unchanged and returned no outside bytes. On a case-sensitive disk such as Linux ext4, a plain file named SQLITE is a different name from the database folder, so the test expects PDO to create sqlite beside it there and refuses only where the disk treats both names as one.
- The configured roots and their ancestors must remain trusted. An already open directory can itself be moved elsewhere. A local process could add a hard link or replace an entry between the final check and unlinkat. A swapped symbolic link can be removed but unlinkat cannot follow it to its target. No check makes changes to a database and its companions atomic across processes. Keep the data directory private.

### Testing

- The BHB runner uses a free loopback port per server case, issues real HTTP requests and stops the server in a finally block. The isolation cases use pgrep to identify a live child and send process signals. The listener check uses lsof. The CLI cases still run the binary directly.
- Which PHP version is the oracle? Runs so far used PHP 8.6.1. PHP changes details between versions (the JSON syntax error message changed recently, which is why that test checks the error code instead). Record the oracle's PHP version with each run, and treat tests.yaml as the authority when PHP versions disagree. When an older PHP gives other output for an oracle case, the case records the oldest matching version as oracle_php and the harness skips that comparison under older PHP. errors.unhandled_message needs 8.6, because PHP 8.5.4 names only the type of each value.
- Both fuzzers run against the bhb binary from outside, so they do not depend on Blood having fuzzing support. They cover the language. Requests and form fields have no fuzzer yet.
- Several tests.yaml cases use descriptive expectations (setup, requests, output_matches, files_after and others, defined in its conventions) that the harness implements case by case. It reports the ones it cannot check yet as skipped, with the reason.

