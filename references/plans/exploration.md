# Choosing what to keep in BHB

Can a person or a coding agent give a running Blood application new behavior by editing a file? Can the application keep control of its data and services, and keep running the feature after the agent leaves?

We are [exploring before we freeze the scope](../specifications.md#exploration-and-scope). Prototype the smallest change that answers the next question. Keep the current CLI and local server available for comparison. An experimental interface can change or disappear. The owner decides what becomes supported.

Start with the service inventory below. Each experiment should leave a reproducible example, an expected result and a short account of what we learned. After each one, ask whether the next result could change [what we keep](#when-to-stop). The [writing skill trials](#can-an-agent-write-correct-bhb-today) can start independently.

## 1. Identify what a script needs

Trace the [timeline rule](../../bench/periods.bhb) from [preparation](../../src/host.blood) through [evaluation](../../src/evaluator.blood). The evaluator declares a clock, Libc and a database service even for a rule that just calculates two ranges. Separate what the interpreter needs to run from what the script can ask for.

- Start with the existing rule and the [Bloodbook contact list](../../bench/crud/bhb/parts/list.bhb). Add a small invoice template with a literal include and supplied line items, and a report that reads a fixed JSON file. Save the inputs and expected results with the examples.
- For each example record which operations prepare the program, which the script could request, which it actually uses for the sample input and which the host grants today. Include one conditional operation that the sample skips.
- Use the inventory to choose the smallest host experiment. The timeline rule should need only its arguments. The invoice should need its template and includes prepared in advance. The report and contact list show where external access enters the picture.

**Result.** Preparation reads the entry file and its literal includes, seeds the hash keys and walks directories with a handle, so it needs files, randomness and Libc. A script can request files, SQLite, the clock and the HTTP request, through the built-ins listed in [the effect inventory](../implementations.md#effect-inventory). The evaluator still declares a clock, Libc and a database service for every program. An embedding host now satisfies the database service with a layer that refuses every operation unless it grants the database, and checks the clock, files and request at each operation. The timeline rule, the invoice and the extracted Bloodbook rule run with no grants. The report needs only read access to the data folder. The contact list as written needs the request and the database. The embed cases in [tests.yaml](../tests.yaml) save the inputs and expected results, including a date call that reads the clock only when its timestamp is null. We record which operations a script could reach and refuse the rest, but not yet which ones a sample input actually exercised. A recording host would answer that.

## 2. Call a BHB function from Blood

Build a small experimental Blood caller. Use a copy of the timeline rule containing only the periods function. Leave the echo line in the CLI example. Check that inputs 14 and 21 give the host an array containing [14, 21] and [7, 14] without HTTP or a JSON round trip. Keep the calling convention experimental until we know what the host needs.

Next, let the user compare activity in the visible time range with the preceding period. The script decides which two periods to compare and how much detail to request. It can do this without seeing a single event.

~~~php
<?php
function timeline($from, $to, $width) {
    $span = $to - $from;
    return [
        'metric' => 'event_count',
        'buckets' => min(800, $width),
        'current' => [$from, $to],
        'previous' => [$from - $span, $from],
    ];
}

echo json_encode(timeline(100, 120, 400));
~~~

For these inputs expect 400 buckets, a current range of [100, 120) and a previous range of [80, 100). Repeat with width 1200 and expect the same ranges with 800 buckets. The example assumes valid inputs. The two ranges include their start and exclude their end, so an event at 100 belongs only to the current period. The last line lets us observe the result today. BHB [rejects a return value outside a function](../../src/control.blood). Try calling an ordinary named function from the host before considering new syntax.

A pure handler should give the same result or application error for the same inputs and fixed program, without reading changing external state or making changes outside the call. Local assignments, loops and a private output buffer can fit that model. A read from a live database or the clock breaks it even if the script writes nothing. Supply a timestamp or a snapshot explicitly when it is needed.

- Compare a template whose output the host captures with a function that returns an array. Can the host use the array directly and serialize it only when a caller needs JSON? Decide how to handle a function that both prints and returns a value.
- The [evaluator test](../../src/evaluator_tests.blood) already runs different inputs, a failure and a replay against one prepared program. Extend this to host-supplied values, diagnostics and resource limits. Editing an included file should affect the next invocation without changing one already in progress.
- Keep the invoice as a small test of rendering with supplied data and includes. A template should be able to render it without opening files, consulting the clock or connecting to a database. Keep today's web and CLI behavior intact.

**Result.** The [embedding interface](../implementations.md#embedding) loads a file once and calls an ordinary named function with fresh state for each call. No new syntax was needed. The host runs the file's top level first, so includes and declarations behave as in a page, and an empty name runs only the top level. Inputs 14 and 21 give the host [14, 21] and [7, 14] as a list without JSON, and the timeline function gives 400 or 800 buckets as expected. The outcome keeps the return value and the collected output apart, so a template prints and returns null, a transformation returns an array and a rule returns a boolean. A function that both prints and returns gives the host both. The invoice renders from supplied line items with its include prepared at load.

[src/embed_tests.blood](../../src/embed_tests.blood) runs different inputs, a failure and a replay against one loaded script, also with collection at every loop. It covers diagnostics, a lower step limit, grants and an edit to an include that takes effect on the next call after refresh, while an invalid edit leaves the previous version callable. The [example host](../../examples/host/README.md) exposes the same calls on the command line and runs the 21 embed cases in tests.yaml. The CLI and server behave as before.

describe on Bloodbook's [edit page](../../bench/crud/bhb/edit/index.bhb), loaded with the application root, reports field_error as pure. Calling it still fails with permission-denied, because the page's top level reads $_GET and opens the database. A function called from a page must therefore live in a file without request handling, as the extracted search rule does.

Open choices for the owner: whether the top level should run before every call, which costs a full pass over includes and blocks pure functions in pages, whether exit inside a called function should end the call quietly as it does now, and whether embedded scripts should ever see a request.

### Measure the cost of embedding

The current [bench command](../../cli/command.blood) times repeated evaluations in the CLI. Use the [invocation checks](../benchmarks.md#invocation-checks) as a baseline. Once the experimental caller works, choose measurements that could affect the design.

- Build the same minimal Blood application with and without the interpreter. Record the change in binary size, startup time and idle resident memory. Separate interpreter initialization, parsing, preparation, first call and subsequent calls.
- Edit the entry file and then an include. Measure the delay until a new result is available. Verify the result and record what had to be prepared again. Test an invalid edit and recovery.
- Pass a scalar, a page of contacts and a large report across the boundary. Compare a native Blood function with BHB using the same inputs and result. Measure conversion time, bytes copied, allocations and peak memory in both directions. Time JSON encoding separately.
- Alternate successful calls and failures over a long run. Sample memory after warmup and at fixed intervals. Check for retained values, handles and permissions. Replay the first input after a failure and verify the result, empty initial output and restored budgets.
- Pair these measurements with the [agent trials](#6-let-an-agent-operate-the-application). Record first-attempt correctness, retries, tokens and requested and exercised permissions. A fast program that returns incorrect data or exceeds its authority fails the task.

**Result.** The [first measurements](../benchmarks.md#embedding) compare a minimal Blood program with and without the interpreter. Without SQLite the interpreter adds about 600 KB, 0.1 ms of startup including loading the rule and 0.6 MiB of peak memory. SQLite adds about 4.3 MB, so the interface keeps it behind invoke_with_database and a host that never calls it does not link it. A prepared timeline call takes 0.54 µs. Value conversion dominates larger exchanges: 50 contacts cost 40 µs per round trip and 10,000 cost 9.5 ms, more than half of it building hashed indexes for rows with more than four keys. Over 200,000 calls alternating successes and uncaught exceptions, resident memory stayed flat and a replay matched the first result. The first call after an edit takes about 0.2 ms more than an unchanged call. The agent trials are still to run.

## 3. Separate computation from access to the host

First run the timeline rule with no script access to files, databases or the clock. Verify the same result. Then try a version that attempts each operation, directly and through a helper. Check that the host refuses the attempt before any data is read or changed. Keep any clock used for host deadlines separate from the time visible to a script.

Use the results to compare three ways for a script to work with the application.

- **Transform supplied values.** Give the function a fixed input and collect its result. Check that it can run with no access to files, databases or the clock.
- **Return a query or proposed change.** Let the host inspect a description like the timeline result. For a write experiment, propose a list of records to archive. Preview exact targets without changing them. On approval, recheck permissions and whether the targets have changed. Test rejection, stale previews and rollback.
- **Call a host service.** Try this when one operation depends on the live result of another. Compare the cost and clarity of multiple pure calls with a single script that calls a narrowly defined service. Keep the effects visible.

Blood checks the services used by the interpreter. BHB would need to infer the possible effects of each script function, including effects reached through helpers and literal includes. Start with the [parser's existing PDO flag](../../src/parser.blood). Try a conditional write, an unused helper, a computed path and SQL assembled from source strings. Report uncertainty and the source locations behind it. Distinguish the effects of constructing a proposal from those of carrying it out.

Compare inferred effects with operations recorded by a test host. A report of possible access grants no permission. The host must check every operation and treat returned data as untrusted. A script cannot give itself access by changing its source or inventing an operation name.

Try extending the existing [database service](../../src/database_service.blood) pattern to files and time. See whether one Blood service definition can supply callable operations, descriptions for agents and permission information. Look at Blood's [Lua interpreter](https://github.com/anomalyco/blood/tree/v0.0.26/pkg/lua) for a host interface. Compare a fixed clock with the real clock and a host that supplies neither.

**Result.** A host grants nothing by default. Before each call it refuses any file, database, clock or request operation reachable from the top level and the called function, through helpers and literal includes, with permission-denied at the operation's line. Nothing runs first. The runtime checks the same grants again, which covers the one conditional case, date with a computed timestamp. A test host with two grant sets confirmed that a reader cannot open the database and a writer can, and that a path outside the data folder still fails. describe reports each function's reachable operations from the same inventory that enforces them. The clock can be the system clock, a fixed timestamp or nothing.

A review found three ways a failure was mishandled, all now covered by tests. The timeline example indexed a returned list without checking its length and trapped on a short result. The example host ended a long session when one result could not be encoded as JSON. And a conditional clock denial came after a granted file write, which stayed written. Refusal before running covers only operations the inventory can find, and a failed call never undoes earlier writes, so the skill and [security policy](../../.github/SECURITY.md#embedding-experiments) now say so. Writing files no longer implies reading them. SQLite still changes the working directory of the whole process during invoke_with_database, which rules it out for hosts with threads. That reinforces keeping data in the host.

The check is conservative. An operation in an unreachable branch still refuses the call, and computed paths, SQL assembled from source strings and the difference between reads and writes are not reported yet. The archive example returns a proposal as plain data. The host side of approval, rechecking revisions and rejection is not built, and neither are host-defined operations or the comparison with Blood's Lua interface. Those are the next experiments in this section.

A Blood trap can end the host process. Keep process isolation for web requests. Use controlled fixtures for experiments with generated code. Purity and permission checks cannot close Blood's [known memory-safety gaps](../blood.md#risks-accepted-by-choosing-blood).

## 4. Test the rule in Bloodbook

Keep the [BHB and PHP contact directories](../../README.md#try-bloodbook) as the baseline. Both the [HTML page](../../bench/crud/bhb/index.bhb) and the [JSON endpoint](../../bench/crud/bhb/api/index.bhb) use [the same list logic](../../bench/crud/bhb/parts/list.bhb). It reads request fields, chooses an ordering and runs two queries. This gives us a smaller version of the timeline problem with answers we can already check.

In a disposable copy we extracted a function that takes the request fields and returns a trimmed search term, a sort key and a page number. The page code still handled HTTP, rejected array inputs, mapped sort keys to SQL and fetched 50 rows at a time. Three CLI cases ran without a database. With the 10,000-contact seed, 15 requests each to / and /api/ matched the original status, redirect location and body. These included an invalid sort, a bad page, an array input and an empty result.

We then edited just the function to default to company order for a nonempty search with no sort key. Ten checks passed without restarting the server. On each route, ?q=Ana matched the old ?q=Ana&sort=company response, while the unfiltered list and all three explicit orders stayed unchanged. Use Ana for this check. With Silva the first page of JSON was identical under both orders. Omit the sort key in the URL because the form sends an explicit choice.

This shows that a rule can work without querying SQLite. The page still has PDO access, and nothing prevents an edited function from using it. Recreate the extracted function in a separate fixture from the current list logic. Save the inputs and expected results so the host experiment can be repeated.

The embed case embed.edits_take_effect_on_the_next_call recreates the extracted function from the current list logic, with saved inputs and results, then applies the company-order edit, a syntax error and a recovery against one loaded script.

**Result with a host.** [examples/bloodbook](../../examples/bloodbook/README.md) is a Blood web application that owns the SQLite database, passes the query fields to search_plan as a map and validates the returned term, sort key and page before running its own prepared queries. Its /api/ bodies and statuses matched Bloodbook's for 17 requests over 10,000 contacts, including array inputs, invalid pages and duplicate fields. The company-order edit took effect on the next request while the host kept running. A syntax error kept the previous rule serving, and a rule that returned an unknown sort key or an excessive page, opened the database or looped forever failed only its request. [tests/bloodbook_host.py](../../tests/bloodbook_host.py) repeats all of this. The host answered in 4.4 ms against 5.9 ms for bhb serve, without a process per request.

The experiment needed no new language feature and no host callback. The rule decides and the host acts, so the rule's permissions are empty and easy to review. The cost is the host code that decodes fields, validates the plan and maps it to SQL, about 200 lines of Blood. The same rule change in Bloodbook meant editing a page that also handles HTTP and SQL. Repeating the change with an agent, as planned, is still open.

- **With a host**, give that same function just the input fields. Blood would validate the result, enforce access and page limits, and choose a prepared query. Ask an agent to repeat the change to both views without rebuilding Blood. Verify that a version of the function that tries to open the database fails before it can read any records.
- **For a write**, start with [contact editing](../../bench/crud/bhb/edit/index.bhb). The existing field_error function already validates supplied values. Try returning a proposed edit with the contact ID and expected revision. Have the host check permission and apply the change only if the revision still matches. Simulate a competing edit between preview and approval. The existing app increments the revision but does not check for stale edits.

Run uv run bench/crud.py --verify on the unchanged apps to check response bodies, redirects, failures and database integrity. Compare the experimental version separately, recording intentional differences. Decide whether the local server earns its maintenance cost as a development tool. Record which parts could be simpler or separate, including the management of database processes.

## 5. Add the timeline to a running application

Try this if Bloodbook leaves open questions about repeated interaction, aggregation or the cost of moving data into a web view. Create a small Blood application with a web view and a reproducible SQLite seed of timestamped events. Include known events at the range boundaries and save expected counts. Use the same data and interaction sequence for each implementation. Start with an overview, zoom into a range, select a point to inspect its events, then save the view and reopen it without the agent. Ask the agent to add the comparison with the preceding period after the first version works.

- The web view draws the chart and handles input. JavaScript sends the visible interval, width and filters. Check that a late response from an earlier zoom cannot replace a newer one.
- BHB describes the data needed for this view. Blood validates the request against the caller's permissions and limits, selects a prepared query and asks SQLite to aggregate the events. Return a bounded series for the chart and fetch individual records only on demand.
- If the result needs further interpretation, try a second pure function that receives the aggregate rows. Run the same logic from a command-line report or an agent without opening the web view.
- Test empty ranges, events on bucket boundaries, invalid widths, unauthorized filters and requests for excessive detail. Compare counts against a reference query. The host must enforce the limits even if the script asks for more.

Compare three ways to add the same feature. Give JavaScript direct access to the same restricted native operations, implement the logic directly in Blood, then try the embedded BHB version. Keep data access and the chart equivalent. Measure time to a correct feature, changes required in the executable, time to first display, zoom latency, peak memory and bytes crossing each boundary.

Keep BHB in the design only if it earns its place. Can the agent change the comparison rule without rebuilding the host, reuse it outside the web view or make its permissions easier to review? If JavaScript and a small native interface do just as well, record that result.

## 6. Let an agent operate the application

### Can an agent write correct BHB today?

Prepare a fixed set of prompts, sample inputs and held-out checks. Compare runs with and without the [writing skill](../../skills/bhb/SKILL.md). Give both groups the same isolated workspace outside this checkout so the repository instructions do not point the control group to the skill. Use fresh sessions, the same model and settings, the same prompts, fixtures and tools, and several attempts per task. Keep the expected answers independent of the skill examples. Include an HTML page with special characters, a JSON transformation with missing fields and a filtered SQLite query with an input that contains a quote.

Check the first program against held-out inputs before giving the agent diagnostics. Record first-attempt correctness, unsupported PHP features, wrong results, unnecessary access, corrections to a passing program and tokens spent on instructions and retries. Count failed attempts too. Compare equivalent PHP and Blood tasks where the same inputs and expected results make sense.

Use recurring failures to decide whether to improve the skill, diagnostics or language. Run the skill examples against the built interpreter and check the function reference against the built-in table. Investigate generating signatures from that table if the two drift.

One parser discrepancy surfaced while checking the skill. Both time and request_body take zero arguments, yet the interpreter accepts one and ignores its value. Add refusal cases for both calls, including in an unreachable branch, when fixing the argument check. Keep the zero-argument signatures in the skill.

### What guidance depends on embedding?

- Keep interpreter development guidance in [AGENTS.md](../../AGENTS.md). Consider a separate development skill only if a recurring task needs more guidance than the repository already provides.
- Once a Blood application can actually invoke a BHB file, add a separate embedding skill. Demonstrate a working call, input and result conversion, service grants, limits and failure handling. Verify the example against an application that uses the public interface. **Done:** the [embedding skill](../../skills/bhb-embed/SKILL.md) quotes [examples/timeline](../../examples/timeline/src/main.blood) and its manifest verbatim and documents bhb-host for trials without Blood.
- Have the example application describe its own operations from the same definitions it uses to expose them. Test with two callers whose permissions differ. Check the names, argument types, results, effects and grants against real calls. Keep these details out of the general writing skill.

### Can one program replace a sequence of tool calls?

Give the agent the same task and authorized operations in two forms. In one, it calls tools individually. In the other, it submits a BHB program that composes those operations and returns a result. This is the idea behind [Code Mode](https://developers.cloudflare.com/agents/tools/codemode/). Start with local functions. MCP is an optional way to expose or obtain tools.

Ask for an activity comparison, then save the working program as a reusable feature. Change the data and run it again without model calls. Compare with generated JavaScript using the same operations. Record correctness, model calls, tokens, elapsed time, retries, intermediate records shown to the model and the permissions actually used. Track mistakes caused by differences from PHP.

For the archive example, compare approving each operation during execution with reviewing a complete proposal first. Check that a rejected operation never runs and that retrying after a failure cannot silently apply a change twice.

## Next steps for the embedding interface

The interface is enough for developers and agents to start experimenting. These findings shape what to try next.

- **Package boundary. Done.** The interpreter is now the bhb package in src/ and needs .Clock, .Stdio, .Fs and .Random. The command line and server form bhb.cli at the project root, the only package with http, network, process and scheduler access. The cost is 36 interpreter items made pub for the CLI. They are not part of the embedding interface, and Blood offers no narrower visibility. Blood approves grants only in the root manifest, which is why the CLI is the root.
- **Host-owned data. Done for reads.** The Bloodbook search host shows a script deciding and the host acting, without callbacks. Consider whether invoke_with_database still earns its place. It links SQLite and changes the process's working directory.
- **Proposals.** Build the host side of the archive and contact edit examples next: preview, permission and revision checks, rejection, stale previews and retries that cannot apply twice. This is the write counterpart of the search host.
- **Agent trials.** Give agents the embedding skill, bhb-host and the search host, and record first-attempt correctness, retries and the permissions they request and exercise. Ask one to make the company-order change without being told where the rule lives.
- **Held back.** New language features, general host callbacks and faster value conversion wait until an experiment needs them. The search host needed none.

## When to stop

Stop when we can demonstrate the useful behavior, explain why someone would choose BHB, and describe what the host must guarantee and what it costs to maintain. A simpler solution in Blood or JavaScript is a useful finding. There is no requirement to finish every experiment.

Give the owner a proposed scope with evidence for each choice.

- **Keep** the capabilities needed for the working examples. Name the tests that protect them.
- **Simplify** behavior or implementation that costs more to maintain than the examples justify.
- **Remove** experiments or existing features that no longer serve the chosen uses.
- **Reconsider later** ideas that can wait for Blood to stabilize.

Record measurements and conditions in [benchmarks.md](../benchmarks.md). The owner records the agreed scope in [specifications.md](../specifications.md) and decides when to freeze it. Fold accepted technical decisions into [implementations.md](../implementations.md) and observable expectations into [tests.yaml](../tests.yaml). Retire this plan after the owner reviews the completed work.

## Optional experiments

### Find the right work for Blood

Start with ordinary functions, arrays and loops. Compare a transformation written as a BHB loop, a composition of built-ins and a native operation over the same data. For the timeline, compare passing all rows into BHB with keeping aggregation in SQLite. Measure copies and intermediate arrays as well as time. Check ordering, errors and limits before combining operations or running them in parallel. Consider new syntax only if the existing subset gets in the way.

### Command-line workloads

[Cold start](../benchmarks.md#invocation-checks) favors BHB. [Long loops](../benchmark-history.md#6-command-line-scripts) favor PHP, and sh and Perl also start quickly. Test complete jobs in BHB, PHP and Python. Record where a script becomes awkward or impossible with the available functions.

- **JSON report.** Read contacts with an ID, name and company. Extract the names with either foreach or array_column, then use array_join to separate them with newlines. Generate a fixed dataset of 50,000 records and a reference output, then vary the input size. Measure the cost of building arrays that include fields the report never reads.
- **CSV import into SQLite.** Compare parsing and inserting one row at a time with letting Blood parse batches while BHB describes the transformation. Keep transaction boundaries and durability the same. Check malformed rows, rollback and whether memory stays bounded as the input grows.
- **Log summary.** Count events by type and print the most frequent ones. Compare reading a whole file with processing chunks. Check lines split across chunks and the final line without a newline.

Check identical results before timing. Measure elapsed time and peak memory, separating startup from repeated execution where possible. Include conversion between Blood and BHB values. For a promising operation, compare a direct Blood implementation to see how much time the interpreter adds. Favor a new built-in only when a real job benefits.

Use these jobs to decide which CLI features matter. Test reading one folder and writing to another. Decide how to grant access, what happens without grants and how to keep application code, data files and SQLite databases separate. Candidates include arguments, standard input and error, exit status, a shebang, longer limits, regular expressions, sprintf and sorting with a callback. Streaming output would change today's promise that a failed run writes nothing to standard output. Running external programs conflicts with the current access rules.

### Check HTML in context

Escaping in <?= ... ?> works for HTML text and quoted attributes. A URL, inline script or style needs different treatment. First see whether a checker can identify risky expressions without changing what existing templates print.

Try Blood's [HTML package](https://github.com/anomalyco/blood/tree/v0.0.26/pkg/html) against examples with a link, a script, raw echo and a conditional include that changes the surrounding markup. Check whether a diagnostic can point to the expression and explain when the context is unknown. Use Bloodbook to see how often the checker flags ordinary templates.

### Compile a template to native code

Take the [table benchmark](../../bench/table.bhb) and try translating just the operations it needs into Blood. Compare the interpreter, generated code, hand-written Blood and PHP with OPcache. Measure build time, binary size, startup and repeated rendering separately.

Check identical output, errors, source locations and resource limits. Record any assumptions about input types. Use the result to decide whether avoiding instruction dispatch is worth maintaining a second way to execute a template.

### Run the invoice template in a browser

If the invoice can render from memory, try compiling that interpreter to WebAssembly using Blood's [freestanding examples](https://github.com/anomalyco/blood/tree/v0.0.26/bench/wasm). Supply the template and data from a local page. Compare output, diagnostics and limits with the native interpreter. Measure download size, time to first preview and time to update after an edit.

A useful result would be a live template preview that works offline. Record any host imports it needs and whether the same interpreter source can serve both targets.

## Maintain the local server and follow up on SQLite

Keep the development server for interactive edits, browser tests and the case where isolated scripts share long-lived database services. On Blood upgrades, check Bloodbook correctness with --verify, run the focused PDO pass over HTTP and [exercise cleanup and recovery](../../tests/database_processes.py). An embedded host that reuses connections must also show that failed calls leave no open transactions or handles for the next caller.

Use the [upstream issue workflow](../implementations.md#reporting-issues-upstream) for suspected bsqlite problems. Prioritize correctness, data integrity, isolation, workloads that become impractical, limitations affecting other Blood applications and fixes that would let us simplify BHB. Run targeted measurements when an upstream change or an observed problem gives us a reason.

- **Search and aggregation.** Consult the [standalone results](../benchmark-history.md#5-bsqlite-without-bhb) for [index ordering during search](https://github.com/anomalyco/blood/issues/6598#issuecomment-8237592749) and [scans of columns with defaults](https://github.com/anomalyco/blood/issues/13279). The latter affects a sum over revision, which the directory does not run. Measure the actual timeline queries before deciding where to aggregate.
- **Writer checks.** Opening a writer per request was expensive. The [server today](../implementations.md#database-processes) checks the file fully before keeping a trusted writer. Damage in place can go unnoticed between checks. If [repeated validation under the write lock](https://github.com/anomalyco/blood/issues/2393#issuecomment-8258910078) becomes cheaper, compare fully checked writers again and see whether we can remove that risk.
- **Concurrent writes.** Keep testing committed rows, rollback and recovery. The [Linux throughput drop at eight clients](../benchmark-history.md#linux-with-database-processes) alone does not justify a writer scheduler. If a real workload stalls, separate [lock duration](../benchmark-history.md#time-under-the-write-lock) from time asleep waiting for the lock before proposing a change.

### Other server work

- One cross join reached about 221 MiB against BHB's 128 MiB limit. The server can restart a database process after the 24-second deadline, but production still needs a memory limit from the operating system or bsqlite.
- Sessions, cookies and CSRF protection remain deferred. They need an owner decision and a source of random tokens before Bloodbook can be considered for shared use.
