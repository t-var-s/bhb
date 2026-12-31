# BHB benchmark history

These are the original measurements through commit c79ea7b. The instructions below describe the tools and goals at the time. The CGI command, Apache harness and PHP worker comparisons have since been retired. See [current benchmarks](benchmarks.md) for what to run today.

Every performance measurement of BHB against PHP and other languages, with the conditions under which it was taken. The specification sets one speed goal: staying faster than PHP at cold start. The other benchmarks show where BHB stands and catch slowdowns. The programs live in bench/. Plans for further measurements are in plans/exploration.md.

## Main findings

With Blood 0.0.26:

- Cold start: BHB starts in about 1 ms, PHP in about 40 ms on the Mac and 19 ms on the Linux machine. BHB is 20 to 30 times as fast to start, in the same range as sh and Perl.
- Escaped template rendering: on the Mac, BHB renders the 1,000-row table in about 0.45 ms, 8 to 15% ahead of PHP with OPcache, with or without the JIT. On Linux it is level with PHP without the JIT and about 7% behind the tracing JIT.
- bhb serve now keeps SQLite connections in eight database processes and still starts a fresh interpreter for each dynamic request. On the Mac with eight clients, Bloodbook served 1,717 lists/s, up from 1,498 when each request opened its own database. PHP with eight workers served 4,962 lists/s.
- With the same eight clients, Bloodbook rose from 191 to 1,074 inserts/s and from 195 to 964 updates/s. PHP-8 served 2,294 inserts/s and 2,910 updates/s. Opening and closing a writer in every request used to cost BHB a full file check and often a checkpoint with a full disk flush.
- The first version with database processes managed only 219 inserts/s at eight clients. Checking the file in full before keeping a lightly checked writer raised that to 1,074 and cut p95 from 192 to 13 ms. Damage in place can go unnoticed until the next full check. The earlier experiment measured 72 MiB idle after inserts against 5 MiB when each request opened its own database.
- On the Linux machine, database processes serve lists and JSON 64 to 79% faster than the old server and write 4 to 6 times as fast, and concurrent writes no longer collapse. On its SSD, where each commit waits for the disk, BHB and PHP both write about 240 times a second one at a time, and PHP-8 leads by at most 1.4 times at eight clients. Without disk flushes PHP writes 4 to 9 times as fast. The earlier Linux write figures, where PHP wrote 16 times as fast, had their databases on a RAM disk.
- Behind Apache: php-fpm answers Bloodbook pages far faster than bhb cgi, about 8 to 14 times at concurrency 8 and 3 times on search. bhb cgi is 5 to 14 times as fast as php-cgi on the pages that only read, partly because of a pause in Apache. bhb cgi holds no memory between requests, against 102 MiB for a static php-fpm pool of eight.
- bsqlite alone takes about 1.4 times as long as SQLite on the Bloodbook search, in v0.0.26 and v0.0.28 alike. A full scan over contacts takes twice as long only because revision has DEFAULT 0, which sends bsqlite down a slow path ([issue 13279](https://github.com/anomalyco/blood/issues/13279)). Without the DEFAULT, bsqlite scans faster than SQLite.
- Command-line scripts: BHB wins while a script is short. Once running, PHP is 4 to 17 times as fast on the loops measured.

## Machines

- Mac: Apple M4 with macOS 27.3.1 and PHP 8.6.1 from Homebrew. Every result below is from this machine unless it says otherwise.
- Linux: a fanless four-core x86-64 machine with Ubuntu 26.04 and PHP 8.5.4, reached over SSH and used only for disposable runs. It is slower than the Mac, so compare servers on the same machine, not machines with each other. Its /tmp is a RAM disk (tmpfs), so a benchmark that creates databases under TMPDIR measures no disk flushes unless TMPDIR points at the ext4 data SSD.

## Rules

- Before timing, check that BHB and PHP produce byte-identical output for the benchmark files.
- Compare against current PHP 8 with opcache enabled. For rendering, report opcache with the JIT off and with the JIT on.
- Run on an otherwise idle machine. Report mean, standard deviation, minimum and maximum, plus machine, OS, PHP version and Blood version.
- Publish every result, including losses and benchmarks where PHP wins. Never quote one number without its comparison and conditions.
- Cold start is measured with hyperfine (-N, at least 5 warmup runs and 50 measured runs). Rendering is measured in process: bench/render-loop.php for PHP, bhb bench for BHB.

## 1. Cold start

- Programs: bench/hello.bhb and bench/hello.php (the same one line of text), and bench/table.bhb and bench/table.php (the rendering template below, run once).
- Commands: hyperfine -N --warmup 5 --runs 50 'bhb run bench/hello.bhb' 'php bench/hello.php', and the same for the table files.
- PHP baseline, on an Apple M4, macOS 27.3.1, PHP 8.6.1 (Homebrew):
  - php hello.php: 38.6 ms ± 0.6 ms, 24.3 MiB peak memory (40.2 ms and 27.2 MiB with opcache enabled for the CLI)
  - php table.php: 42.8 ms ± 1.1 ms, 24.9 MiB
- BHB's first slice, same machine and date, 50 runs: hello.bhb takes 1.3 ms ± 0.1 ms and 1.7 MiB, against 41.1 ms ± 0.7 ms and 24.3 MiB for PHP in the same run. The first milestone timings below supersede this baseline.
- Linux, on a fanless four-core x86-64 machine with Ubuntu 26.04 and PHP 8.5.4. Means of 50 runs after 5 warmups, timed from Python because hyperfine is not installed there: hello.bhb 0.9 ms ± 0.0, php hello.php 19.0 ms ± 0.2, php-cgi -q hello.php 21.0 ms ± 0.2, table.bhb 2.7 ms ± 0.1, php table.php 23.8 ms ± 0.2. For scale, sh took 0.6 ms, Perl 1.7 ms and Python 13.2 ms. PHP starts about twice as fast as on the M4, and BHB stays about 20 times as fast as PHP.
- Proposed target: hello.bhb under 5 ms and 5 MiB; table.bhb under 10 ms.
- Why BHB can win: PHP initializes its engine and compiled-in extensions on every start, about 38 ms here before any user code runs. A native BHB binary has nothing comparable to initialize. This matters for scripts and for CGI-style deployment, not against php-fpm, which keeps warm processes.

## 2. Escaped template rendering

- Programs: bench/table.bhb builds 1,000 rows and renders them as an HTML table with four escaped values per row (about 109 KB of output, 4,000 escapes, 1,000 number_format calls). bench/table.php is the same template written the way a careful PHP developer would, with htmlspecialchars around every value.
- Commands: php -d opcache.enable_cli=1 -d opcache.jit=disable bench/render-loop.php bench/table.php 300 (and with -d opcache.jit=tracing -d opcache.jit_buffer_size=64M); bhb bench bench/table.bhb --iterations 300.
- What a render includes: a fresh request state, building the rows, and producing the output, which is then discarded. Parsing is cached, as opcache caches compilation.
- PHP baseline, same machine and date, three runs each:
  - opcache off: 0.519 to 0.539 ms per render
  - opcache on, JIT off: 0.501 to 0.520 ms per render
  - opcache on, JIT tracing: 0.479 to 0.488 ms per render
- Proposed targets: first within 2x of PHP with opcache and the JIT off (1 ms per render), then faster than it. Faster rendering is no longer a goal of the specification, given the Linux results below. The benchmark stays as a check against slowdowns.
- Linux, with PHP 8.5.4, three interleaved runs of 300 renders each, identical 109,340-byte output: BHB 1.0217, 1.0186 and 1.0140 ms; PHP with OPcache and JIT off 1.031, 1.431 and 1.038 ms (the 1.431 run was an outlier); PHP with tracing JIT 0.958, 0.949 and 0.952 ms.
- Why BHB can win: PHP calls htmlspecialchars as a function and allocates a new string for every value. BHB escapes inside the output node, writing straight into the response buffer. It is a hard target: PHP renders this table in about half a millisecond, and the rest of the evaluator has to stay close to Zend for the escaping advantage to show.

## Milestone 1 measurements

Measured on an Apple M4, macOS 27.3.1, Blood v0.0.26 release build and PHP 8.6.1 with CLI opcache enabled. cmp verified both bodies before timing. Hello produced 14 bytes and the table produced 109,340 bytes.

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

## Milestone 2 measurements

The same machine and commands produced identical 109,340-byte tables. Three interleaved runs of 300 renders each gave these times per render.

- The previous BHB binary took 0.5049, 0.4616 and 0.4602 ms.
- The second milestone took 0.4573, 0.4463 and 0.4453 ms.
- PHP with JIT disabled took 0.533, 0.504 and 0.506 ms.
- PHP with tracing JIT took 0.497, 0.475 and 0.487 ms.

Hello cold start averaged 1.2 ms for both BHB builds over 50 runs after five warmups. Memory rose from 1.8 to 1.9 MiB. PHP averaged 41.1 ms. The release sampling profile for 1,500 table renders still put instruction dispatch and HTML escaping first. A numeric comparison can go straight to number comparison without preparing an array traversal.

## Milestone 3 measurements

On an Apple M4, macOS 27.3.1, Blood v0.0.26 release and PHP 8.6.1, cmp verified the identical 109,340-byte table. Three interleaved runs of 300 renders each gave these times per render.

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

## Milestone 4 measurements

Apple M4, macOS 27.3.1, Blood 0.0.26 and PHP 8.6.1. The table output matched all 109,340 bytes. Three runs of 300 renders each gave these milliseconds per render.

- Milestone 3 measured 0.4559, 0.4577 and 0.4554.
- Milestone 4 measured 0.4485, 0.4544 and 0.4481.
- PHP with CLI OPcache and JIT disabled measured 0.526, 0.528 and 0.530.
- PHP with tracing JIT and a 64 MiB JIT buffer measured 0.490, 0.483 and 0.496.

Two 150-run hyperfine batches in opposite order with ten warmups each gave mean hello.bhb cold starts of 1.343 ms before and 1.377 ms after linking SQLite. Median peak RSS went from 2,336 to 2,560 KiB. PHP averaged 40.92 ms in the first batch. Blood's release profile over 1,500 table renders put 17.3% of samples directly in the evaluator and 9.9% in HTML escaping. Compiling distinct literal fields directly and copying fixed HTML entities reduced the measured instruction count from 18.26 billion to 16.57 billion.

### Cost of a database request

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

### Concurrency and file checks

Eight processes each ran 500 inserts, 500 updates and 250 deletes, in groups of 50 iterations per transaction. Starting once in WAL and once in rollback mode gave 2,000 surviving rows with the expected values each time. Both ended in WAL. The system sqlite3 integrity check returned ok. Eight processes each doing 50 read-modify-write transactions reached 400 in all three trials for each starting state of WAL, rollback journal and absent file. Alternating 80 BHB inserts with 80 PHP PDO inserts on one database preserved every intermediate count and the final integrity check passed.

Three truncations and ten single-bit changes were tried on copies of the 20,000-row file. No probe trapped or hung. The trusted writer refused the truncations but accepted three modified files, including one sqlite3 called malformed. Checked BHB opens rejected that file and the truncations with database-error. Two payload changes passed both checks. Structural verification cannot detect arbitrary changes to data.

## 3. Bloodbook over HTTP

Bloodbook is a contact directory with per-contact notes. The BHB and PHP applications in bench/crud share routes, HTML and CSS. Both use a separate setup step to build the schema, foreign key with cascading delete, indexes and sample data. This keeps DDL off read paths. Editing increments a revision even if the submitted values happen to be unchanged. The two apps are local examples without accounts or session protection.

### Running it

The benchmark needs uv, ApacheBench (ab), ps and PHP with PDO SQLite, OPcache and CLI server worker support. Build BHB in release mode first. The default run takes about a minute. It uses separate temporary databases under TMPDIR and never touches the demo database. Where /tmp is a RAM disk, as on many Linux systems, point TMPDIR at a real disk to include the cost of flushing.

~~~sh
uv run bench/crud.py --verify
uv run bench/crud.py
uv run bench/crud.py --repeat 5 --scale 3
~~~

The first command only checks that the pages and writes agree. The last one runs more rounds, with three times the requests in each.

### Setup

Measured on an Apple M4 with macOS 27.3.1, Blood 0.0.26 and PHP 8.6.1. The default run took 47.13 seconds. The harness started three servers on loopback with isolated copies of the app and independent WAL databases of 10,000 contacts and 20,000 notes. The BHB server used eight dynamic request slots. PHP-1 used the default php -S configuration. PHP-8 set PHP_CLI_SERVER_WORKERS=8. On this machine the original process also accepted requests, for nine PHP processes in all. Both PHP runs enabled CLI OPcache, disabled JIT, set file_update_protection to zero for the fresh copies and verified all ten application scripts in opcache_get_status.

The harness first compared response bodies byte for byte, including search and paging variants, Unicode and HTML escaping, validation errors and missing contacts. It checked the status and destination of each redirect and verified note creation, editing and cascading deletion. PHP closes single-row cursors after fetching. Leaving one active across a write produced locked database errors in the first concurrent PHP trial. BHB already drains a statement during execute.

ApacheBench used a fresh connection per request at concurrency 1 and 8. Each measurement used three rounds, rotating the starting server. Per round there were 1,200 requests for CSS, 320 for each of the 50-row list, detail, new form and JSON list, 80 for a name or company search for Silva with company sorting and 112 each for insert and update. The writes POST form data, expect 303 and do not follow the redirect. Every update targets contact 42. The runner checks actual redirect codes because ApacheBench counts 303 and 500 together as non-2xx. Each scenario ends with integrity_check, foreign_key_check, a contact count and a revision check. All passed.

### Measured results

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

### Writes with matching disk flushes

The write results above mostly compare durability settings, not BHB with PHP. On macOS PHP's SQLite flushes with fsync, which does not make the drive empty its cache. bsqlite uses an ordered barrier for each commit and a full flush (F_FULLFSYNC) around checkpoints. On this machine, medians over 60 writes were about 0.03 ms for fsync, 0.3 ms for the barrier and 4 ms for the full flush. Every request here closes the last connection, so every write pays for a checkpoint.

A later run of the same benchmark added PHP-8F: PHP-8 with PRAGMA checkpoint_fullfsync on, the closest SQLite setting to what bsqlite does. Commits still use the weaker fsync there. It is measured for writes only. Means in requests per second, three rounds, no errors:

- Insert at 1: BHB 55.4, PHP-1 1418.0, PHP-8 1087.9, PHP-8F 78.2.
- Insert at 8: BHB 277.2, PHP-1 1742.4, PHP-8 3079.0, PHP-8F 1494.5.
- Update at 1: BHB 54.0, PHP-1 1423.9, PHP-8 1110.5, PHP-8F 82.1.
- Update at 8: BHB 283.2, PHP-1 1647.5, PHP-8 3309.7, PHP-8F 1639.5.

With matching flushes PHP is about 1.4 to 1.5 times as fast as BHB one request at a time, instead of about 26 times. At concurrency 8 it stays five to six times as fast.

Clients that open a new connection for every request can run out of local ports after about 16,000 requests on macOS. It looks like a failed request but never reaches the server. Separate stress runs totalling 63,205 answered requests, 25,259 of them concurrent updates, had no other failures and passed integrity_check.

### With the complete first version

The same machine and versions, with functions, exceptions and file functions built and Bloodbook using functions for its queries and validation. Bloodbook now has a unique index on contact and note text, which makes the seeded database 3.7 MB instead of 2.7. Three rounds, no errors. Means in requests per second for BHB, PHP-1 and PHP-8:

- Static CSS at 1: 7,174, 14,224 and 2,442. At 8: 27,386, 33,759 and 9,277.
- List at 1: 325, 1,540 and 1,044. At 8: 1,606, 2,046 and 4,224.
- Search at 1: 142, 286 and 237. At 8: 748, 294 and 1,037.
- Detail at 1: 362, 1,889 and 1,297. At 8: 1,650, 2,463 and 5,484.
- Form at 1: 466, 6,227 and 1,982. At 8: 1,879, 9,954 and 7,691.
- JSON list at 1: 343, 1,755 and 1,106. At 8: 1,681, 1,915 and 5,283.
- Insert at 1: 52, 1,512 and 1,044, with PHP-8F at 77. At 8: 189, 1,782 and 2,786, with PHP-8F at 1,645.
- Update at 1: 51, 1,476 and 1,047, with PHP-8F at 78. At 8: 194, 1,713 and 3,638, with PHP-8F at 1,227.

Pages that read are slightly faster than before. Concurrent writes fell by a third, and the cause is the larger database, not BHB. Six interleaved rounds of inserts at concurrency 8 gave 280 requests per second for the old binary with the old Bloodbook, 286 for the new binary with the old Bloodbook and 190 for the new binary with the new one. bsqlite checks a database when it opens it for writing, so that cost probably grows with the file.

Rendering bench/table.bhb took 0.4082, 0.4071 and 0.4046 ms, against 0.536, 0.530 and 0.531 ms for PHP with OPcache and the JIT off and 0.495, 0.496 and 0.490 ms with the tracing JIT. Cold start over 50 runs was 1.4 ms for hello.bhb and 2.0 ms for table.bhb, against 40.7 and 45.6 ms for PHP.

### Linux

The same default run on a fanless four-core x86-64 machine with Ubuntu 26.04, Blood 0.0.26 and PHP 8.5.4, with the old server that opened databases in each request. It took 60 seconds. Its databases were in /tmp, a RAM disk on this machine, so its write figures include no disk flushes (see Linux with database processes). Every body, redirect and write check passed, and so did every integrity check. The machine is slower than the M4 and has half the cores, so the comparison that matters is between servers, not between machines. PHP-8F is identical to PHP-8 here, because SQLite's full flush setting only changes anything on Apple systems. Means in requests per second for BHB, PHP-1 and PHP-8:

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
- BHB's writes get slower with concurrency. A separate run of 112 inserts at each level, BHB alone, gave 70, 121, 87 and 85 requests per second at concurrency 1, 2, 4 and 8, with 95th percentiles of 16, 22, 115 and 253 ms. The CPU was only 50 to 60% busy from concurrency 2 upwards, so the requests were mostly waiting. A Python connection kept open on the same database, which stops each request's close from copying the log back, raised single inserts to 96 per second but left the concurrent results unchanged. Measured later without BHB, the cause is bsqlite's writer admission rather than how writers wait for the lock (see bsqlite without BHB, Linux).

Single-insert results varied between 70 and 122 requests per second across runs.

### Request costs before and after reader reuse

Temporary instrumented release builds timed 60 sequential loopback requests after five warmups each. The figures below are arithmetic means in milliseconds. In order they measure process launch through child input decoding, loading and compiling all source files, opening the database, preparing and executing queries including row conversion, remaining evaluation and rendering, closing databases, then the remaining HTTP and process overhead including client work and reaping. Small differences in the totals are rounding.

- List before reuse took 4.352 ms (1.451, 0.343, 0.835, 0.550, 0.125, 0.397, 0.649). After reuse it took 3.303 ms (1.358, 0.332, 0.272, 0.496, 0.111, 0.122, 0.612).
- Detail before reuse took 3.691 ms (1.348, 0.391, 0.815, 0.099, 0.101, 0.368, 0.568). After reuse it took 2.736 ms (1.301, 0.378, 0.267, 0.088, 0.091, 0.101, 0.510).
- Insert before reuse took 18.144 ms (1.491, 0.413, 2.195, 4.964, 0.049, 8.337, 0.694). After reuse it took 17.859 ms (1.448, 0.402, 2.141, 4.826, 0.048, 8.341, 0.654). The insert path opens a writer directly. The difference is ordinary timing variation.

Two queries previously opened and closed four readers. Sharing one within a request saved about 0.85 ms of database setup and teardown. No query results or database handles survive the request. The remaining large costs are process isolation for reads and durable commits plus final close for writes.

### With database processes

Plain bhb serve now keeps connections as BHB-DP did here, with the lighter writer checks measured in the next section.

On the Mac, keeping connections made the largest difference with one client. BHB-DP served about seven times as many writes as BHB and about 30% more list and JSON requests. With eight clients it served 16% more inserts and 18% more updates, but the slowest writes took longer. PHP-8 still served every dynamic page faster than either BHB server at both loads. The new form runs no query and was slightly slower with BHB-DP, within the variation between rounds. BHB-DP beat PHP-8F on sequential writes and lost to it with eight clients.

These runs used the Apple M4 on macOS 27.3.1, the release build at ba5cc21 with Blood 0.0.26 and PHP 8.6.1 on 2026-12-31. BHB-DP adds --database-processes to bhb serve. It keeps eight database processes and still starts an interpreter per dynamic request. PHP-1, PHP-8 and PHP-8F use the settings above, including CLI OPcache without JIT. Of the PHP servers only PHP-8F requests full checkpoint flushes. It still uses a weaker commit flush than bsqlite.

uv run bench/crud.py --verify passed on all five servers before timing. A temporary driver called the same serve, verify, trial, memory and integrity functions, reading two more percentiles from ApacheBench's CSV. Each server started with its own 10,000 contacts and 20,000 notes. Three rounds at scale 1 rotated the starting server, with fresh loopback connections and the counts in Setup. After the usual runs at 1 and 8, the same servers ran inserts and updates at 2 and 4, then the list again. Each write round sent 112 POSTs without following the 303 redirects. Updates targeted contact 42. There were no request errors. All database checks passed.

Each line gives the server and client count, mean throughput ± sample standard deviation (minimum–maximum), then p50/p95/p99 in milliseconds. Each percentile is the median of the three round values. Writes also give the largest response time across all three rounds as a fourth value and the range of the three p95s. With 112 requests ApacheBench reported the same p99 and maximum in each round, so the third and fourth latency figures compare the middle and worst of three maxima.

- Static CSS
  - BHB at 1 averaged 6993.6 ± 619.2 (6285.6–7434.1) requests/s, 0.13/0.14/0.14 ms.
  - BHB-DP at 1 averaged 7386.7 ± 125.1 (7246.9–7488.3) requests/s, 0.13/0.14/0.14 ms.
  - PHP-1 at 1 averaged 14207.4 ± 195.9 (13981.3–14323.7) requests/s, 0.06/0.07/0.08 ms.
  - PHP-8 at 1 averaged 2516.1 ± 15.8 (2499.9–2531.5) requests/s, 0.39/0.42/0.44 ms.
  - BHB at 8 averaged 27010.3 ± 377.3 (26643.6–27397.3) requests/s, 0.28/0.39/0.44 ms.
  - BHB-DP at 8 averaged 26310.7 ± 752.6 (25471.2–26925.2) requests/s, 0.29/0.40/0.45 ms.
  - PHP-1 at 8 averaged 32496.4 ± 881.2 (31825.2–33494.3) requests/s, 0.24/0.27/0.31 ms.
  - PHP-8 at 8 averaged 9261.5 ± 444.9 (8775.7–9649.0) requests/s, 0.81/1.69/2.33 ms.

- List
  - BHB at 1 averaged 320.1 ± 17.3 (300.2–330.4) requests/s, 3.0/3.3/4.5 ms.
  - BHB-DP at 1 averaged 417.5 ± 4.5 (413.5–422.4) requests/s, 2.4/2.5/2.9 ms.
  - PHP-1 at 1 averaged 1689.4 ± 19.1 (1669.9–1708.1) requests/s, 0.57/0.66/0.86 ms.
  - PHP-8 at 1 averaged 1006.3 ± 66.2 (958.2–1081.8) requests/s, 0.94/1.07/1.16 ms.
  - BHB at 8 averaged 1504.8 ± 55.5 (1441.2–1543.6) requests/s, 4.5/7.9/11.1 ms.
  - BHB-DP at 8 averaged 1706.1 ± 86.5 (1606.2–1757.2) requests/s, 4.3/6.3/7.2 ms.
  - PHP-1 at 8 averaged 1785.0 ± 271.2 (1471.8–1946.5) requests/s, 4.02/4.61/4.81 ms.
  - PHP-8 at 8 averaged 4934.3 ± 403.7 (4468.1–5169.3) requests/s, 1.43/2.60/3.29 ms.

- Search
  - BHB at 1 averaged 141.1 ± 1.6 (139.3–142.5) requests/s, 7.1/7.4/7.5 ms.
  - BHB-DP at 1 averaged 158.1 ± 0.8 (157.3–158.7) requests/s, 6.3/6.6/7.9 ms.
  - PHP-1 at 1 averaged 285.1 ± 9.9 (273.9–292.5) requests/s, 3.44/3.65/3.82 ms.
  - PHP-8 at 1 averaged 232.4 ± 22.0 (207.2–247.7) requests/s, 4.04/4.68/5.33 ms.
  - BHB at 8 averaged 724.0 ± 3.3 (720.2–725.9) requests/s, 9.5/13.9/14.9 ms.
  - BHB-DP at 8 averaged 775.8 ± 2.7 (773.4–778.8) requests/s, 9.2/12.0/13.0 ms.
  - PHP-1 at 8 averaged 292.2 ± 1.9 (290.5–294.3) requests/s, 27.27/27.73/27.77 ms.
  - PHP-8 at 8 averaged 1233.4 ± 19.2 (1215.2–1253.4) requests/s, 5.75/8.69/9.15 ms.

- Detail
  - BHB at 1 averaged 351.9 ± 5.4 (346.6–357.4) requests/s, 2.8/3.1/3.5 ms.
  - BHB-DP at 1 averaged 397.8 ± 14.1 (388.0–413.9) requests/s, 2.3/2.5/2.8 ms.
  - PHP-1 at 1 averaged 1934.9 ± 107.0 (1865.0–2058.0) requests/s, 0.48/0.59/0.83 ms.
  - PHP-8 at 1 averaged 1295.0 ± 26.1 (1279.3–1325.2) requests/s, 0.81/0.90/1.13 ms.
  - BHB at 8 averaged 1520.0 ± 32.9 (1485.6–1551.2) requests/s, 4.5/8.3/10.4 ms.
  - BHB-DP at 8 averaged 1670.5 ± 110.1 (1544.2–1746.3) requests/s, 4.3/6.5/7.0 ms.
  - PHP-1 at 8 averaged 2385.9 ± 70.2 (2305.7–2436.5) requests/s, 3.19/3.83/4.22 ms.
  - PHP-8 at 8 averaged 5165.0 ± 635.2 (4761.4–5897.2) requests/s, 1.21/2.80/11.68 ms.

- New form
  - BHB at 1 averaged 457.9 ± 9.7 (448.1–467.5) requests/s, 2.1/2.2/2.4 ms.
  - BHB-DP at 1 averaged 452.2 ± 10.3 (441.7–462.3) requests/s, 2.2/2.3/2.4 ms.
  - PHP-1 at 1 averaged 5585.6 ± 54.4 (5532.6–5641.4) requests/s, 0.16/0.22/0.26 ms.
  - PHP-8 at 1 averaged 1927.1 ± 370.0 (1500.0–2150.7) requests/s, 0.46/0.52/0.55 ms.
  - BHB at 8 averaged 1945.9 ± 138.6 (1786.4–2036.8) requests/s, 3.6/5.9/6.5 ms.
  - BHB-DP at 8 averaged 1910.1 ± 55.8 (1846.2–1949.7) requests/s, 3.8/5.8/6.3 ms.
  - PHP-1 at 8 averaged 7466.9 ± 1209.3 (6070.8–8187.3) requests/s, 0.95/1.00/1.12 ms.
  - PHP-8 at 8 averaged 7529.0 ± 41.8 (7481.7–7561.1) requests/s, 1.07/1.66/1.79 ms.

- JSON list
  - BHB at 1 averaged 318.8 ± 5.2 (313.1–323.3) requests/s, 3.0/3.5/4.2 ms.
  - BHB-DP at 1 averaged 420.1 ± 0.9 (419.2–420.9) requests/s, 2.3/2.5/2.7 ms.
  - PHP-1 at 1 averaged 1768.3 ± 49.9 (1711.1–1802.9) requests/s, 0.54/0.64/0.71 ms.
  - PHP-8 at 1 averaged 1108.9 ± 16.7 (1096.2–1127.8) requests/s, 0.92/1.03/1.13 ms.
  - BHB at 8 averaged 1530.9 ± 69.8 (1450.8–1578.6) requests/s, 4.4/7.9/9.9 ms.
  - BHB-DP at 8 averaged 1728.9 ± 138.7 (1568.8–1809.8) requests/s, 4.2/6.0/6.8 ms.
  - PHP-1 at 8 averaged 2033.8 ± 34.3 (1996.8–2064.6) requests/s, 3.80/4.41/4.75 ms.
  - PHP-8 at 8 averaged 5177.7 ± 242.1 (4903.6–5362.2) requests/s, 1.39/2.46/3.35 ms.

- Insert
  - BHB at 1 averaged 51.1 ± 0.8 (50.3–51.8) requests/s, 19.1/21.1/27.3/29.0 ms, p95 range 20.7–23.0 ms.
  - BHB-DP at 1 averaged 358.9 ± 11.6 (346.2–369.1) requests/s, 2.7/3.0/8.2/12.5 ms, p95 range 2.9–3.1 ms.
  - PHP-1 at 1 averaged 1487.9 ± 27.7 (1457.5–1511.6) requests/s, 0.65/0.77/1.04/1.06 ms, p95 range 0.77–0.80 ms.
  - PHP-8 at 1 averaged 1046.8 ± 40.5 (1008.2–1089.0) requests/s, 1.00/1.14/1.36/4.71 ms, p95 range 1.11–1.15 ms.
  - PHP-8F at 1 averaged 78.5 ± 0.8 (77.7–79.1) requests/s, 12.89/13.27/19.01/19.53 ms, p95 range 13.24–13.34 ms.
  - BHB at 2 averaged 187.3 ± 1.4 (186.2–188.9) requests/s, 10.1/10.9/19.9/20.3 ms, p95 range 10.7–11.6 ms.
  - BHB-DP at 2 averaged 222.7 ± 3.2 (219.9–226.2) requests/s, 8.5/15.5/25.8/29.6 ms, p95 range 11.5–15.7 ms.
  - PHP-1 at 2 averaged 1715.0 ± 36.0 (1683.9–1754.4) requests/s, 1.13/1.29/1.46/1.55 ms, p95 range 1.23–1.33 ms.
  - PHP-8 at 2 averaged 1883.2 ± 55.5 (1839.3–1945.6) requests/s, 0.83/2.14/4.84/5.76 ms, p95 range 2.09–2.15 ms.
  - PHP-8F at 2 averaged 189.1 ± 116.4 (117.2–323.4) requests/s, 11.91/20.19/562.95/758.96 ms, p95 range 19.57–22.00 ms.
  - BHB at 4 averaged 195.8 ± 5.2 (189.8–199.1) requests/s, 17.3/41.1/49.6/55.7 ms, p95 range 33.4–44.2 ms.
  - BHB-DP at 4 averaged 217.4 ± 12.2 (206.8–230.7) requests/s, 8.5/69.7/179.0/533.7 ms, p95 range 26.3–84.4 ms.
  - PHP-1 at 4 averaged 1677.7 ± 42.1 (1648.6–1725.9) requests/s, 2.28/2.63/2.83/5.55 ms, p95 range 2.56–2.64 ms.
  - PHP-8 at 4 averaged 3377.2 ± 213.7 (3180.1–3604.3) requests/s, 0.72/2.28/12.30/12.39 ms, p95 range 2.24–4.49 ms.
  - PHP-8F at 4 averaged 1602.8 ± 264.6 (1439.2–1908.1) requests/s, 0.70/9.79/38.83/40.14 ms, p95 range 8.33–11.15 ms.
  - BHB at 8 averaged 188.9 ± 3.0 (185.5–191.4) requests/s, 23.1/133.3/197.6/251.0 ms, p95 range 115.5–133.9 ms.
  - BHB-DP at 8 averaged 219.1 ± 3.9 (215.5–223.2) requests/s, 8.4/191.6/358.0/449.6 ms, p95 range 148.4–207.1 ms.
  - PHP-1 at 8 averaged 1718.6 ± 17.6 (1707.5–1738.9) requests/s, 4.53/5.21/5.38/5.57 ms, p95 range 5.01–5.33 ms.
  - PHP-8 at 8 averaged 2553.6 ± 175.0 (2356.5–2690.6) requests/s, 0.93/5.50/40.38/41.17 ms, p95 range 4.81–11.01 ms.
  - PHP-8F at 8 averaged 1815.9 ± 562.7 (1273.7–2397.1) requests/s, 0.72/11.32/32.04/70.12 ms, p95 range 10.75–12.48 ms.

- Update
  - BHB at 1 averaged 50.5 ± 0.8 (49.8–51.3) requests/s, 19.9/21.1/26.9/30.5 ms, p95 range 21.0–21.9 ms.
  - BHB-DP at 1 averaged 361.2 ± 3.9 (357.6–365.4) requests/s, 2.8/3.0/3.9/4.1 ms, p95 range 2.9–3.1 ms.
  - PHP-1 at 1 averaged 1294.3 ± 225.4 (1046.3–1486.7) requests/s, 0.65/0.80/6.05/9.56 ms, p95 range 0.78–0.81 ms.
  - PHP-8 at 1 averaged 1030.6 ± 29.7 (999.9–1059.2) requests/s, 1.00/1.15/1.36/1.57 ms, p95 range 1.14–1.17 ms.
  - PHP-8F at 1 averaged 78.9 ± 0.8 (78.4–79.9) requests/s, 12.84/13.23/17.98/18.01 ms, p95 range 13.22–13.25 ms.
  - BHB at 2 averaged 179.0 ± 2.5 (176.1–180.6) requests/s, 10.5/11.0/22.3/26.1 ms, p95 range 11.0–12.4 ms.
  - BHB-DP at 2 averaged 228.5 ± 1.1 (227.6–229.7) requests/s, 8.4/11.1/31.0/32.6 ms, p95 range 11.0–11.2 ms.
  - PHP-1 at 2 averaged 1648.3 ± 42.4 (1603.2–1687.4) requests/s, 1.16/1.36/1.54/3.63 ms, p95 range 1.34–1.39 ms.
  - PHP-8 at 2 averaged 1836.2 ± 76.1 (1751.5–1898.9) requests/s, 0.89/2.17/4.78/5.79 ms, p95 range 2.14–2.19 ms.
  - PHP-8F at 2 averaged 195.3 ± 82.0 (109.8–273.2) requests/s, 4.95/22.65/125.19/659.92 ms, p95 range 13.32–32.77 ms.
  - BHB at 4 averaged 197.1 ± 11.6 (188.3–210.2) requests/s, 17.7/34.6/52.6/67.8 ms, p95 range 30.2–45.1 ms.
  - BHB-DP at 4 averaged 224.6 ± 6.6 (217.5–230.4) requests/s, 8.5/60.2/230.4/313.8 ms, p95 range 59.5–70.7 ms.
  - PHP-1 at 4 averaged 1630.7 ± 17.9 (1613.0–1648.8) requests/s, 2.36/2.74/3.03/3.24 ms, p95 range 2.59–2.92 ms.
  - PHP-8 at 4 averaged 2999.2 ± 288.8 (2727.7–3302.6) requests/s, 0.73/3.26/10.83/39.88 ms, p95 range 2.33–4.63 ms.
  - PHP-8F at 4 averaged 1582.1 ± 416.6 (1101.1–1830.9) requests/s, 0.69/4.46/47.01/48.42 ms, p95 range 4.41–14.51 ms.
  - BHB at 8 averaged 187.8 ± 4.1 (183.3–191.2) requests/s, 22.3/122.7/204.2/252.8 ms, p95 range 106.4–146.8 ms.
  - BHB-DP at 8 averaged 221.2 ± 5.5 (214.9–225.2) requests/s, 8.5/165.4/291.5/376.9 ms, p95 range 140.0–204.2 ms.
  - PHP-1 at 8 averaged 1644.4 ± 13.9 (1636.2–1660.4) requests/s, 4.70/5.39/5.67/6.63 ms, p95 range 4.99–5.49 ms.
  - PHP-8 at 8 averaged 2447.9 ± 642.7 (1776.5–3057.3) requests/s, 0.81/5.36/23.54/61.67 ms, p95 range 5.00–10.96 ms.
  - PHP-8F at 8 averaged 1096.3 ± 363.3 (678.4–1337.5) requests/s, 0.72/13.52/70.95/151.95 ms, p95 range 11.37–40.34 ms.

- List again after 1,344 inserts and 1,344 updates per server
  - BHB at 1 averaged 317.7 ± 1.0 (316.6–318.6) requests/s, 3.2/3.4/3.5 ms.
  - BHB-DP at 1 averaged 405.8 ± 1.4 (404.8–407.4) requests/s, 2.5/2.6/2.8 ms.
  - PHP-1 at 1 averaged 1630.9 ± 14.5 (1614.5–1642.1) requests/s, 0.59/0.69/0.75 ms.
  - PHP-8 at 1 averaged 1058.7 ± 64.4 (986.7–1110.9) requests/s, 0.96/1.08/1.21 ms.
  - BHB at 8 averaged 1439.0 ± 92.2 (1335.1–1510.7) requests/s, 4.7/8.5/11.5 ms.
  - BHB-DP at 8 averaged 1714.8 ± 65.3 (1639.8–1759.5) requests/s, 4.3/6.1/7.1 ms.
  - PHP-1 at 8 averaged 1898.1 ± 19.7 (1877.7–1917.2) requests/s, 4.06/4.79/5.01 ms.
  - PHP-8 at 8 averaged 5004.1 ± 75.3 (4927.3–5077.8) requests/s, 1.41/2.63/3.56 ms.

#### Reading before and after the first write

Verification itself writes to the database. To compare readers with kept writers, three more rounds started fresh servers and seeds, alternating which server went first. Each served 320 list requests at each load, updated contact 42 112 times at concurrency 8 and served the same lists again. The row count stayed fixed. The difference between the two BHB-DP list runs was small compared with the advantage over BHB.

- Before any write
  - BHB at 1 averaged 317.5 ± 1.6 (315.8–318.9) requests/s, 3.1/3.4/3.6 ms.
  - BHB-DP at 1 averaged 395.1 ± 5.3 (389.9–400.5) requests/s, 2.5/2.6/2.8 ms.
  - BHB at 8 averaged 1517.1 ± 7.4 (1511.0–1525.4) requests/s, 4.6/7.9/10.1 ms.
  - BHB-DP at 8 averaged 1735.5 ± 2.9 (1733.2–1738.8) requests/s, 4.3/6.4/7.3 ms.

- After updates
  - BHB at 1 averaged 317.2 ± 1.5 (316.0–318.9) requests/s, 3.2/3.4/3.6 ms.
  - BHB-DP at 1 averaged 394.8 ± 8.3 (385.9–402.4) requests/s, 2.5/2.6/3.0 ms.
  - BHB at 8 averaged 1509.5 ± 16.1 (1493.1–1525.2) requests/s, 4.6/8.0/9.8 ms.
  - BHB-DP at 8 averaged 1702.6 ± 8.0 (1697.0–1711.7) requests/s, 4.3/6.5/10.9 ms.

#### Why writes queue

After an insert the database process tries to clear the native insert id before handing the writer to another request. It starts BEGIN IMMEDIATE, creates a table, inserts rowid zero and rolls back. The table disappears and the zero survives. If the lock is busy, the process closes the writer immediately. The next write on that slot pays for a new open.

The extra opens after failed resets explain little of the delay. A kept connection can repeat the full writer admission check while holding the WAL write lock. When another connection commits, bsqlite can see a changed snapshot after it gets the lock. In pkg/bsqlite/session/control.blood, ensure_fresh_session_in calls refresh_session_state, which sends the shared writer through admit_writer_catalog again. This explains how the page walk can make other writers wait even though a loop of opens alone did not block a kept writer in section 5. It is https://github.com/anomalyco/blood/issues/2393, and a standalone program measuring it with several processes is posted in https://github.com/anomalyco/blood/issues/2393#issuecomment-8258910078.

Two separate runs of three rounds each used temporary copies of BHB and its pinned bsqlite. Each compared the usual immediate reset with a reset allowed to wait up to the normal five seconds. They repeated verification and a 320-request list at concurrency 8 before the writes, then used the same write order as above. The first run logged connection reuse, open retries, resets, actual lock sleeps and automatic checkpoints by process and session. The second also timed full admission and the WAL write lock. The probes and the change to the timeout were confined to disposable builds. The HTTP figures above and the reset comparison below used no probes.

Each count below is out of 672 requests, with the range per round of 112 in parentheses where it varied. Counts overlap. A request using the same writer for the initial read and the update counts once. A wait means at least one bsqlite backoff sleep or BHB busy retry. No open needed a busy retry. All failed resets returned Busy and closed the writer. Updates never ran a reset.

- Usual reset without waiting
  - At 1 client, 672 inserts reused a writer and 0 waited. No reset failed.
  - At 2 clients, 657 (107–111) inserts reused a writer and 506 (76–93) waited. There were 15 failed resets (1–4).
  - At 4 clients, 641 (105–108) inserts reused a writer and 609 (96–105) waited. There were 31 failed resets (4–7).
  - At 8 clients, 625 (100–108) inserts reused a writer and 625 (101–106) waited. There were 33 failed resets (4–8).
  - At 1 client, 672 updates reused a writer and 0 waited.
  - At 2 clients, 672 updates reused a writer and 592 (91–102) waited.
  - At 4 clients, 672 updates reused a writer and 618 (95–108) waited.
  - At 8 clients, 672 updates reused a writer and 650 (107–109) waited.

- Reset with the five-second timeout, no failures at any load
  - At 1 client, 672 inserts reused a writer and 0 waited. No reset waited.
  - At 2 clients, 672 inserts reused a writer and 569 (91–98) waited. The reset itself waited on 11 requests (1–3).
  - At 4 clients, 672 inserts reused a writer and 610 (99–105) waited. The reset itself waited on 23 requests (2–7).
  - At 8 clients, 658 (105–112) inserts reused a writer and 633 (103–108) waited. The reset itself waited on 44 requests (4–13).
  - At 1 client, 672 updates reused a writer and 0 waited.
  - At 2 clients, 672 updates reused a writer and 584 (89–102) waited.
  - At 4 clients, 672 updates reused a writer and 629 (103–108) waited.
  - At 8 clients, 672 updates reused a writer and 643 (106–108) waited.

With the usual reset at eight clients, 33 of the 47 writer opens in 672 inserts followed a failed reset. The other 14 opens were the first writes on the seven additional slots in each run. All 672 updates reused a writer and 650 waited. There were just two automatic checkpoints in those 672 inserts and none in the updates.

In the second run, with the usual reset and 336 requests of each kind, the contrast between one and eight clients was clear.

- With one client there were no full admissions under the write lock and no sleeps for either operation. With eight, 294 of 314 inserts on reused writers and 323 of 336 updates on reused writers repeated full admission under the lock.
- At eight, the mean time per full admission under the lock was 3.15 ± 0.01 ms (3.14–3.16) for inserts and 3.19 ± 0.01 ms (3.18–3.20) for updates. Admission took 81.1 ± 3.2% (77.7–84.0) and 82.9 ± 1.1% (81.9–84.1) of total time holding the write lock respectively. These are means of the three round measurements, including probe overhead.
- Other writers sleep for 0.5 ms initially, doubling up to 10 ms per retry. A release does not wake them. For the six longest database sessions in each round at eight, measured from session start through cleanup before the final reply, actual sleep time summed across those sessions accounted for 96.4 ± 1.0% (95.4–97.4) of their combined time on inserts and 96.5 ± 0.5% (96.2–97.1) on updates. All those waits were for the WAL write lock. These timings exclude interpreter startup and HTTP.

#### Letting the reset wait

A separate paired run without counters alternated the usual binary and a local build changing only the reset timeout. It used the same setup and write sequence as the probes, three rounds per case. Updates serve as a control.

- Insert
  - No wait at 1 averaged 348.8 ± 17.2 (332.4–366.7) requests/s, 2.7/3.1/4.8/13.4 ms, p95 range 2.9–3.2 ms.
  - Wait at 1 averaged 350.7 ± 14.9 (337.0–366.6) requests/s, 2.7/3.0/3.7/13.4 ms, p95 range 2.9–3.0 ms.
  - No wait at 2 averaged 230.8 ± 9.2 (220.7–238.6) requests/s, 8.2/13.0/27.5/35.9 ms, p95 range 11.4–15.8 ms.
  - Wait at 2 averaged 230.4 ± 7.4 (222.8–237.7) requests/s, 8.3/11.3/17.7/25.9 ms, p95 range 11.2–11.4 ms.
  - No wait at 4 averaged 228.1 ± 3.8 (224.1–231.6) requests/s, 8.4/61.2/204.9/324.0 ms, p95 range 58.8–80.6 ms.
  - Wait at 4 averaged 223.0 ± 5.3 (218.0–228.5) requests/s, 8.4/74.3/192.7/207.8 ms, p95 range 72.4–94.9 ms.
  - No wait at 8 averaged 224.8 ± 4.0 (220.2–227.4) requests/s, 8.4/188.3/373.2/452.1 ms, p95 range 117.3–239.4 ms.
  - Wait at 8 averaged 218.3 ± 1.6 (216.5–219.5) requests/s, 8.4/166.2/363.7/482.9 ms, p95 range 150.6–176.7 ms.

- Update
  - No wait at 1 averaged 344.9 ± 17.6 (325.1–358.5) requests/s, 2.8/3.1/6.1/7.5 ms, p95 range 3.0–4.4 ms.
  - Wait at 1 averaged 337.0 ± 14.2 (327.7–353.4) requests/s, 2.8/3.1/6.8/7.2 ms, p95 range 3.0–5.7 ms.
  - No wait at 2 averaged 224.4 ± 6.2 (219.2–231.2) requests/s, 8.4/11.0/30.8/32.2 ms, p95 range 11.0–11.3 ms.
  - Wait at 2 averaged 236.2 ± 2.2 (234.2–238.6) requests/s, 8.3/11.1/30.6/85.8 ms, p95 range 11.0–11.4 ms.
  - No wait at 4 averaged 222.9 ± 2.3 (221.2–225.5) requests/s, 8.6/72.2/255.5/321.2 ms, p95 range 37.2–79.9 ms.
  - Wait at 4 averaged 221.3 ± 5.3 (215.9–226.6) requests/s, 8.5/72.3/228.2/254.0 ms, p95 range 70.0–91.0 ms.
  - No wait at 8 averaged 216.4 ± 5.4 (210.2–219.8) requests/s, 8.6/162.2/308.2/403.3 ms, p95 range 146.0–186.2 ms.
  - Wait at 8 averaged 218.6 ± 3.5 (215.9–222.6) requests/s, 8.5/180.1/386.4/400.8 ms, p95 range 162.9–185.1 ms.

Waiting prevented the 33 closures seen with the usual reset at eight clients, but moved some waiting into cleanup. In the more detailed trace the longest time asleep during a reset in each round averaged 257.7 ± 120.7 ms (187.3–397.1), against zero without waiting. The paired HTTP runs show no consistent gain in throughput or tail latency. At eight clients the insert p95 ranges overlap and the worst insert took longer with waiting.

Keep the immediate reset. When a deleted row's id is reused, the new insert can leave the same native id as the previous request. An update on conflict can leave the same counters too. Removing the reset while keeping the writer would make lastInsertId unreliable. Closing after every insert would preserve correctness at the cost of reopening and checking the database on the next write.

#### Resident memory and startup

After concurrent inserts, BHB-DP kept about 72 MiB resident against 5 MiB for BHB. During inserts its peak was close to PHP-8, about 100 against 103 MiB. Starting the eight children added about 13 ms to the first list response.

Three rounds started fresh servers in rotating order. Each took a CSS request, then 320 lists and 112 inserts at concurrency 8. The first three figures are idle MiB 150 ms after CSS, the lists and the inserts respectively. The last two are the sampled peaks during lists and inserts. Each is the mean ± sample standard deviation (minimum–maximum) across rounds. As above, ps sums each parent and its descendants, including database processes and any live interpreters. It can miss short requests and count shared pages more than once.

- BHB used 4.21 ± 0.01 (4.20–4.22), 5.21 ± 0.02 (5.19–5.22), 5.23 ± 0.03 (5.20–5.25), 27.54 ± 4.91 (23.25–32.89), 58.19 ± 0.86 (57.39–59.09) MiB.
- BHB-DP used 22.28 ± 0.02 (22.27–22.30), 60.52 ± 0.01 (60.52–60.53), 72.16 ± 0.46 (71.73–72.66), 73.14 ± 1.24 (71.70–73.89), 99.86 ± 0.39 (99.61–100.31) MiB.
- PHP-1 used 25.01 ± 0.02 (24.98–25.03), 27.92 ± 0.02 (27.91–27.94), 28.10 ± 0.02 (28.08–28.12), 27.94 ± 0.02 (27.92–27.95), 28.11 ± 0.05 (28.06–28.16) MiB.
- PHP-8 used 48.06 ± 0.59 (47.45–48.64), 98.92 ± 0.38 (98.58–99.33), 102.86 ± 0.48 (102.45–103.39), 98.93 ± 0.33 (98.64–99.28), 102.88 ± 0.47 (102.45–103.39) MiB.
- PHP-8F used 47.70 ± 0.36 (47.33–48.05), 98.24 ± 1.16 (97.12–99.44), 102.42 ± 1.06 (101.38–103.50), 98.29 ± 1.14 (97.19–99.47), 102.48 ± 1.02 (101.48–103.53) MiB.

For startup, 30 pairs alternated launch order on the same prepared seed with warm filesystem caches. A Python client timed from just before starting the process on port zero until it read the listening line from standard error, then through the complete first HTTP 200 response to GET /. All bodies matched. There was no readiness polling delay, earlier request, seeding or shutdown in the timed interval. BHB-DP waits for all eight children before announcing the port.

- BHB announced the port in 2.50 ± 0.18 (2.24–3.15) ms and completed the first list in 5.80 ± 0.51 (5.42–8.31) ms from launch.
- BHB-DP announced the port in 15.30 ± 0.75 (14.43–16.32) ms and completed the first list in 18.87 ± 0.76 (18.01–20.11) ms from launch.

### With lightly checked writers in database processes

Plain bhb serve now works as BHB-DP did here, and BHB in these results means the old server that opened databases in each request.

At eight clients BHB-DP went from 219 to 1,074 inserts/s and from 221 to 964 updates/s. Insert p95 fell from 191.6 to 13.3 ms and update p95 from 165.4 to 21.9 ms. At two clients inserts rose from 223 to 555 per second and updates from 229 to 611. Both rates peaked at four clients, up from 217 to 1,141 inserts/s and from 225 to 1,040 updates/s. Sequential rates changed little, from 359 to 357 inserts/s and from 361 to 352 updates/s. The list went from 418 to 409 requests/s at one client and from 1,706 to 1,717 at eight. PHP-8 was still about twice as fast on inserts and three times as fast on updates at eight. PHP-8F also averaged more writes at eight, with more variation between rounds.

In the earlier BHB-DP runs, a kept writer could repeat full admission after another connection committed. Now each database process checks the whole file before opening a writer it will keep. It checks the directory and file identities across the two opens. The kept writer can refresh after another connection commits without repeating the walk. Damage in place can go undetected until the next full check. The insert id reset and disk flush settings stayed the same.

On the same Apple M4 with macOS 27.3.1, the release build at 714e144 used Blood 0.0.26 on 2026-12-31. PHP 8.6.1 ran with CLI OPcache enabled and JIT disabled as above. Of the PHP servers only PHP-8F requested full checkpoint flushes. All five servers passed uv run bench/crud.py --verify. A temporary driver used the same serve, verify, trial, memory and integrity helpers and read p99 and the maximum from ApacheBench's CSV. Each of three rounds started fresh servers and separate WAL databases with 10,000 contacts and 20,000 notes, rotating the starting server. Verification ran first, including its writes. The list ran at 1 and 8 clients, then inserts at 1 and 8 and updates at 1 and 8, then inserts at 2 and 4 and updates at 2 and 4. Each trial used fresh loopback connections for 320 lists or 112 POSTs, checking the 303 responses without following them. Updates targeted contact 42. There were no request errors. All integrity, foreign key, count and revision checks passed.

As above, rates are means ± sample standard deviations (minimum–maximum) across rounds. Latencies give the median of each round's p50/p95/p99 in milliseconds. Writes add the largest time seen over all rounds and the range of p95s. With 112 requests ApacheBench gave the same p99 and maximum in each round.

- List
  - BHB at 1 averaged 324.9 ± 6.4 (319.3–331.9) requests/s, 3.1/3.4/3.5 ms.
  - BHB-DP at 1 averaged 408.8 ± 4.9 (403.7–413.6) requests/s, 2.4/2.6/2.6 ms.
  - PHP-1 at 1 averaged 1681.9 ± 18.9 (1660.6–1696.7) requests/s, 0.58/0.66/0.73 ms.
  - PHP-8 at 1 averaged 1106.1 ± 38.8 (1070.0–1147.0) requests/s, 0.94/1.07/1.21 ms.
  - PHP-8F at 1 averaged 1103.0 ± 39.3 (1062.4–1140.9) requests/s, 0.95/1.06/1.13 ms.
  - BHB at 8 averaged 1498.3 ± 27.1 (1470.5–1524.6) requests/s, 4.7/7.8/9.8 ms.
  - BHB-DP at 8 averaged 1717.0 ± 3.8 (1713.7–1721.2) requests/s, 4.3/6.3/7.1 ms.
  - PHP-1 at 8 averaged 1973.8 ± 17.9 (1960.7–1994.2) requests/s, 3.94/4.42/4.55 ms.
  - PHP-8 at 8 averaged 4962.3 ± 286.9 (4647.6–5209.5) requests/s, 1.39/2.60/5.42 ms.
  - PHP-8F at 8 averaged 5101.8 ± 5.5 (5095.9–5106.7) requests/s, 1.44/2.44/3.29 ms.

- Insert
  - BHB at 1 averaged 50.8 ± 0.4 (50.5–51.2) requests/s, 19.7/21.1/26.1/26.9 ms, p95 range 21.1–21.1 ms.
  - BHB-DP at 1 averaged 356.9 ± 2.6 (354.2–359.3) requests/s, 2.7/3.3/5.1/7.7 ms, p95 range 3.1–3.5 ms.
  - PHP-1 at 1 averaged 1435.6 ± 36.3 (1394.6–1463.9) requests/s, 0.67/0.82/1.15/1.75 ms, p95 range 0.80–0.83 ms.
  - PHP-8 at 1 averaged 986.1 ± 71.9 (920.3–1062.9) requests/s, 1.06/1.21/1.47/1.74 ms, p95 range 1.19–1.28 ms.
  - PHP-8F at 1 averaged 79.2 ± 2.0 (77.7–81.4) requests/s, 12.12/13.23/18.46/20.08 ms, p95 range 13.17–13.79 ms.
  - BHB at 2 averaged 187.3 ± 3.3 (184.8–191.0) requests/s, 9.9/10.7/26.4/27.5 ms, p95 range 10.4–11.5 ms.
  - BHB-DP at 2 averaged 554.9 ± 29.0 (522.4–578.3) requests/s, 3.0/4.4/22.9/44.9 ms, p95 range 4.1–4.7 ms.
  - PHP-1 at 2 averaged 1703.2 ± 18.8 (1684.1–1721.7) requests/s, 1.14/1.33/1.47/1.53 ms, p95 range 1.26–1.36 ms.
  - PHP-8 at 2 averaged 1828.6 ± 52.8 (1781.6–1885.7) requests/s, 0.87/2.11/4.72/5.69 ms, p95 range 2.10–2.13 ms.
  - PHP-8F at 2 averaged 477.8 ± 47.5 (437.2–530.0) requests/s, 0.64/22.13/39.37/57.66 ms, p95 range 20.19–22.23 ms.
  - BHB at 4 averaged 199.5 ± 3.4 (197.0–203.4) requests/s, 16.1/39.7/62.7/70.0 ms, p95 range 38.4–46.6 ms.
  - BHB-DP at 4 averaged 1141.0 ± 20.7 (1126.8–1164.7) requests/s, 3.2/4.3/8.0/12.4 ms, p95 range 4.2–4.4 ms.
  - PHP-1 at 4 averaged 1716.5 ± 27.8 (1685.6–1739.3) requests/s, 2.21/2.56/2.83/5.08 ms, p95 range 2.54–2.73 ms.
  - PHP-8 at 4 averaged 3025.9 ± 339.2 (2719.0–3390.0) requests/s, 0.71/2.11/22.87/24.93 ms, p95 range 1.91–2.20 ms.
  - PHP-8F at 4 averaged 1504.9 ± 496.1 (995.8–1986.9) requests/s, 0.68/7.41/32.44/81.33 ms, p95 range 4.87–11.17 ms.
  - BHB at 8 averaged 191.2 ± 0.4 (190.9–191.7) requests/s, 23.7/104.6/177.6/222.5 ms, p95 range 101.6–122.2 ms.
  - BHB-DP at 8 averaged 1074.2 ± 22.9 (1055.6–1099.8) requests/s, 5.0/13.3/53.8/60.8 ms, p95 range 13.2–14.9 ms.
  - PHP-1 at 8 averaged 1650.3 ± 9.8 (1639.6–1658.8) requests/s, 4.76/5.29/5.50/5.59 ms, p95 range 5.04–5.29 ms.
  - PHP-8 at 8 averaged 2293.9 ± 498.8 (1732.5–2686.2) requests/s, 0.81/5.32/40.67/63.30 ms, p95 range 4.90–10.70 ms.
  - PHP-8F at 8 averaged 1307.1 ± 306.4 (1000.1–1612.9) requests/s, 0.71/13.05/70.43/100.43 ms, p95 range 11.67–15.29 ms.

- Update
  - BHB at 1 averaged 50.1 ± 0.2 (49.9–50.3) requests/s, 19.9/21.3/27.0/29.3 ms, p95 range 21.2–22.0 ms.
  - BHB-DP at 1 averaged 351.7 ± 12.6 (337.1–359.6) requests/s, 2.8/3.0/4.6/8.0 ms, p95 range 3.0–3.4 ms.
  - PHP-1 at 1 averaged 1451.1 ± 34.7 (1429.1–1491.1) requests/s, 0.65/0.76/1.31/3.30 ms, p95 range 0.76–0.81 ms.
  - PHP-8 at 1 averaged 1070.2 ± 78.8 (1006.1–1158.1) requests/s, 1.00/1.13/1.49/1.52 ms, p95 range 1.11–1.15 ms.
  - PHP-8F at 1 averaged 78.9 ± 0.2 (78.8–79.2) requests/s, 12.76/13.20/17.92/18.16 ms, p95 range 13.17–13.37 ms.
  - BHB at 2 averaged 187.2 ± 1.3 (185.8–188.2) requests/s, 10.2/10.8/20.2/22.0 ms, p95 range 10.7–10.9 ms.
  - BHB-DP at 2 averaged 611.4 ± 4.0 (606.9–614.0) requests/s, 3.2/3.6/4.5/4.6 ms, p95 range 3.5–3.6 ms.
  - PHP-1 at 2 averaged 1593.8 ± 59.6 (1525.3–1633.5) requests/s, 1.18/1.38/1.69/3.31 ms, p95 range 1.38–1.61 ms.
  - PHP-8 at 2 averaged 1815.0 ± 62.2 (1749.6–1873.4) requests/s, 0.88/2.15/4.50/4.83 ms, p95 range 2.12–2.29 ms.
  - PHP-8F at 2 averaged 173.1 ± 21.0 (149.0–187.7) requests/s, 5.03/22.17/206.51/453.12 ms, p95 range 21.79–22.34 ms.
  - BHB at 4 averaged 202.7 ± 3.7 (198.4–204.9) requests/s, 16.3/36.2/58.9/70.9 ms, p95 range 34.0–36.9 ms.
  - BHB-DP at 4 averaged 1039.5 ± 3.9 (1035.5–1043.2) requests/s, 3.6/4.8/8.3/9.0 ms, p95 range 4.7–5.1 ms.
  - PHP-1 at 4 averaged 1632.1 ± 29.8 (1601.9–1661.4) requests/s, 2.33/2.76/2.99/3.61 ms, p95 range 2.69–3.33 ms.
  - PHP-8 at 4 averaged 3142.0 ± 368.9 (2716.1–3359.5) requests/s, 0.72/2.33/5.89/22.37 ms, p95 range 2.17–4.30 ms.
  - PHP-8F at 4 averaged 1588.9 ± 335.7 (1312.9–1962.6) requests/s, 0.69/5.12/23.31/72.24 ms, p95 range 2.01–12.43 ms.
  - BHB at 8 averaged 194.7 ± 3.6 (191.5–198.6) requests/s, 23.2/124.8/249.4/268.4 ms, p95 range 111.3–126.7 ms.
  - BHB-DP at 8 averaged 964.4 ± 23.6 (944.7–990.6) requests/s, 5.4/21.9/46.7/99.9 ms, p95 range 13.5–23.1 ms.
  - PHP-1 at 8 averaged 1610.2 ± 70.9 (1530.4–1665.8) requests/s, 4.72/5.43/5.49/12.51 ms, p95 range 5.18–9.57 ms.
  - PHP-8 at 8 averaged 2909.7 ± 401.2 (2661.1–3372.5) requests/s, 0.82/5.01/40.24/40.71 ms, p95 range 4.60–11.14 ms.
  - PHP-8F at 8 averaged 1315.4 ± 289.4 (1012.6–1589.2) requests/s, 0.74/11.49/70.17/96.48 ms, p95 range 11.45–14.24 ms.

#### Time under the write lock

Three more rounds alternated two disposable BHB-DP release builds, 4c851dc and 714e144, with the same probes in BHB and its pinned bsqlite. They used the fresh seeds, verification, lists and write sequence above. The rates above used no probes. Each count below covers 336 requests of one kind at one load. A request that slept took at least one bsqlite backoff sleep. An update that read through the writer first counts once. BHB also retried one busy open during inserts at eight clients in the old build and none in the new build.

Lock time sums the intervals from acquiring the WAL transaction write lock through releasing it, including a second acquisition for a successful insert id reset, divided by 112 writes per round. Times are means ± sample standard deviations (minimum–maximum) across the three round averages. The first figure in each pair is for the old build.

Across 2,688 writes per build, full checks under the lock fell from 1,876 to zero. The new build made 41 full checks outside the lock during timed writes, 39 on inserts at eight clients and two at four. Verification had already opened a writer in each round. At one client neither build needed a check under the lock or slept, and every reset succeeded. Updates never ran the reset.

- Insert
  - At 1, lock time was 0.477 ± 0.005 (0.472–0.481) and 0.475 ± 0.004 (0.471–0.480) ms per write.
  - At 2, the old writers made 291 full checks under the lock and the new writers made 78 light checks. 287 and 78 requests slept. Three resets failed in the old build and none in the new. Lock time was 3.408 ± 0.158 (3.267–3.580) and 0.578 ± 0.011 (0.568–0.590) ms per write.
  - At 4, there were 316 full and 62 light checks under the lock. 315 and 61 requests slept. Two resets failed in each build. Lock time was 3.546 ± 0.078 (3.458–3.606) and 0.347 ± 0.044 (0.318–0.398) ms per write.
  - At 8, there were 321 full and 182 light checks under the lock. 319 and 177 requests slept. Failed resets rose from 3 to 18. Lock time was 3.636 ± 0.029 (3.610–3.668) and 0.489 ± 0.006 (0.482–0.495) ms per write.

- Update
  - At 1, lock time was 0.432 ± 0.007 (0.424–0.438) and 0.445 ± 0.016 (0.434–0.464) ms per write.
  - At 2, there were 309 full and 104 light checks under the lock. 306 and 103 requests slept. Lock time was 3.510 ± 0.012 (3.498–3.523) and 0.416 ± 0.008 (0.408–0.424) ms per write.
  - At 4, there were 318 full and 46 light checks under the lock. 317 and 44 requests slept. Lock time was 3.630 ± 0.047 (3.576–3.658) and 0.295 ± 0.017 (0.282–0.314) ms per write.
  - At 8, there were 321 full and 215 light checks under the lock. 320 and 213 requests slept. Lock time was 3.687 ± 0.105 (3.565–3.754) and 0.539 ± 0.047 (0.490–0.583) ms per write.

At eight clients every recorded backoff sleep was for the WAL write lock. In the new build, the 177 inserts that waited slept 343 times and the 213 updates slept 413 times. Averaged over all requests, actual time asleep fell from 25.482 ± 0.256 (25.204–25.707) to 2.094 ± 0.180 (1.887–2.216) ms per insert and from 25.734 ± 1.014 (24.810–26.818) to 2.451 ± 0.073 (2.385–2.530) ms per update. A writer can still sleep through several turns. In the new build the longest cumulative sleep on one request was 87.1 ms for an insert and 75.9 ms for an update.

The immediate reset got cheaper at low load only. Timing the successful reset calls, excluding close and reopen, gave the following means in microseconds.

- At 1, 16.5 ± 0.2 (16.3–16.7) and 13.9 ± 0.4 (13.5–14.2).
- At 2, 27.5 ± 1.6 (26.4–29.3) and 17.0 ± 0.2 (16.8–17.2).
- At 4, 29.1 ± 0.3 (28.7–29.4) and 30.3 ± 6.4 (26.5–37.6).
- At 8, 33.1 ± 1.7 (32.0–35.0) and 39.0 ± 1.1 (37.9–40.1).

At eight clients the new build closed 18 writers in 336 inserts after failed resets. The old build closed only three in this run but 33 in 672 inserts in the earlier experiment. The failure count varies with timing. Clearing the id still protects lastInsertId when a deleted id is reused.

### Linux with database processes

The release build at 484b26e, where plain bhb serve keeps database processes, ran on the Linux machine with Blood 0.0.26 and PHP 8.5.4 on 2026-12-31. uv run bench/crud.py ran twice: once with TMPDIR on the ext4 data SSD and once in /tmp, which is a RAM disk (tmpfs) on this machine. A temporary driver then used the same serve, trial and integrity helpers to run 112 inserts and 112 updates at 1, 2, 4 and 8 clients for BHB, PHP-1 and PHP-8, three rotating rounds each, on both storages. Each default run took about 61 seconds. Every body, redirect and write check passed, as did every integrity, foreign key and count check. There were no request errors.

The earlier Linux run above kept its databases on the RAM disk, because the benchmark creates them under TMPDIR and only the caches had been moved. A flush costs nothing there, so those write figures leave the disk out entirely. Its read figures do not depend on it.

Reads on the SSD, in requests per second for BHB, PHP-1 and PHP-8, with the old server's BHB figure in brackets:

- List at 1: 359 (219), 911 and 830. At 8: 800 (465), 971 and 2,085.
- Search at 1: 81 (84), 142 and 135. At 8: 163 (159), 145 and 244.
- Detail at 1: 417 (392), 1,729 and 1,563. At 8: 965 (945), 1,919 and 3,872.
- Form at 1: 481 (561), 4,000 and 3,126. At 8: 1,136 (1,367), 4,753 and 7,644.
- JSON list at 1: 370 (221), 983 and 933. At 8: 856 (477), 1,042 and 2,236.
- Static CSS at 1: 6,199, 7,464 and 6,723. At 8: 11,450, 13,367 and 11,667.

On the RAM disk, BHB's dynamic pages stayed within 3% of these. Peak sampled memory was 41 to 122 MiB for BHB, 28 MiB for PHP-1 and 131 to 148 MiB for PHP-8.

Writes in requests per second at 1, 2, 4 and 8 clients, from the driver:

- SSD
  - BHB inserts 238, 340, 314 and 256. Updates 236, 359, 371 and 372.
  - PHP-1 inserts 244, 248, 257 and 240. Updates 234, 245, 233 and 232.
  - PHP-8 inserts 238, 398, 418 and 356. Updates 243, 400, 391 and 401.
  - At 8, the median p95 was 87 ms for BHB inserts and 82 ms for updates, against 107 and 106 ms for PHP-8.
- RAM disk
  - BHB inserts 393, 514, 506 and 382. Updates 394, 497, 444 and 670.
  - PHP-1 inserts 1,844, 1,995, 2,113 and 2,016. Updates 1,766, 1,877, 2,008 and 1,898.
  - PHP-8 inserts 1,544, 2,187, 2,786 and 3,325. Updates 1,538, 1,995, 2,825 and 3,388.
  - At 8, the median p95 was 53 ms for BHB inserts and 18 ms for updates, against 5.1 and 5.2 ms for PHP-8. BHB inserts at 8 ranged from 304 to 445 per round.
  - The old server, measured alone on the same RAM disk, gave 70, 121, 87 and 85 inserts per second.

What this shows:

- Keeping connections raised the list and the JSON list by 64 to 79%. Detail and search barely changed. The form, which runs no query, got 14 to 17% slower, more than on the Mac. That is not explained.
- Concurrent writes no longer collapse. On the RAM disk BHB writes 4 to 6 times as fast as the old server, and updates keep rising to 670 per second at eight clients. Inserts still fall by about a quarter from two or four clients to eight, with p95 at 53 ms. The cause is not measured. Candidates are four cores shared by eight clients, the request processes and the database processes, and the bsqlite writer backoff described under Writer admission.
- On the SSD every commit waits for the disk, and that wait dominates. One at a time, BHB and PHP both write about 240 times a second. With more clients BHB beats PHP-1, which handles one request at a time, and PHP-8 leads BHB by 1.1 to 1.4 times at eight clients.
- Without disk flushes, PHP writes 4 to 5 times as fast as BHB one at a time, against 16 times with the old server. At eight clients PHP-8 leads by 9 times on inserts and 5 times on updates.
- PHP-8 still serves lists, details and JSON 2.6 to 4 times as fast as BHB at eight clients, the form 6.7 times and the search 1.5 times.

## 4. Behind Apache

uv run bench/apache.py runs Bloodbook and a one-line page behind the Apache 2.4.67 that ships with macOS, as bhb cgi, php-cgi and php-fpm with a static pool of eight workers. PHP 8.6.1, OPcache on for php-fpm, JIT off, 10,000 contacts, a new connection per request. These figures are from --scale 0.3, which is 64 to 96 requests per round for pages, over three rounds with no errors. Only measured on the Mac.

Means in requests per second for bhb cgi, php-cgi and php-fpm at concurrency 8, where the pause described below matters least:

- One line of text: 1,473, 105 and 16,459
- List: 751, 109 and 6,351
- Search: 456, 95 and 1,344
- Detail: 814, 109 and 7,723
- Form: 1,003, 106 and 13,755
- JSON list: 784, 106 and 6,185
- Insert: 157, 107 and 1,910
- Update: 170, 100 and 2,242

Median time per request in milliseconds, one at a time, in the same order:

- One line of text: 2.2, 92.3 and 0.2
- List: 3.7, 94.0 and 0.7
- Search: 7.9, 97.0 and 3.7
- Detail: 3.4, 93.8 and 0.5
- Form: 2.7, 93.2 and 0.2
- JSON list: 3.8, 93.8 and 0.6
- Insert: 19.9, 94.0 and 0.7
- Update: 20.2, 94.0 and 0.7

About 47 ms of every php-cgi figure is Apache and not PHP. A single php-cgi list page arrived in 45 ms, and the benchmark then waited for the connection to close. The likely cause is the fixed pause Apache's library makes when a CGI process has sent its output but has not finished exiting. BHB usually exits in time, but it hits the same pause on some requests, which is why its 95th percentile is about 52 ms on most pages while its median is under 4.

Memory of the PHP or BHB processes, without Apache's own:

- Idle: none for bhb cgi and php-cgi, 24.8 MiB for php-fpm with an ondemand pool, 102.1 MiB for the static pool
- Peak seen under load: 51 MiB for bhb cgi, 174 MiB for php-cgi, 106 MiB for php-fpm

First list page after five quiet seconds: 5.2 ms for bhb cgi, 45.4 for php-cgi, 1.5 for the static pool and 2.5 for the ondemand pool.

php-fpm wins every page. BHB's strengths against it are memory while idle and a new process for every request.

### php-cgi without a web server

Taken on the Mac. 50 runs each for php-cgi, three rounds of 300 requests for BHB, using the Bloodbook demo with 150 contacts.

- One line of text: php-cgi 41.2 ms ± 1.6, BHB 1.4 ms ± 0.1 (as bhb run)
- Bloodbook list page: php-cgi 43.0 ms ± 1.4, BHB 2.5 to 2.6 ms

The list figures are not measured the same way. BHB's includes the whole HTTP request through its own server. php-cgi's is the process alone, with no web server in front, so the comparison favours php-cgi.

On Linux, php-cgi -q took 21.0 ms for one line of text, against 0.9 ms for bhb run (see Cold start).

Both start a new process for every request, which is the strongest isolation either offers. PHP avoids that cost by keeping processes alive, with php-fpm or php-cgi in FastCGI mode. Against those, expect results closer to php -S, where PHP wins.

## 5. bsqlite without BHB

uv run bench/sqlite/run.py measures Blood's SQLite in small standalone programs, against the standard SQLite 3.55.0 through Python. Apple M4, 10,000 contacts, Blood v0.0.26 and v0.0.28, two runs with 150 inserts per process.

Queries, 100 warm runs each, in milliseconds for SQLite, v0.0.26 and v0.0.28:

- Bloodbook search: 1.43, 2.06 and 2.08
- Count of matches: 1.42, 1.93 and 1.87
- Sum over the whole table: 0.21, 0.40 and 0.39

SQLite reads the search and the count from an index. bsqlite reports a table scan for both. Forced to scan the table, SQLite takes 1.68 and 1.63 ms. The Bloodbook search page runs both, so the engine explains about 1.1 ms of the 3.6 ms by which PHP-1 is faster there.

bsqlite does not walk the index in order when the filter cannot use it. That is a known open issue, confirmed on v0.0.28 in [a comment on issue 6598](https://github.com/anomalyco/blood/issues/6598#issuecomment-8237592749).

The sum is slow because of DEFAULT 0 on revision. In a table of six columns, a DEFAULT on an integer column makes sum, max and filters on it about 7 times slower in bsqlite v0.0.28 ([issue 13279](https://github.com/anomalyco/blood/issues/13279)). On a copy of contacts without the DEFAULT, sum(revision) takes about 0.04 ms in bsqlite and 0.17 ms in SQLite. Bloodbook keeps the DEFAULT, since both apps rely on it to insert contacts, and no page reads revision across the table.

Inserts per second with 1, 2, 4 and 8 processes, opening and closing the database for each insert as BHB does. Means of the two runs:

- SQLite: 78, 233, 598 and 411
- v0.0.26: 53, 217, 205 and 225
- v0.0.28: 54, 243, 218 and 230

With one connection kept open per process:

- SQLite: 7,045, 5,313, 5,978 and 876
- v0.0.26: 1,567, 1,140, 2,200 and 3,582
- v0.0.28: 1,539, 1,248, 1,451 and 3,665

What this shows:

- The two versions perform alike. Their lock, wait and checkpoint code did not change between them.
- bsqlite does not gain from more than two processes when each insert reopens the database. At eight processes an insert waits 24 to 28 ms for its turn to begin and spends less than 1 ms writing.
- Opening for writing takes 3 to 5 ms in bsqlite and 0.2 to 1.2 ms in SQLite. Most of it is writer admission, measured below.
- The two runs differ a lot with several processes, more than three times for SQLite at four, so only large differences mean anything.
- The kept connections do not compare like for like on macOS. With fullfsync off, bsqlite flushes with F_BARRIERFSYNC and SQLite with a plain fsync, which on macOS orders nothing.

### Linux

The same program on the Linux machine, against SQLite 3.46.1 from Ubuntu's Python, two runs on 2026-12-30. Inserts per second with 1, 2, 4 and 8 processes, reopening for each insert:

- SQLite: 190 to 196, 264 to 275, 310 to 323 and 328 to 369
- v0.0.26: 61 to 63, 80 to 83, 76 to 79 and 76 to 79
- v0.0.28: 64 to 65, 84 to 91, 82 to 83 and 80 to 81
- v0.0.28 with open_rw_trusted, one run: 104, 247, 323 and 377, against 200, 228, 294 and 352 for SQLite in the same run

With one connection kept open per process, v0.0.28 gives 460 to 560 and SQLite 470 to 740.

With one process and v0.0.28, an insert spends 8.9 ms opening against 0.7 ms in SQLite, 3.2 ms committing in both, and 3.2 ms closing against 1.1 ms. One process keeps about 64% of a core busy, so the opening is computation.

### Writer admission

open_rw walks every B-tree page and the free list before the first statement, and open_rw_trusted skips that walk. A standalone program built a WAL database of contacts with two indexes, then 50 times opened it, inserted one row in BEGIN IMMEDIATE and closed it. Mean milliseconds to open, Linux and then Mac, at 208,896, 1,585,152 and 15,634,432 bytes:

- open_rw: 0.9 to 1.6 and 1.3, 3.4 to 5.8 and 3.4 to 4.5, 33 and 11
- open_rw_trusted: 0.5 and 0.8, 0.6 and 0.8, 0.5 and 0.6
- SQLite, through Python: 0.9 and 0.9, 0.5 and 0.9, 0.4 and 0.8

The walk costs about 2 ms per MB on Linux and 1.6 ms per MB on the Mac, consistent with 0.82 ms for 516 KB in Milestone 4. Insert and close cost the same with either constructor. On both machines, a writer that kept its connection waited at most 74 µs to begin while another process looped on open_rw against the largest file, so the walk does not hold the write lock. Why concurrent open_rw writers queue is not known.

With open_rw_trusted, one Linux writer opens in 1.0 ms against 0.7, commits in 4.1 ms against 3.1 and closes in 4.3 ms against 1.1. strace counts 4.9 ms of disk flushes per insert against 3.3 ms in SQLite: bsqlite calls fsync four times and fdatasync once where SQLite calls fdatasync five times, and it also syncs the folder after removing the log, which SQLite does not.

Read in the source, not measured: a waiting writer sleeps for 0.5 ms, then twice as long each time up to 10 ms, and is not woken when the lock is released. The trusted results above leave nothing for this to explain.

## 6. Command-line scripts

Taken on the Mac, with Python 3.15.3. Means of 40 runs for the start and 20 for the loops.

- Printing one line: BHB 1.4 ms, sh 1.8, Perl 2.1, Bun 6.9, Python 10.9, PHP 38.1, Node 38.3, Ruby 38.8
- Arithmetic loop, 100,000 rounds: BHB 8.5 ms, PHP 38.6
- Arithmetic loop, 1,000,000 rounds: BHB 72.4 ms, PHP 42.2
- Counting words in an array, 100,000 rounds: BHB 20.0 ms, PHP 43.2
- Counting words in an array, 1,000,000 rounds: BHB stopped at its step limit

Once running, PHP is about 4 times as fast on the word count and about 17 times on the arithmetic. From these figures the two should meet at roughly 250,000 to 550,000 rounds. On the Linux machine PHP starts in 19 ms rather than 38, so they probably meet at about half those figures there. The loops have not been run on Linux.
