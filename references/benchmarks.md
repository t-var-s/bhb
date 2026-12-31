# BHB benchmarks

Every performance measurement of BHB against PHP and other languages, with the conditions under which it was taken. The specification sets one speed goal: staying faster than PHP at cold start. The other benchmarks show where BHB stands and catch slowdowns. The programs live in bench/. Plans for further measurements are in plans/exploration.md.

## Main findings

With Blood 0.0.26:

- Cold start: BHB starts in about 1 ms, PHP in about 40 ms on the Mac and 19 ms on the Linux machine. BHB is 20 to 30 times as fast to start, in the same range as sh and Perl.
- Escaped template rendering: on the Mac, BHB renders the 1,000-row table in about 0.45 ms, 8 to 15% ahead of PHP with OPcache, with or without the JIT. On Linux it is level with PHP without the JIT and about 7% behind the tracing JIT.
- Bloodbook against php -S: PHP is faster on every dynamic page on both machines. One request at a time it is about 5 times as fast on most pages, twice as fast on search and up to 14 times on the form. With eight workers at concurrency 8 it is 3 to 6 times as fast, and 1.5 times on search. BHB starts a fresh process for every request, which PHP does not. BHB uses less memory than PHP with eight workers.
- Writes: BHB is much slower than PHP. On macOS much of the gap comes from flush settings. On Linux PHP still writes about 16 times as fast, and BHB's concurrent writes get slower beyond two at a time. Both come mostly from bsqlite's writer admission, which checks the whole file at every open (see bsqlite without BHB).
- Behind Apache: php-fpm answers Bloodbook pages far faster than bhb cgi, about 8 to 14 times at concurrency 8 and 3 times on search. bhb cgi is 5 to 14 times as fast as php-cgi on the pages that only read, partly because of a pause in Apache. BHB holds no memory between requests, against 102 MiB for a static php-fpm pool of eight.
- bsqlite alone takes about 1.4 times as long as SQLite on the Bloodbook search, in v0.0.26 and v0.0.28 alike. A full scan over contacts takes twice as long only because revision has DEFAULT 0, which sends bsqlite down a slow path ([issue 13279](https://github.com/anomalyco/blood/issues/13279)). Without the DEFAULT, bsqlite scans faster than SQLite.
- Command-line scripts: BHB wins while a script is short. Once running, PHP is 4 to 17 times as fast on the loops measured.

## Machines

- Mac: Apple M4 with macOS 27.3.1 and PHP 8.6.1 from Homebrew. Every result below is from this machine unless it says otherwise.
- Linux: a fanless four-core x86-64 machine with Ubuntu 26.04 and PHP 8.5.4, reached over SSH and used only for disposable runs. It is slower than the Mac, so compare servers on the same machine, not machines with each other.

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

The benchmark needs uv, ApacheBench (ab), ps and PHP with PDO SQLite, OPcache and CLI server worker support. Build BHB in release mode first. The default run takes about a minute. It uses separate temporary databases and never touches the demo database.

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

The same default run on a fanless four-core x86-64 machine with Ubuntu 26.04, Blood 0.0.26 and PHP 8.5.4. It took 60 seconds. Every body, redirect and write check passed, and so did every integrity check. The machine is slower than the M4 and has half the cores, so the comparison that matters is between servers, not between machines. PHP-8F is identical to PHP-8 here, because SQLite's full flush setting only changes anything on Apple systems. Means in requests per second for BHB, PHP-1 and PHP-8:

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
