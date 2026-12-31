# What comes next

Can an agent give a running Blood application a new interactive feature without rebuilding it? Try adding a timeline to an application that already stores events in SQLite. Give the agent the available operations and example inputs. Let it write the view and the BHB files that answer requests from the view. Once installed, the feature should keep working without the agent.

The PHP idea worth testing is that a file can answer a request. Edit the file and the next request sees the change. Each invocation gets fresh state. A web page can produce HTML, an API can produce JSON and an embedded handler could return a value directly to its caller. The interesting question for Blood is how much of that handler can be a pure function.

## What we can do now

The [feature freeze](../specifications.md#keeping-up-with-blood) still applies. Continue bug fixes, security fixes, Blood upgrades and measurements of the existing implementation. The experiments below do not settle the design of new commands, syntax or APIs. New features still need the owner's decision once Blood is predictable.

- Run the example below through BHB and PHP. Vary the time range and width. Check for the same result after unrelated requests and after an error.
- Trace which services are available to the [evaluator](../../src/evaluator.blood) and which the example actually uses. Repeat for an invoice template, a file-based report and a Bloodbook page.
- Use the [Bloodbook search experiment](#start-with-bloodbook) to check which decisions can move into an ordinary function. Measure the cost of passing data through the interpreter with the JSON report below.
- Evaluate the [writing skill](../../skills/bhb/SKILL.md) on tasks the current interpreter supports. The comparison in part 4 can start before embedding exists.

Record measurements and their conditions in [benchmarks.md](../benchmarks.md). The owner keeps product decisions in [specifications.md](../specifications.md). Move proven technical decisions into [implementations.md](../implementations.md) and verifiable expectations into [tests.yaml](../tests.yaml). Retire this plan after review when the work is complete.

## 1. Treat a request as a function call

Start with a user asking to compare activity in the visible time range with the preceding period. The script decides which two periods to compare and how much detail to request. It can do this without seeing a single event.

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

The example assumes valid inputs. The two ranges include their start and exclude their end, so an event at 100 belongs only to the current period. The last line lets us observe the result today. BHB [rejects a return value outside a function](../../src/control.blood). Try calling an ordinary named function from the host before considering new syntax.

A pure handler should give the same result or application error for the same inputs and fixed program, without reading changing external state or making changes outside the call. Local assignments, loops and a private output buffer can fit that model. A read from a live database or the clock breaks it even if the script writes nothing. Supply a timestamp or a snapshot explicitly when it is needed.

- Compare a template whose output the host captures with a function that returns an array. Can the host use the array directly and serialize it only when a caller needs JSON? Decide how to handle a function that both prints and returns a value.
- Use the [bench command](../../src/host.blood) as the example of compiling once and starting fresh on each call. Alternate inputs, deliberately fail a call and replay the first one. Check output, diagnostics and resource limits. Editing an included file should affect the next invocation without changing one already in progress.
- Keep the invoice as a small test of rendering with supplied data and includes. A template should be able to render it without opening files, consulting the clock or connecting to a database. Keep today's web and CLI behavior intact.

### Start with Bloodbook

Keep the [BHB and PHP contact directories](../../README.md#try-bloodbook) as the baseline. Both the [HTML page](../../bench/crud/bhb/index.bhb) and the [JSON endpoint](../../bench/crud/bhb/api/index.bhb) use [the same list logic](../../bench/crud/bhb/parts/list.bhb). It reads request fields, chooses an ordering and runs two queries. This gives us a smaller version of the timeline problem with answers we can already check.

In a disposable copy we extracted a function that takes the request fields and returns a trimmed search term, a sort key and a page number. The page code still handled HTTP, rejected array inputs, mapped sort keys to SQL and fetched 50 rows at a time. Three CLI cases ran without a database. With the 10,000-contact seed, 15 requests each to / and /api/ matched the original status, redirect location and body. These included an invalid sort, a bad page, an array input and an empty result.

We then edited just the function to default to company order for a nonempty search with no sort key. Ten checks passed without restarting the server. On each route, ?q=Ana matched the old ?q=Ana&sort=company response, while the unfiltered list and all three explicit orders stayed unchanged. Use Ana for this check. With Silva the first page of JSON was identical under both orders. Omit the sort key in the URL because the form sends an explicit choice.

This shows that a rule can work without querying SQLite. The page still has PDO access, and nothing prevents an edited function from using it. Two experiments remain.

- **With a host**, give that same function just the input fields. Blood would validate the result, enforce access and page limits, and choose a prepared query. Ask an agent to repeat the change to both views without rebuilding Blood. Verify that a version of the function that tries to open the database fails before it can read any records.
- **For a write**, start with [contact editing](../../bench/crud/bhb/edit/index.bhb). The existing field_error function already validates supplied values. Try returning a proposed edit with the contact ID and expected revision. Have the host check permission and apply the change only if the revision still matches. Simulate a competing edit between preview and approval. The existing app increments the revision but does not check for stale edits.

Run uv run bench/crud.py --verify on the unchanged apps to check response bodies, redirects, failures and database integrity. Compare the experimental version separately, recording intentional differences. The timeline then tests what Bloodbook cannot tell us about repeated interaction, aggregation and the cost of moving data into a web view.

## 2. Add the timeline to a running application

Use one fixed SQLite dataset and the same interaction sequence for each implementation. Start with an overview, zoom into a range, select a point to inspect its events, then save the view and reopen it without the agent. Ask the agent to add the comparison with the preceding period after the first version works.

- The web view draws the chart and handles input. JavaScript sends the visible interval, width and filters. Check that a late response from an earlier zoom cannot replace a newer one.
- BHB describes the data needed for this view. Blood validates the request against the caller's permissions and limits, selects a prepared query and asks SQLite to aggregate the events. Return a bounded series for the chart and fetch individual records only on demand.
- If the result needs further interpretation, try a second pure function that receives the aggregate rows. Run the same logic from a command-line report or an agent without opening the web view.
- Test empty ranges, events on bucket boundaries, invalid widths, unauthorized filters and requests for excessive detail. Compare counts against a reference query. The host must enforce the limits even if the script asks for more.

Compare three ways to add the same feature. Give JavaScript direct access to the same restricted native operations, implement the logic directly in Blood, then try the embedded BHB version. Keep data access and the chart equivalent. Measure time to a correct feature, changes required in the executable, time to first display, zoom latency, peak memory and bytes crossing each boundary.

Keep BHB in the design only if it earns its place. Can the agent change the comparison rule without rebuilding the host, reuse it outside the web view or make its permissions easier to review? If JavaScript and a small native interface do just as well, record that result.

## 3. Separate computation from access to the host

Compare three ways for a script to work with the application.

- **Transform supplied values.** Give the function a fixed input and collect its result. Check that it can run with no access to files, databases or the clock.
- **Return a query or proposed change.** Let the host inspect a description like the timeline result. For a write experiment, propose a list of records to archive. Preview exact targets without changing them. On approval, recheck permissions and whether the targets have changed. Test rejection, stale previews and rollback.
- **Call a host service.** Try this when one operation depends on the live result of another. Compare the cost and clarity of multiple pure calls with a single script that calls a narrowly defined service. Keep the effects visible.

Blood checks the services used by the interpreter. BHB would need to infer the possible effects of each script function, including effects reached through helpers and literal includes. Start with the [parser's existing PDO flag](../../src/parser.blood). Try a conditional write, an unused helper, a computed path and SQL assembled from source strings. Report uncertainty and the source locations behind it. Distinguish the effects of constructing a proposal from those of carrying it out.

Compare inferred effects with operations recorded by a test host. A report of possible access grants no permission. The host must check every operation and treat returned data as untrusted. A script cannot give itself access by changing its source or inventing an operation name.

Try extending the existing [database service](../../src/database_service.blood) pattern to files and time. See whether one Blood service definition can supply callable operations, descriptions for agents and permission information. Look at Blood's [Lua interpreter](https://github.com/anomalyco/blood/tree/v0.0.26/pkg/lua) for a host interface. Compare a fixed clock with the real clock and a host that supplies neither.

A Blood trap can end the host process. Keep process isolation for web requests. Use controlled fixtures for experiments with generated code. Purity and permission checks cannot close Blood's [known memory-safety gaps](../blood.md#risks-accepted-by-choosing-blood).

## 4. Let an agent operate the application

### Can an agent write correct BHB today?

Compare runs with and without the [writing skill](../../skills/bhb/SKILL.md). Use fresh sessions, the same model and settings, the same prompts, fixtures and tools, and several attempts per task. Keep the expected answers independent of the skill examples. Include an HTML page with special characters, a JSON transformation with missing fields and a filtered SQLite query with an input that contains a quote.

Check the first program against held-out inputs before giving the agent diagnostics. Record first-attempt correctness, unsupported PHP features, wrong results, unnecessary access, corrections to a passing program and tokens spent on instructions and retries. Count failed attempts too. Compare equivalent PHP and Blood tasks where the same inputs and expected results make sense.

Use recurring failures to decide whether to improve the skill, diagnostics or language. Run the skill examples against the built interpreter and check the function reference against the built-in table. Investigate generating signatures from that table if the two drift.

One parser discrepancy surfaced while checking the skill. Both time and request_body take zero arguments, yet the interpreter accepts one and ignores its value. Add refusal cases for both calls, including in an unreachable branch, when fixing the argument check. Keep the zero-argument signatures in the skill.

### What guidance depends on embedding?

- Keep interpreter development guidance in [AGENTS.md](../../AGENTS.md). Consider a separate development skill only if a recurring task needs more guidance than the repository already provides.
- Once a Blood application can actually invoke a BHB file, add a separate embedding skill. Demonstrate a working call, input and result conversion, service grants, limits and failure handling. Verify the example against an application that uses the public interface.
- Have the example application describe its own operations from the same definitions it uses to expose them. Test with two callers whose permissions differ. Check the names, argument types, results, effects and grants against real calls. Keep these details out of the general writing skill.

### Can one program replace a sequence of tool calls?

Give the agent the same task and authorized operations in two forms. In one, it calls tools individually. In the other, it submits a BHB program that composes those operations and returns a result. This is the idea behind [Code Mode](https://developers.cloudflare.com/agents/tools/codemode/). Start with local functions. MCP is an optional way to expose or obtain tools.

Ask for an activity comparison, then save the working program as a reusable feature. Change the data and run it again without model calls. Compare with generated JavaScript using the same operations. Record correctness, model calls, tokens, elapsed time, retries, intermediate records shown to the model and the permissions actually used. Track mistakes caused by differences from PHP.

For the archive example, compare approving each operation during execution with reviewing a complete proposal first. Check that a rejected operation never runs and that retrying after a failure cannot silently apply a change twice.

## 5. Find the right work for Blood

Start with ordinary functions, arrays and loops. Compare a transformation written as a BHB loop, a composition of built-ins and a native operation over the same data. For the timeline, compare passing all rows into BHB with keeping aggregation in SQLite. Measure copies and intermediate arrays as well as time. Check ordering, errors and limits before combining operations or running them in parallel. Consider new syntax only if the existing subset gets in the way.

### Command-line workloads

[Cold start](../benchmarks.md#1-cold-start) favors BHB. [Long loops](../benchmarks.md#6-command-line-scripts) favor PHP, and sh and Perl also start quickly. Test complete jobs in BHB, PHP and Python. Record where a script becomes awkward or impossible with the available functions.

- **JSON report.** Read contacts with an ID, name and company. Extract the names with either foreach or array_column, then use array_join to separate them with newlines. Start with 50,000 records, then vary the input size. Measure the cost of building arrays that include fields the report never reads.
- **CSV import into SQLite.** Compare parsing and inserting one row at a time with letting Blood parse batches while BHB describes the transformation. Keep transaction boundaries and durability the same. Check malformed rows, rollback and whether memory stays bounded as the input grows.
- **Log summary.** Count events by type and print the most frequent ones. Compare reading a whole file with processing chunks. Check lines split across chunks and the final line without a newline.

Check identical results before timing. Measure elapsed time and peak memory, separating startup from repeated execution where possible. Include conversion between Blood and BHB values. For a promising operation, compare a direct Blood implementation to see how much time the interpreter adds. Favor a new built-in only when a real job benefits.

Use these jobs to decide which CLI features matter. Test reading one folder and writing to another. Decide how to grant access, what happens without grants and how to keep application code, data files and SQLite databases separate. Candidates include arguments, standard input and error, exit status, a shebang, longer limits, regular expressions, sprintf and sorting with a callback. Streaming output would change today's promise that a failed run writes nothing to standard output. Running external programs conflicts with the current access rules.

## Further experiments

### Check HTML in context

Escaping in <?= ... ?> works for HTML text and quoted attributes. A URL, inline script or style needs different treatment. First see whether a checker can identify risky expressions without changing what existing templates print.

Try Blood's [HTML package](https://github.com/anomalyco/blood/tree/v0.0.26/pkg/html) against examples with a link, a script, raw echo and a conditional include that changes the surrounding markup. Check whether a diagnostic can point to the expression and explain when the context is unknown. Use Bloodbook to see how often the checker flags ordinary templates.

### Compile a template to native code

Take the [table benchmark](../../bench/table.bhb) and try translating just the operations it needs into Blood. Compare the interpreter, generated code, hand-written Blood and PHP with OPcache. Measure build time, binary size, startup and repeated rendering separately.

Check identical output, errors, source locations and resource limits. Record any assumptions about input types. Use the result to decide whether avoiding instruction dispatch is worth maintaining a second way to execute a template.

### Run the invoice template in a browser

If the invoice can render from memory, try compiling that interpreter to WebAssembly using Blood's [freestanding examples](https://github.com/anomalyco/blood/tree/v0.0.26/bench/wasm). Supply the template and data from a local page. Compare output, diagnostics and limits with the native interpreter. Measure download size, time to first preview and time to update after an edit.

A useful result would be a live template preview that works offline. Record any host imports it needs and whether the same interpreter source can serve both targets.

## Keep checking the server and SQLite

Bloodbook tests what happens when short-lived scripts share a long-lived database service. Keep the existing database processes, reader behavior and request isolation. On Blood upgrades run the PDO cases locally and over HTTP, [test database recovery and request cleanup](../../tests/database_processes.py) and repeat the [Bloodbook comparisons](../benchmarks.md#3-bloodbook-over-http). Any embedded host that reuses connections will need to show that failed calls leave no open transactions or handles for the next caller.

Track changes in Blood's SQLite implementation, bsqlite, through the [upstream issue workflow](../implementations.md#reporting-issues-upstream). Measure query time separately from the cost of starting a request, passing values and running BHB.

- **Search and aggregation.** Repeat the [standalone queries](../benchmarks.md#5-bsqlite-without-bhb) for [index ordering during search](https://github.com/anomalyco/blood/issues/6598#issuecomment-8237592749) and [scans of columns with defaults](https://github.com/anomalyco/blood/issues/13279). The latter affects a sum over revision, which the directory does not run. Measure the actual timeline queries before deciding where to aggregate.
- **Writer checks.** Opening a writer per request was expensive. The [server today](../implementations.md#database-processes) checks the file fully before keeping a trusted writer. Damage in place can go unnoticed between checks. If [repeated validation under the write lock](https://github.com/anomalyco/blood/issues/2393#issuecomment-8258910078) becomes cheaper, compare fully checked writers again and see whether we can remove that risk.
- **Concurrent writes.** Repeat inserts and updates at one, two, four and eight clients. Separate [time holding the lock](../benchmarks.md#time-under-the-write-lock) from time asleep waiting for it. Recheck the [Linux RAM disk drop](../benchmarks.md#linux-with-database-processes) of about a quarter in inserts from two or four clients to eight. Its cause is still unknown. Consider having the server hand out write turns only if waits still dominate.

### Other server work

- One cross join reached about 221 MiB against BHB's 128 MiB limit. The server can restart a database process after the 24-second deadline, but production still needs a memory limit from the operating system or bsqlite.
- The [Mac CGI comparison](../benchmarks.md#4-behind-apache) answered the main question. Checking the launcher with Apache on Linux is optional and would require adapting the module paths in [bench/apache.py](../../bench/apache.py) and having php-fpm available.
- Sessions, cookies and CSRF protection remain deferred. They need an owner decision and a source of random tokens before Bloodbook can be considered for shared use.
