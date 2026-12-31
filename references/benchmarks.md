# Measuring BHB

What does it cost to run a small rule once, and what can a host save by reusing the prepared program? The only speed goal in the [specification](specifications.md#purpose) is to start a small script faster than PHP. For repeated calls, compare BHB with its previous build on the same machine.

## Invocation checks

After a release build, run the following command from the project root. It needs Python, uv and PHP CLI. Peak memory uses /usr/bin/time on macOS or GNU time on Linux when available.

~~~sh
uv run bench/invocation.py
~~~

The [driver](../bench/invocation.py) checks the hello and timeline results against fixed expectations and the escaped table against its PHP equivalent before timing.

- **Cold start.** Each [hello](../bench/hello.bhb) run starts a process, reads and prepares the file, prints to the null device and exits. Python measures elapsed time including process launch. Discard five warmups and measure 50 runs per executable. Compare with PHP using the same driver. Older hyperfine numbers used a different launcher.
- **Warm calls.** The [timeline rule](../bench/periods.bhb) computes two ranges and encodes JSON. The [table](../bench/table.bhb) builds 1,000 rows and renders escaped HTML. For each of five rounds, bhb bench prepares the file once, runs one untimed call, then times fresh evaluations with private output buffers. It reports the warmup output size and mean time per call rounded to 0.0001 ms. The timer excludes process startup, preparation and writing the result to stdout.
- **Memory.** Record the release executable size and compare peak resident memory for separate short and long runs of each prepared program. A rising peak warrants investigation. A flat peak alone cannot establish that all allocations were released.

On a Blood upgrade, use the same fixtures, driver, PHP configuration and idle machine for both builds. Record versions, sample counts, mean, standard deviation, range and memory. Repeat suspicious changes before attributing them to Blood. Investigate a lost cold-start advantage, sustained memory growth or a reproducible regression that matters to a real workload.

### First run after retiring CGI

Apple M4, macOS 27.3.1 arm64, Blood 0.0.26 release build, PHP CLI 8.6.1. The BHB executable was 5,753,056 bytes.

- Cold start averaged 2.3207 ms for BHB (SD 0.2736, range 1.9679–3.1901) and 42.0687 ms for PHP (SD 1.9171, range 38.9180–51.0781).
- The timeline rule took approximately 0.0005 ms per call. All five rounds of 100,000 calls rounded to that value. Peak RSS was 2.86 MiB at both 100,000 and 1,000,000 calls.
- The table averaged 0.4144 ms per call over five rounds of 300 (SD 0.0034, range 0.4127–0.4204). Peak RSS was 4.28 MiB at both 300 and 3,000 calls.

These figures cover the interpreter in its CLI executable. A future host will also pay for initialization, input and result conversion, service calls and reloads. The [exploration plan](plans/exploration.md#measure-the-cost-of-embedding) describes how to measure those costs separately.

## Bloodbook and SQLite

Use the [Bloodbook driver](../bench/crud.py) to check that the BHB and PHP contact directories agree on responses, validation, writes, failures and database integrity. It uses separate temporary databases with 10,000 contacts each, PHP CLI with PDO SQLite, and the local BHB executable. The default is verification only.

~~~sh
uv run bench/crud.py --verify
~~~

For a specific server regression, add --measure in place of --verify. This stops PHP after verification and uses ApacheBench and ps to measure BHB alone. Compare with a previous BHB build using --bhb PATH under the same conditions. Record the workload, client count, storage and durability settings. Confirm results and committed writes before drawing conclusions.

For a suspected bsqlite issue, isolate the query or transaction from the server. Check which Blood version the [standalone driver](../bench/sqlite/run.py) uses before comparing results. See the [upstream issue workflow](implementations.md#reporting-issues-upstream).

## Historical measurements

The [archive](benchmark-history.md) preserves the measurements, methods and earlier goals. The [Bloodbook runs](benchmark-history.md#3-bloodbook-over-http) explain why the server keeps database connections while isolating requests. The [Apache comparison](benchmark-history.md#4-behind-apache) tested a deployment path we retired. The [standalone database results](benchmark-history.md#5-bsqlite-without-bhb) distinguish engine costs from interpreter costs.
