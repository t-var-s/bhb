# Measuring BHB

What does it cost to run a small rule once, and what can a host save by reusing the prepared program? Measure the [cost to the caller](specifications.md#performance) by comparing BHB builds on the same machine. PHP timings give context for the CLI workload.

## Invocation checks

After a release build, run the following command from the project root. It needs Python, uv and PHP CLI. Peak memory uses /usr/bin/time on macOS or GNU time on Linux when available.

~~~sh
uv run bench/invocation.py
~~~

The [driver](../bench/invocation.py) checks the hello and timeline results against fixed expectations and the escaped table against its PHP equivalent before timing.

- **Cold start.** Each [hello](../bench/hello.bhb) run starts a process, reads and prepares the file, prints to the null device and exits. Python measures elapsed time including process launch. Discard five warmups and measure 50 runs per executable. Compare with PHP using the same driver. Older hyperfine numbers used a different launcher.
- **Warm calls.** The [timeline rule](../bench/periods.bhb) computes two ranges and encodes JSON. The [table](../bench/table.bhb) builds 1,000 rows and renders escaped HTML. For each of five rounds, bhb bench prepares the file once, runs one untimed call, then times fresh evaluations with private output buffers. It reports the warmup output size and mean time per call rounded to 0.0001 ms. The timer excludes process startup, preparation and writing the result to stdout.
- **Memory.** Record the release executable size and compare peak resident memory for separate short and long runs of each prepared program. A rising peak warrants investigation. A flat peak alone cannot establish that all allocations were released.

On a Blood upgrade, use the same fixtures, driver, PHP configuration and idle machine for both builds. Record versions, sample counts, mean, standard deviation, range and memory. Repeat suspicious changes before attributing them to Blood. Investigate sustained memory growth or a reproducible regression that matters to a real workload.

### Blood upgrade on 2027-01-01

Apple M4, macOS 27.3.1 arm64, PHP CLI 8.6.1. The release executable shrank from 5,753,056 bytes with Blood 0.0.26 to 5,237,136 with 0.0.30. Each pair below gives the old build first.

- Cold start over 50 runs averaged 1.9989 ms (SD 0.0786, range 1.7789–2.1359) and 2.0729 ms (SD 0.1186, range 1.9147–2.4790). PHP also varied from 38.2061 ms (SD 0.4368, range 37.2433–39.2151) to 40.8422 ms (SD 0.5203, range 40.0781–42.7635).
- Five rounds of 100,000 timeline calls averaged 0.0005 ms in both builds (SD below 0.0001, ranges 0.0005–0.0006 and 0.0005–0.0005). Peak RSS was 2.77 and 2.50 MiB respectively at both 100,000 and 1,000,000 calls.
- Five rounds of 300 table renders averaged 0.4843 ms (SD 0.0480, range 0.3988–0.5122) and 0.4169 ms (SD 0.0165, range 0.3993–0.4387). Peak RSS at 300 and 3,000 calls was 4.25 and 4.23 MiB before the upgrade, 3.94 and 3.92 MiB after. An earlier increase in peak RSS during a concurrent build did not recur in two separate runs.

### First run after retiring CGI

Apple M4, macOS 27.3.1 arm64, Blood 0.0.26 release build, PHP CLI 8.6.1. The BHB executable was 5,753,056 bytes.

- Cold start averaged 2.3207 ms for BHB (SD 0.2736, range 1.9679–3.1901) and 42.0687 ms for PHP (SD 1.9171, range 38.9180–51.0781).
- The timeline rule took approximately 0.0005 ms per call. All five rounds of 100,000 calls rounded to that value. Peak RSS was 2.86 MiB at both 100,000 and 1,000,000 calls.
- The table averaged 0.4144 ms per call over five rounds of 300 (SD 0.0034, range 0.4127–0.4204). Peak RSS was 4.28 MiB at both 300 and 3,000 calls.

These figures cover the CLI executable. The [embedding measurements](#embedding) separate preparation, calls, value conversion and reloads.

## Embedding

What does it cost to call a BHB function from Blood? Two minimal programs compute the same timeline ranges. [embed_plain](../bench/embed/plain/src/main.blood) computes them in Blood. [embed_hosted](../bench/embed/hosted/src/main.blood) loads [timeline.bhb](../bench/embed/timeline.bhb) through the [embedding interface](implementations.md#embedding) and calls it. Both print identical JSON.

~~~sh
bin/blood build --release embed_plain.main -o build/embed-plain
bin/blood build --release embed_hosted.main -o build/embed-hosted
hyperfine -N --warmup 20 --runs 300 build/embed-plain build/embed-hosted
build/embed-plain 10000000
build/embed-hosted bench/embed/timeline.bhb timeline 200000
build/embed-hosted bench/embed/timeline.bhb page 20000
build/embed-hosted bench/embed/timeline.bhb report 100
~~~

[longrun.py](../bench/embed/longrun.py) drives build/bhb-host lines with one loaded script. It alternates successful calls with uncaught exceptions, samples resident memory ten times, checks that replaying the first input gives the first result, then edits the script 50 times and times the first call after each edit.

~~~sh
uv run bench/embed/longrun.py 200000
~~~

With a mode and an iteration count, embed_hosted times loading, the first call, later calls and JSON encoding of the first result separately. page passes 50 contacts with five text fields to a function that returns them, and report passes 10,000. invoke borrows its arguments, so the loop reuses them without copying.

### First measurements

Apple M4, macOS 27.3.1 arm64, Blood 0.0.26 release builds, three runs each with consistent results.

- **Size.** embed_plain is 219,432 bytes and embed_hosted 799,257 bytes. A version of the host that linked SQLite for the since removed invoke_with_database was 5,121,209 bytes. Without it the example host is 832,421 bytes. The CLI is 5,753,056 bytes.
- **Startup.** hyperfine measured 1.1 ms and 1.5 MiB peak memory for embed_plain, and 1.2 ms and 2.1 MiB for embed_hosted including loading, preparing and calling the rule. The version with SQLite linked took 1.3 ms and 2.6 MiB.
- **Calls.** Loading and preparing timeline.bhb took about 0.07 ms and the first call about 0.008 ms. Later calls took 0.00054 ms each against about 0.000001 ms for the native function. Encoding the 78-byte result as JSON took 0.00014 ms.
- **Values.** A page of 50 contacts took 0.040 ms per call and encoding the 5,512-byte result 0.0076 ms. The 10,000-contact report took 9.5 ms per call and its 1,165,636-byte JSON 1.5 ms.

- **Long runs.** 200,000 alternating calls took 13.8 µs per round trip including JSON over pipes. Resident memory stayed at 2,656 KiB at every sample, and the replay matched the first call, output included. The first call after an edit took a median of 0.22 ms and at most 0.29 ms, against 0.039 ms without an edit. An invalid edit answered syntax-error and the next valid edit loaded.

- **Bloodbook host.** These figures describe the original search-only host, before the edit flow was added. With 10,000 contacts, it answered /api/?q=Ana in a median of 4.4 ms and /api/ in 0.53 ms over 200 sequential requests, against 5.9 and 2.1 ms for bhb serve with Bloodbook on the same data. The development server starts a process per request. The host held 7.2 MiB resident and its executable was 5,303,645 bytes, mostly bsqlite and http. The first request after an edit to the rule took about 16 ms including the search.

Conversion dominates larger exchanges at roughly 1 µs per five-field row, counting both directions. Only maps of up to four keys use a linear scan, so each five-key row also builds a hashed index. Dropping the phone field cut the report from 9.5 to 4.2 ms per call. Keep aggregation in SQLite or pass only the fields a rule reads until a real workload justifies a faster conversion.

## Agent trials

The [Bloodbook trials](../bench/trials/README.md) recorded one fresh session per task. The three BHB changes passed the original held-out checks and left the host running with the rules still editable. The Blood comparison explicitly required removing the call to the existing search rule, rebuilding and restarting. The sample and different workloads cannot establish a general advantage in speed or token use. The company policy also exposed a missing repeated-edit check. Use the [host suite](../tests/bloodbook_host.py) for that regression.

## Bloodbook and SQLite

Use the [Bloodbook driver](../bench/crud.py) to check that the BHB and PHP contact directories agree on responses, validation, writes, failures and database integrity. It uses separate temporary databases with 10,000 contacts each, PHP CLI with PDO SQLite, and the local BHB executable. The default is verification only.

~~~sh
uv run bench/crud.py --verify
~~~

For a specific server regression, add --measure in place of --verify. This stops PHP after verification and uses ApacheBench and ps to measure BHB alone. Compare with a previous BHB build using --bhb PATH under the same conditions. Record the workload, client count, storage and durability settings. Confirm results and committed writes before drawing conclusions.

For a suspected bsqlite issue, isolate the query or transaction from the server. Check which Blood version the [standalone driver](../bench/sqlite/run.py) uses before comparing results. See the [upstream issue workflow](implementations.md#reporting-issues-upstream).

### Bloodbook concurrency on 2027-01-01

At eight clients the current build sustained 13% more inserts and 20% more updates than the pre-upgrade build. Both builds on Blood 0.0.30 beat the old build in every longer write round. The upgrade alone accounted for most of the gain. Read throughput changed less and varied between runs.

The [full results](bloodbook-2027-01-01.csv) compare release builds of 2e67d43 (Blood 0.0.26), 36024e3 (upgrade to 0.0.30) and 29b5eff (subsequent BHB fixes) on an Apple M4 running macOS 27.3.1. All used the internal APFS SSD, WAL and per-commit flushes, now explicit with synchronous=FULL. Each server started with 10,000 contacts and 20,000 notes. PHP 8.6.1 provided the expected responses and stopped before timing. ApacheBench opened a new loopback connection per request. Updates targeted contact 42. Writes required a 303 without following it.

- Full ran uv run bench/crud.py --measure for each build in order. Each workload ran three times at one and eight clients, with 80 searches, 112 writes or 320 other requests per round. At eight clients updates rose from 1,070 to 1,353 per second. Inserts varied widely, from 850 to 1,099 on the old build and 864 to 1,154 on the current one.
- Trials repeated the [December 31 write comparison](benchmark-history.md#with-lightly-checked-writers-in-database-processes) using the driver's helpers. Three rounds started fresh servers and rotated the first build. Each ran lists, inserts and updates at one and eight clients, then inserts and updates at two and four. At eight clients the archived BHB-DP build averaged 1,074 inserts and 964 updates per second, the rebuilt pre-upgrade version 1,027 and 967, and the current build 1,247 and 1,379.
- Sustained used six fresh rotating rounds of 1,120 inserts then 1,120 updates at eight clients. Inserts averaged 1,099, 1,256 and 1,241 per second in build order, with p95 of 22.0, 13.5 and 14.6 ms. Updates averaged 1,206, 1,433 and 1,444 per second with p95 of 13.7, 9.0 and 9.5 ms.

All 82,656 timed requests passed, including 52,416 writes. Integrity, foreign keys, contact counts and revisions matched throughout. The CSV gives mean rates, sample standard deviations, ranges, medians of round percentiles and peak sampled process-tree RSS. Only the rotating runs recorded p99 and maximum latency.

## Historical measurements

The [archive](benchmark-history.md) preserves the measurements, methods and earlier goals. The [Bloodbook runs](benchmark-history.md#3-bloodbook-over-http) explain why the server keeps database connections while isolating requests. The [Apache comparison](benchmark-history.md#4-behind-apache) tested a deployment path we retired. The [standalone database results](benchmark-history.md#5-bsqlite-without-bhb) distinguish engine costs from interpreter costs.
