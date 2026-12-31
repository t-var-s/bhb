<img width="1200" height="900" alt="bhb_banner" src="https://github.com/user-attachments/assets/7cc603f1-de6e-4661-adce-7672ac4b3d0b" />

# BHB

BHB is a small PHP-inspired scripting language written in [Blood](https://github.com/anomalyco/blood). **One file can answer a request.** Edit the file and the next request sees the change.

We're exploring how you or a coding agent could add a feature to a running Blood application without rebuilding it. Your application would supply the inputs, decide which operations the script can use and get back a result. The feature would keep working without the agent.

**There is no embedding API yet.** Today you can [build BHB](#build), run scripts from the command line and serve HTML or JSON backed by SQLite. Try [Bloodbook](#try-bloodbook), a working contact directory.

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

We want your Blood app to [call the file like a function](references/specifications.md#execution-model) and receive the array directly. The app would check permissions and ask SQLite for counts. JavaScript would draw the chart. To compare against the same period four weeks ago, you could change just the BHB file.

## How Blood fits in

Blood lets a function declare the services it needs. For a working example, follow the [evaluator](src/evaluator.blood) to the [database service](src/database_service.blood). The command line supplies a [local implementation](src/database.blood). The web server supplies one that [talks to a separate database process](src/remote_database.blood). Both run the same BHB scripts.

The timeline rule needs neither implementation. We'd like the host to be able to withhold database access entirely and tell you before execution if a script might try to use it. Blood checks the interpreter's dependencies. BHB would need to check the script's own calls, including those in other files.

The [exploration plan](references/plans/exploration.md) lays out how we'll compare this approach with writing the rule directly in Blood or JavaScript. New features wait until [Blood becomes more predictable](references/specifications.md#keeping-up-with-blood).

## Working with a coding agent

If you're asking an agent to write a .bhb file, point it to the [BHB writing skill](skills/bhb/SKILL.md) and give it sample input and the result you expect. The skill covers differences from PHP, [available functions](skills/bhb/references/functions.md) and how to check the result with BHB.

For work on the interpreter itself, [AGENTS.md](AGENTS.md) explains how to use the project's Blood compiler and test the change.

## Status

BHB is an early experiment and isn't ready for production. Use scripts you trust. Blood's memory-safety checks have [known gaps](references/blood.md#risks-accepted-by-choosing-blood).

BHB uses .bhb files and accepts <?php tags, familiar syntax and many of PHP's function names. It escapes HTML by default, stops on mistakes PHP only warns about, and names its functions consistently. Existing PHP applications won't run as they are. Unsupported code is refused during parsing.

Command-line scripts can read files in the data folder but can't receive arguments or read standard input. The web server has no sessions, logins or CSRF protection yet.

## Build

You don't need Blood installed. The setup script downloads the version BHB uses. You need macOS on Apple Silicon, or Linux on x86-64 or arm64, with Clang 16 or later (Xcode's command line tools are enough on macOS), curl and git. BHB is developed on macOS, and every test suite also passes on Linux x86-64.

```sh
bin/setup --source
BHB_UPGRADE=1 bin/blood pkg fetch
bin/blood build --release -o build/bhb
build/bhb run bench/hello.bhb
```

This downloads the pinned Blood compiler, checks its SHA-256 and builds BHB with it. Everything stays inside the project, except for a cache in ~/.cache/bhb. Set BHB_CACHE_DIR to move it to another folder outside the checkout. The tests and benchmarks also use uv's cache and the system's temporary folder, which UV_CACHE_DIR and TMPDIR move. Where /tmp is a RAM disk, as on many Linux systems, benchmark databases there pay nothing for disk flushes. The details are in [references/implementations.md](references/implementations.md).

## Use BHB

```sh
build/bhb run FILE
build/bhb serve DIRECTORY
```

run renders one template to standard output. serve starts a web server for development on http://127.0.0.1:8080, where / and /dir/ use index.bhb. Save a change and reload the page to see it. Use --port N to choose another port, and Ctrl-C to stop.

Ordinary files in the served directory are sent to the browser as they are, so only serve a directory meant for it. Keep private files in the data directory, which is never served. It is the folder named data inside the application, unless --data DIR says otherwise.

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

Bloodbook is a small contact directory with search, sorting, pagination, a JSON list and notes on each contact. The two versions live in bench/crud/bhb and bench/crud/php. From the project root, after building BHB, create the sample data once and start the app.

~~~sh
uv run bench/crud.py --seed bench/crud/data --rows 150
build/bhb serve bench/crud/bhb --data bench/crud/data
~~~

Open http://127.0.0.1:8080/ or http://127.0.0.1:8080/api/. Try adding a contact and a note, editing the contact and deleting it. The seed command creates the tables and indexes outside the request path and refuses to overwrite an existing database. To try the PHP version on the same data, stop BHB and run the following command.

~~~sh
php -d opcache.enable_cli=1 -S 127.0.0.1:8080 -t bench/crud/php
~~~

These are local demos without authentication. Serve only the selected app folder. Its sibling data directory stays outside the web root.

Try searching for Ana, sorting by company and clicking **View JSON**. The [directory](bench/crud/bhb/index.bhb) and [JSON endpoint](bench/crud/bhb/api/index.bhb) share [one file](bench/crud/bhb/parts/list.bhb) that interprets the filters and queries SQLite.

We [tried separating the search rule](references/plans/exploration.md#start-with-bloodbook) in a copy of Bloodbook. One BHB function could choose the search term, sort order and page without seeing the address book. The next question is whether a Blood application could call just that function and keep control of which rows the caller may see. The existing BHB and PHP apps give us [working results to compare against](references/benchmarks.md#3-bloodbook-over-http).

## Limited access

A PHP script can normally open any file its user can, connect to other computers and start other programs. A BHB script starts with much less.

- Files and databases stay inside one data folder, which you choose with --data.
- Includes load only .bhb files from the application's own folder, and never from the data folder.
- Absolute paths, parent folders and symbolic links are refused, and the error names the folder that is allowed.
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

- BHB starts in about 1 ms, 20 to 30 times as fast as PHP, so short scripts finish quickly.
- It renders HTML about as fast as PHP with OPcache.
- Once running, PHP is faster. It is quicker at long loops and calculations, and its web server answers two to four times as many requests, whether they read or write a database. Where each commit waits for the disk, as on the Linux test machine, both write at about the same rate one at a time. BHB starts a fresh process for every web request, which keeps requests isolated from each other.
- Keeping database connections open between requests made Bloodbook writes about five times faster on the Mac with eight clients. Concurrent writers still have to wait for each other.

Every result and its conditions are in [references/benchmarks.md](references/benchmarks.md).

## Test

The tests need [uv](https://docs.astral.sh/uv/), lsof and pgrep. Server cases start and stop BHB on a free loopback port. The first two commands check the same PDO cases through bhb run and bhb serve. The third checks the expectations against PHP itself and needs PHP 8.3 or later with php-cgi. A case whose output needs a newer PHP is skipped, with the reason.

```sh
uv run tests/run.py
uv run tests/run.py --pdo-http
uv run tests/run.py --target php
bin/blood test
uv run tests/database_processes.py
uv run tests/generate.py --seed 1 --count 1000
uv run tests/mutate.py --seconds 30
uv run tests/file_access.py
```

database_processes.py checks isolation, recovery and shutdown of the database processes bhb serve keeps. generate.py writes random programs with calls, loops and exceptions and compares BHB with PHP. mutate.py damages programs and checks that BHB never crashes. file_access.py swaps folders for links while scripts read and write, and checks that nothing outside the data folder is touched.

## Where things are

- references/specifications.md: purpose, broad decisions, scope and open questions
- references/implementations.md: technical design, including the process for keeping up with Blood
- references/tests.yaml: verifiable expectations; cases marked oracle: php must give the same output under the official php command
- references/plans/exploration.md: what comes next, in order, with the open choices
- references/benchmarks.md: every performance measurement against PHP, with its conditions
- references/blood.md: what we know about Blood, why BHB starts from a value-only subset of PHP, and the risks that come with the choice
- src/: the interpreter, CLI and local HTTP server
- tests/: the test runner, the list of cases that pass today, and BHB's canonical names defined in PHP for the oracle
- bench/: cold start, escaped template rendering, the Bloodbook server comparison, bsqlite without BHB in bench/sqlite and bhb cgi behind Apache in bench/apache.py
- bin/blood: the only way this project runs Blood; it checks the version pinned in toolchain.yaml and keeps Blood offline

## Contributing

BHB accepts issues but not pull requests. Please report bugs and differences from PHP with the issue templates, and read [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md) first. Report vulnerabilities privately, as described in [.github/SECURITY.md](.github/SECURITY.md).

## License

MIT, see LICENSE.


<img width="1200" height="900" alt="bhb_portraits" src="https://github.com/user-attachments/assets/697fb8b8-ab29-41e1-9709-2a8efcac1eb2" />
