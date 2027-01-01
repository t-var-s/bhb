<img width="1200" height="900" alt="bhb_banner" src="https://github.com/user-attachments/assets/7cc603f1-de6e-4661-adce-7672ac4b3d0b" />

# BHB

BHB is a small PHP-inspired scripting language written in [Blood](https://github.com/anomalyco/blood). It makes the behavior of a Blood application editable while it runs. You or a coding agent can write a function in a BHB file, and the application supplies its inputs, controls access to its services and decides what to do with the result. No rebuild or restart required.

Imagine changing how an application ranks search results, when a backup runs or what a drum machine plays next, just by editing a file. BHB favors pure functions that turn ordinary values into decisions, data or instructions for the application to carry out. The [embedding interface](#call-it-from-blood) is experimental.

BHB also preserves one of PHP's simplest ideas. **One file can answer a request.** Run it from the command line, open it in a browser with the local development server or [call it directly from Blood](#call-it-from-blood).

## One file, one request

Suppose your app displays a timeline. A user wants to compare the visible period with the one immediately before it. If the chart shows days 14 through 20, the comparison should cover days 7 through 13.

Save this rule as timeline.bhb. Each range includes its start and excludes its end.

```php
<?php
function periods($from, $to) {
    $span = $to - $from;
    return [
        'current' => [$from, $to],
        'previous' => [$from - $span, $from],
    ];
}

echo json_encode(periods(14, 21));
```

After [building BHB](#build), run the file from the project root.

```sh
build/bhb run timeline.bhb
```

```json
{"current":[14,21],"previous":[7,14]}
```

The function is pure. The same two numbers always give the same ranges. It can do its job without reading the clock or seeing anyone's events. The last line prints the result as JSON.

## Call it from Blood

A Blood application can [call the function](references/specifications.md#execution-model) and receive the array directly. The app can check permissions and ask SQLite for counts. JavaScript can draw the chart. To compare against the same period four weeks ago, you could change just the BHB file.

```blood
let script = bhb.load("rules/timeline.bhb", bhb.Options {})?
let outcome = bhb.invoke(script, "periods", [.Int(14), .Int(21)])?
```

outcome.value holds the array as a bhb.Data value. outcome.output holds anything the script printed. Each call starts with fresh variables. Call bhb.refresh before invoking the function to pick up edits. If an edit fails to load, the previous version remains available. Check the returned values before using them. [examples/timeline](examples/timeline/src/main.blood) is a complete program, and the [embedding skill](skills/bhb-embed/SKILL.md) covers setup, values, access and failures.

[examples/bloodbook](examples/bloodbook/README.md) goes further. A Blood web application owns Bloodbook's SQLite database and asks BHB functions which contacts a request wants and how a contact should change. It checks every answer, runs its own queries, applies proposed edits only at the revision they were made for, and picks up edits to the functions while it keeps running.

To try a function without writing Blood, build the [example host](examples/host/README.md).

```sh
bin/blood build --release bhb_host.main -o build/bhb-host
build/bhb-host call timeline.bhb periods '[14, 21]'
```

```json
{"value":{"current":[14,21],"previous":[7,14]},"output":"{\"current\":[14,21],\"previous\":[7,14]}","exited":false}
```

The host runs the file's top level before calling the function, so the echo line in timeline.bhb shows up as output. Drop it from a file meant only for embedding.

## How Blood fits in

Blood lets a function declare the services it needs. Follow the [evaluator](src/evaluator.blood) to the [database service](src/database_service.blood). The command line supplies a [local implementation](src/database.blood). The development server [talks to a separate database process](cli/remote_database.blood). In an embedded call, the service refuses every database operation. The host can run its own queries and pass selected data to the script.

Embedded scripts start with no grants. The host can allow file reads, file writes or a clock. It passes any request fields as ordinary values. The timeline and Bloodbook rules need no grants.

Use build/bhb-host describe to inspect possible operations in the file's top level and functions, including helpers and literal includes. BHB checks known uses before running and enforces grants at runtime. A conditional clock read can fail after a permitted file write. A failed call leaves earlier writes in place.

## Working with a coding agent

If you're asking an agent to write a .bhb file, point it to the [BHB writing skill](skills/bhb/SKILL.md) and give it sample input and the result you expect. The skill covers differences from PHP, [available functions](skills/bhb/references/functions.md) and how to check the result with BHB.

If the agent is wiring a script into a Blood application, point it to the [embedding skill](skills/bhb-embed/SKILL.md) as well.

For work on the interpreter itself, [AGENTS.md](AGENTS.md) explains how to use the project's Blood compiler and test the change.

## Status

[Feature development is frozen](references/specifications.md#scope) while Blood stabilizes. We maintain the existing behavior, fix bugs and keep up with Blood releases. BHB is experimental and unsuitable for production.

Review scripts and includes before trusting them, including changes written by an agent. BHB reports ordinary script errors to the host. A Blood trap can end the host process. See the [security policy](.github/SECURITY.md) and [known gaps in Blood's memory checks](references/blood.md#risks-accepted-by-choosing-blood).

BHB uses .bhb files and accepts <?php tags, familiar syntax and many of PHP's function names. It escapes HTML by default, stops on mistakes PHP only warns about, and names its functions consistently. Existing PHP applications won't run as they are. BHB checks syntax, calls and literal includes before running any code. Some errors depend on values known only at runtime. For example, adding two variables fails if both hold arrays. A failure discards buffered output but leaves earlier file writes and committed database changes in place.

Command-line scripts can read files in the data folder but can't receive arguments or read standard input. The web server has no sessions, logins or CSRF protection yet.

## Build

You don't need Blood installed. The setup script downloads the version BHB uses. You need curl, git and a supported compiler. Use Apple Clang 17 or later on Apple Silicon, Clang 18 or later on Linux arm64, or Clang 16 or later on Linux x86-64. BHB is developed on macOS and has also been tested on Linux x86-64.

```sh
bin/setup --source
BHB_UPGRADE=1 bin/blood pkg fetch
bin/blood build --release -o build/bhb
build/bhb run bench/hello.bhb
```

If you already have the previous release in vendor/blood, update its clean source checkout before running those steps.

~~~sh
git -C vendor/blood.git fetch --depth=1 --no-tags https://github.com/anomalyco/blood refs/tags/v0.0.30:refs/tags/v0.0.30
git -C vendor/blood switch --detach v0.0.30
~~~

The setup script downloads the pinned Blood compiler, checks its SHA-256 and builds BHB with it. Everything stays inside the project, except for a cache in ~/.cache/bhb. Set BHB_CACHE_DIR to move it to another folder outside the checkout. The tests and benchmarks also use uv's cache and the system's temporary folder, which UV_CACHE_DIR and TMPDIR move. The details are in [references/implementations.md](references/implementations.md).

## Use BHB

```sh
build/bhb run FILE
build/bhb serve DIRECTORY
```

run renders one template to standard output. serve starts a web server for development on http://127.0.0.1:8080, where / and /dir/ use index.bhb. Save a change and reload the page to see it. Use --port N to choose another port, and Ctrl-C to stop.

Both development servers accept only localhost and 127.0.0.1 in the Host header, with an optional port. Websites can still send requests to local servers. Use disposable data and stop the servers when you finish.

Ordinary files in the served directory are sent to the browser as they are. BHB blocks common script backups such as index.bhb~ and index.bhb.bak. Keep all backups outside the served directory. Keep private files in the data directory, which is never served. It is the folder named data inside the application, unless --data DIR says otherwise.

A page can mix code and HTML. The short output tag escapes the name in this example.

```php
<?php $name = "Ana <admin>"; $total = 3 * 1.25; ?>
<p>Hello, <?= $name ?>. You owe <?= $total ?>.</p>
```

```html
<p>Hello, Ana &lt;admin&gt;. You owe 3.75.</p>
```

Create the data directory before using files or SQLite. Databases go in its sqlite folder, which BHB creates on first use, so sqlite:app.db below means data/sqlite/app.db. bhb serve keeps connections open between requests. Stop the server before replacing or repairing a database file. Damage to a file can go unnoticed until the server restarts.

This page creates a table on first use and lists the latest notes.

~~~php
<?php
$db = new PDO('sqlite:app.db');
$db->prepare('CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, title TEXT NOT NULL)')->execute();
$notes = $db->prepare('SELECT title FROM notes ORDER BY id DESC LIMIT ?');
$notes->execute([20]);
foreach ($notes->fetchAll(PDO::FETCH_ASSOC) as $note): ?>
<p><?= $note['title'] ?></p>
<?php endforeach; ?>
~~~

A database error throws a PDOException, which ends the request unless the script catches it. A transaction left open rolls back.

## Try Bloodbook

The [Bloodbook reference host](examples/bloodbook/README.md) is a Blood application with two editable BHB functions. Follow its walkthrough to change the search order without restarting, then preview and apply a contact edit. The host owns SQLite. Neither rule sees a database connection.

### Standalone pages

The original BHB and PHP contact directories in bench/crud/bhb and bench/crud/php are the [comparison apps](references/benchmarks.md#bloodbook-and-sqlite). They serve HTML and JSON with search, sorting, pagination and notes. From the project root, after building BHB, create the sample data once and start the BHB app.

~~~sh
uv run bench/crud.py --seed bench/crud/data --rows 150
build/bhb serve bench/crud/bhb --data bench/crud/data
~~~

Open http://127.0.0.1:8080/ or http://127.0.0.1:8080/api/. Try adding a contact and a note, editing the contact and deleting it. The seed command creates the tables and indexes outside the request path and refuses to overwrite an existing database. To try the PHP version on the same data, stop BHB and run the following command.

~~~sh
php -S 127.0.0.1:8080 -t bench/crud/php
~~~

These are local demos without authentication. Serve only the selected app folder. Its sibling data directory stays outside the web root.

Try searching for Ana, sorting by company and clicking **View JSON**. The [directory](bench/crud/bhb/index.bhb) and [JSON endpoint](bench/crud/bhb/api/index.bhb) share [one file](bench/crud/bhb/parts/list.bhb) that interprets the filters and queries SQLite.

The embedded version separates those decisions from HTTP and SQL. You can test [the search rule](examples/bloodbook/rules/search.bhb) on its own with the example host.

~~~sh
build/bhb-host call examples/bloodbook/rules/search.bhb search_plan '[{"q":" Ana ","page":"02"}]'
~~~

The returned value is {"term":"Ana","sort":"name","page":2}.

## Limited access

For standalone scripts and pages, bhb run and bhb serve provide the following access. [Embedded calls](#how-blood-fits-in) have separate permissions.

- Files and databases stay inside one data folder, which you choose with --data.
- Includes load only .bhb files from the application's own folder, and never from the data folder.
- Data paths must be relative and cannot contain parent segments or symbolic links.
- File functions cannot reach the database folder. Scripts can still read and change records through PDO.
- There are no functions for network access, for running other programs or for reading environment variables.
- SQL must be written in the script itself. Values from a form or a file are passed separately.
- Every script has limits on steps and memory. On the web server, each request also runs in a process of its own with a time limit. A single large database query can still use more memory than the limit.

For example, this script tries to read a file outside its data folder.

```php
<?php echo file_get_contents('../customers.csv');
```

```
page.bhb:1: path-outside-data-directory: refused '../customers.csv', use a relative path without links in the allowed folders: /srv/app/data (read/write)
```

## Performance

A command-line run pays for startup and preparation each time. A host can prepare a file once and call it repeatedly with fresh state. Try [the timeline rule](bench/periods.bhb).

~~~sh
build/bhb bench bench/periods.bhb --iterations 100000
~~~

This times the rule and JSON encoding after preparation and one warmup. It leaves out process startup, file loading and writing to stdout. See the [measurements](references/benchmarks.md) for timings and memory use, including [the cost of embedding](references/benchmarks.md#embedding), and the [benchmark history](references/benchmark-history.md) for earlier web server experiments.

## Test

For routine interpreter changes, rebuild first and run the Blood and BHB tests. The Python tests use [uv](https://docs.astral.sh/uv/). Server checks use lsof and pgrep and start temporary servers on loopback. The embedding cases need the example host.

~~~sh
bin/blood build --release -o build/bhb
bin/blood build --release bhb_host.main -o build/bhb-host
bin/blood test
uv run tests/run.py
~~~

For the embedding examples, also build and run the timeline and Bloodbook hosts. The Bloodbook check uses a temporary database and exercises live edits, conflicts and recovery.

~~~sh
bin/blood build --release timeline_host.main -o build/timeline-host
build/timeline-host
bin/blood build --release bloodbook_host.main -o build/bloodbook-host
uv run tests/bloodbook_host.py
~~~

Choose additional checks for the area you changed. The [Blood upgrade procedure](references/implementations.md#procedure-for-one-upgrade) runs the full set.

### Database and CRUD

The default suite tests PDO locally. Run the same PDO cases over HTTP, check database process isolation, recovery and shutdown, and compare Bloodbook with its PHP reference app. Bloodbook needs PHP CLI with PDO SQLite.

~~~sh
uv run tests/run.py --pdo-http
uv run tests/database_processes.py
uv run bench/crud.py --verify
~~~

### Language and file access

Compare shared behavior with PHP 8.3 or later. HTTP comparisons use php-cgi on the PHP side. The generator compares random programs under two collection settings. The mutation test checks that malformed programs cannot crash BHB. The file test swaps directories for links during reads and writes.

~~~sh
uv run tests/run.py --target php
uv run tests/generate.py --seed 1 --count 1000
uv run tests/mutate.py --seconds 30
uv run tests/file_access.py
~~~

### Performance checks

On Blood upgrades, also run uv run bench/invocation.py. Reserve [HTTP load and SQLite measurements](references/benchmarks.md#bloodbook-and-sqlite) for specific investigations.

## Where things are

- references/specifications.md: purpose, broad decisions, scope and open questions
- references/implementations.md: technical design, including the process for keeping up with Blood
- references/tests.yaml defines expected behavior and marks the cases we also check against PHP
- [The embedding decisions](references/implementations.md#why-embed-bhb) and [agent trials](bench/trials/README.md) explain the scope we chose
- [references/benchmarks.md](references/benchmarks.md) covers cold start, prepared calls, memory use and the archived comparisons
- references/blood.md: what we know about Blood, why BHB starts from a value-only subset of PHP, and the risks that come with the choice
- src/: the bhb package, with the interpreter and the experimental embedding interface in src/embed.blood
- cli/: the bhb.cli package at the project root, with the command line, the local HTTP server and its database processes
- examples/: Blood programs that embed BHB, including the bhb-host tool
- skills/: the BHB writing skill and the embedding skill
- tests/: the test runner, the list of cases that pass today, and BHB's canonical names defined in PHP for the oracle
- bench/ contains the invocation workloads, the embedding comparison, both Bloodbook applications and standalone bsqlite experiments
- bin/blood: the only way this project runs Blood; it checks the version pinned in toolchain.yaml and keeps Blood offline

## Contributing

BHB accepts issues but not pull requests. Please report bugs and differences from PHP with the issue templates, and read [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md) first. Report vulnerabilities privately, as described in [.github/SECURITY.md](.github/SECURITY.md).

## License

MIT, see LICENSE.


<img width="1200" height="900" alt="bhb_portraits" src="https://github.com/user-attachments/assets/697fb8b8-ab29-41e1-9709-2a8efcac1eb2" />
