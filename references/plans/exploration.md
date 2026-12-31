# What comes next

Could a Blood application hand a BHB template an invoice and get back HTML without giving the template access to a clock, a file or a database? Start there. Then ask how someone running a script can tell what it might do, and how much work Blood can do directly while the script stays easy to write.

The first version runs [Bloodbook](../../README.md#try-bloodbook). Keep it working and measured. Command-line scripts give us a second place to test the same ideas about permissions and performance.

## What we can do now

The [feature freeze](../specifications.md#keeping-up-with-blood) still applies. Continue bug fixes, security fixes, Blood upgrades and measurements of the existing implementation. The order below is for investigation. New features, including any public API or command, still need the owner's decision once Blood is predictable.

- Trace which host services a simple template needs today, from loading the source to returning the output. Compare the services available to the evaluator with those the template actually uses.
- Take a template, a file-based report and a Bloodbook page. On paper, list the operations each might request and where each is checked today. Use these examples to judge whether a permissions report would help someone decide to run a script.
- Repeat the initial JSON report comparison in part 3 with a reproducible fixture. Use the same input for a fresh process and for repeated runs of a compiled program.

Record measurements and their conditions in [benchmarks.md](../benchmarks.md). The owner keeps product decisions in [specifications.md](../specifications.md). As work proves useful, move technical decisions into [implementations.md](../implementations.md) and verifiable expectations into [tests.yaml](../tests.yaml). Retire this plan after review when the work is complete.

## 1. Embed BHB in a Blood application

Start with an editable invoice template. The host supplies the template, customer and line items. The template calculates totals, escapes names and returns HTML. Changing the template should require no rebuild of the host.

BHB already separates the compiled program from the state of each render. The [bench command](../../src/host.blood) compiles once and renders repeatedly. The [evaluator](../../src/evaluator.blood) still needs the clock, Libc and a database service even for a page that uses none of them.

- Separate loading source and resolving literal includes from running the program. Try supplying all source files from memory. Look at Blood's [Lua interpreter](https://github.com/anomalyco/blood/tree/v0.0.26/pkg/lua) for an example of a host supplying data and operations.
- BHB uses one [database service](../../src/database_service.blood) with local and remote implementations. Try using Blood services for file access and time in the same way. Can the simplest host render the invoice without supplying any of those services? Can a test host supply a fixed time?
- Compile once, alternate customers and deliberately fail a render between two successful ones. Check the output, error locations, limits and absence of state left over from earlier renders. Measure the cost of passing data into BHB as well as rendering it.
- Compare the result with calling bhb run and with rendering directly in Blood. Decide whether editable templates and control over access justify maintaining a library. A second example could be a static site builder where Blood reads Markdown and BHB renders the theme.

A Blood trap can end the process that hosts the interpreter. Keep the web server's separate process per request. Document what an in-process caller would risk before recommending embedding.

## 2. Show what a script might access

Blood checks which services the interpreter can use. BHB would have to examine the script itself to tell its caller what the script might do. The [parser](../../src/parser.blood) already records the presence of a PDO constructor, and BHB loads literal includes and checks calls before execution.

- Try a report that distinguishes reading files, changing files, reading or changing a database and consulting the clock. Show the file and line behind each finding. Keep the host's work of loading the program separate from the script's access to data.
- Follow calls and includes. Try an unused helper, a conditional write, a computed filename and SQL assembled from source strings. Report uncertainty when the operation or target depends on input. A script that might write must never appear read-only.
- Compare the report with operations recorded by a test host across different inputs. Check that the host still enforces the grants at each operation, including when a script catches a failure. A report grants no access.
- Try the same rules in a command-line report that can read one folder and write to another. Decide what happens without grants, how the caller names folders and how BHB explains a refusal. Preserve the separation between application code, data files and SQLite databases.

The useful result is a report that helps a person choose permissions and a host that can enforce them independently. Blood's [known memory-safety gaps](../blood.md#risks-accepted-by-choosing-blood) still rule out promising safe execution of untrusted scripts.

## 3. Find the right work for Blood in command-line scripts

[Cold start](../benchmarks.md#1-cold-start) favors BHB. [Long loops](../benchmarks.md#6-command-line-scripts) favor PHP, and sh and Perl also start quickly. Test complete jobs in BHB, PHP and Python. Record where a script becomes awkward or impossible with the available functions.

- **JSON report.** Read contacts with an ID, name and company. Extract the names with either foreach or array_column, then use array_join to separate them with newlines. Start with 50,000 records, then vary the input size. Measure the cost of building arrays that include fields the report never reads.
- **CSV import into SQLite.** Compare parsing and inserting one row at a time with letting Blood parse batches while BHB describes the transformation. Keep transaction boundaries and durability the same. Check malformed rows, rollback and whether memory stays bounded as the input grows.
- **Log summary.** Count events by type and print the most frequent ones. Compare reading a whole file with processing chunks. Check lines split across chunks and the final line without a newline.

Check identical results before timing. Measure elapsed time and peak memory, separating startup from repeated execution where possible. Include conversion between Blood and BHB values. For a promising operation, compare a direct Blood implementation to see how much time the interpreter adds. Favor a new built-in only when a real job benefits.

Use these jobs to decide which CLI features matter. Candidates include arguments, standard input and error, exit status, a shebang, longer limits, regular expressions, sprintf and sorting with a callback. Streaming output would change today's promise that a failed run writes nothing to standard output. Running external programs conflicts with the current access rules.

## 4. Check HTML in context

Escaping in <?= ... ?> works for HTML text and quoted attributes. A URL, inline script or style needs different treatment. First see whether a checker can identify risky expressions without changing what existing templates print.

Try Blood's [HTML package](https://github.com/anomalyco/blood/tree/v0.0.26/pkg/html) against examples with a link, a script, raw echo and a conditional include that changes the surrounding markup. Check whether a diagnostic can point to the expression and explain when the context is unknown. Use Bloodbook to see how often the checker flags ordinary templates.

## 5. Compile a template to native code

Take the [table benchmark](../../bench/table.bhb) and try translating just the operations it needs into Blood. Compare the interpreter, generated code, hand-written Blood and PHP with OPcache. Measure build time, binary size, startup and repeated rendering separately.

Check identical output, errors, source locations and resource limits. Record any assumptions about input types. Use the result to decide whether avoiding instruction dispatch is worth maintaining a second way to execute a template.

## 6. Run the invoice template in a browser

If the invoice can render from memory, try compiling that interpreter to WebAssembly using Blood's [freestanding examples](https://github.com/anomalyco/blood/tree/v0.0.26/bench/wasm). Supply the template and data from a local page. Compare output, diagnostics and limits with the native interpreter. Measure download size, time to first preview and time to update after an edit.

A useful result would be a live template preview that works offline. Record any host imports it needs and whether the same interpreter source can serve both targets.

## 7. Maintain Bloodbook and follow up on SQLite

Keep the existing database processes, reader behavior and request isolation. Repeat the [Bloodbook comparisons](../benchmarks.md#3-bloodbook-over-http) on Blood upgrades. Further performance work can wait for evidence of a change or a specific workload that needs it. Safety fixes remain a priority throughout.

- One cross join reached about 221 MiB against BHB's 128 MiB limit. The server can restart a database process after the 24-second deadline, but production still needs a memory limit from the operating system or bsqlite.
- [Repeated writer admission](https://github.com/anomalyco/blood/issues/2393#issuecomment-8258910078) is reported upstream. The [investigation](../../issues/bsqlite-refresh-admission.md) also covers lock waits. After the next Blood release, recheck the backoff and the drop of about a quarter in Linux inserts from two or four clients to eight. If the problem persists, consider having the server hand out write turns.
- The [Mac CGI comparison](../benchmarks.md#4-behind-apache) answered the main question. Checking the launcher with Apache on Linux is optional and would require adapting the module paths in [bench/apache.py](../../bench/apache.py) and having php-fpm available.
- Sessions, cookies and CSRF protection remain deferred. They need an owner decision and a source of random tokens before Bloodbook can be considered for shared use.
