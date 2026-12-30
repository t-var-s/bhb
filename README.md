<img width="1200" height="900" alt="bhb_banner" src="https://github.com/user-attachments/assets/7cc603f1-de6e-4661-adce-7672ac4b3d0b" />


BHB is a small PHP-inspired language whose scripts can only reach the folders you choose. It is implemented in [Blood](https://github.com/anomalyco/blood) instead of C, and comes as one program with a web server and SQLite built in. Today it runs server-rendered CRUD applications. Command-line scripts are the likely next direction.

BHB is not PHP and does not yet run PHP files. It escapes HTML by default, stops on mistakes PHP only warns about, and gives functions consistent names.

```php
<?php $name = "Ana <admin>"; $total = 3 * 1.25; ?>
<p>Hello, <?= $name ?>. You owe <?= $total ?>.</p>
```

```html
<p>Hello, Ana &lt;admin&gt;. You owe 3.75.</p>
```

## Limited access

A PHP script can normally open any file its user can, connect to other computers and start other programs. A BHB script starts with much less.

- Databases stay inside one data folder, which you choose with --data.
- Includes load only .bhb files from the application's own folder, and never from the data folder.
- Absolute paths, parent folders and symbolic links that would lead elsewhere are refused.
- There are no functions for network access, for running other programs or for reading environment variables.
- SQL must be written in the script itself. Values from a form or a file are passed separately.
- Every script has limits on steps and memory. On the web server, each request also runs in a process of its own with a time limit. A single large database query can still use more memory than the limit.

For example, this script tries to open a database outside its data folder.

```php
<?php $db = new PDO('sqlite:../customers.db'); $db->prepare('SELECT 1')->execute();
```

```
page.bhb:1: path-outside-data-directory: use a relative SQLite name inside the data directory without links or URI options
```

General file functions are not built yet. They will follow the same rule.

This protects against mistakes. It is not yet a safe way to run code you do not trust, because Blood's memory-safety checks have known holes, described in references/blood.md.

## Status

This is an early experiment, not ready for real applications. It can already run a small CRUD application: [Bloodbook](#try-bloodbook), a contact directory with search, sorting, pages, notes and a JSON list, served by BHB's own web server and stored in SQLite. There are no sessions, logins or CSRF protection yet.

- Template text, <?php ... ?> and <?bhb ... ?> code islands, escaped <?= ... ?> output, raw echo and comments
- Variables, arithmetic, concatenation, comparisons, logical operators, ternaries, null coalescing and interpolation of variables and array elements
- Lists and ordered maps, nested reads and writes, append, unset, isset and empty
- if, elseif, else, while, for, foreach by value, break, continue, alternative template syntax and match
- Byte string functions, HTML escaping, URL encoding, number formatting, array functions and JSON encoding and parsing, with the PHP aliases and argument orders listed in references/specifications.md
- Literal include, require and their once variants, bare return and exit without an argument
- A local HTTP server with a fresh process for each template request, query and form fields, request_body, header and http_response_code
- SQLite through PDO with prepared statements, bound parameters, associative rows and transactions

Unsupported code is refused during parsing. What comes next is planned in [references/plans/exploration.md](references/plans/exploration.md).

Blood is very young and changes constantly, so BHB keeps a small first-version scope and adds nothing beyond it until Blood becomes more predictable.

## Performance

Measured on an Apple M4 with macOS and on a slower Linux machine, against PHP 8.5 and 8.6:

- BHB starts in about 1 ms, 20 to 30 times as fast as PHP.
- It renders a template with every value escaped slightly faster than PHP with OPcache.
- PHP's built-in server is faster on every Bloodbook page, about 5 times on most of them, largely because BHB starts a fresh process for every request. Database writes are far slower in BHB, and Blood's SQLite is still changing quickly.

The conditions, every result and the losses are in [references/benchmarks.md](references/benchmarks.md).

## Build

You need macOS on Apple Silicon, or Linux on x86-64 or arm64, with Clang 16 or later (Xcode's command line tools are enough on macOS), curl and git. BHB has been built and tested on macOS on Apple Silicon and on Ubuntu 26.04 on x86-64 with Clang 21.

```sh
bin/setup --source
BHB_UPGRADE=1 bin/blood pkg fetch
bin/blood build --release -o build/bhb
build/bhb run bench/hello.bhb
```

bin/setup --source downloads the pinned Blood compiler, checks its SHA-256 and fetches the matching repository under vendor/. The initial package fetch uses that local clone and the committed package.lock. Blood requires offline mode to be lifted to populate an empty cache. Subsequent builds and tests use bin/blood offline. Blood's caches go to ~/.cache/bhb, or to the folder named by BHB_CACHE_DIR when the home folder has little space. It must be outside the checkout.

## Use BHB

Run a template with build/bhb run FILE. To measure rendering with one parse and fresh request state each time, use build/bhb bench bench/table.bhb --iterations 300.

Run build/bhb serve DIRECTORY to listen on http://127.0.0.1:8080. Use --port 0 to pick a free port, or --port N to choose one. The server prints the URL on standard error. Requests to / and /dir/ use index.bhb. Save a change and reload the page to see it. Use Ctrl-C to stop the server.

Only serve a directory meant for the browser. The server makes ordinary files available as static content. Keep private files in the data directory, which defaults to data under the application directory. Both run and serve accept --data DIR. Under run, the application directory is the folder of the entry file. Includes resolve relative to the file containing the statement. BHB parses every referenced .bhb file before rendering and rejects symlinks, paths outside the application and files in the data directory.

Create the data directory before using SQLite. The database name is relative to that directory. Write the SQL in the template and pass values separately to execute. For example, this page creates a table on first use and lists the latest notes.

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

A write or explicit transaction switches an existing rollback-journal database to WAL. Use a private local data directory. Database errors end the request. A transaction left open rolls back.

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

### Compare the servers

The benchmark needs uv, ApacheBench (ab), ps and PHP with PDO SQLite, OPcache and CLI server worker support. It uses Python's standard library. The default run starts three loopback servers against separate temporary databases of 10,000 contacts each, verifies the pages and writes, then runs three interleaved rounds per scenario. It does not touch the demo database.

~~~sh
uv run bench/crud.py --verify
uv run bench/crud.py
uv run bench/crud.py --repeat 5 --scale 3
~~~

The last command increases the number of rounds and triples the requests per round. The workload, results and limitations are in references/benchmarks.md.

## Test

The tests need [uv](https://docs.astral.sh/uv/), lsof and pgrep. Server cases start and stop BHB on a free loopback port. The second command also needs PHP 8.3 or later with php-cgi: it checks the expectations themselves against the official PHP.

```sh
uv run tests/run.py
uv run tests/run.py --target php
bin/blood test
```

## Where things are

- references/specifications.md: purpose, decisions, scope and open questions (owned by the project owner)
- references/implementations.md: technical design, including the process for keeping up with Blood
- references/tests.yaml: verifiable expectations; cases marked oracle: php must give the same output under the official php command
- references/plans/exploration.md: what comes next, in order, with the open choices
- references/benchmarks.md: every performance measurement against PHP, with its conditions
- references/blood.md: what we know about Blood, why BHB starts from a value-only subset of PHP, and the risks that come with the choice
- src/: the interpreter, CLI and local HTTP server
- tests/: the test runner, the list of cases that pass today, and BHB's canonical names defined in PHP for the oracle
- bench/: cold start, escaped template rendering and the Bloodbook server comparison
- bin/blood: the only way this project runs Blood; it checks the version pinned in toolchain.yaml and keeps Blood offline

## License

MIT, see LICENSE.


<img width="1200" height="900" alt="bhb_portraits" src="https://github.com/user-attachments/assets/697fb8b8-ab29-41e1-9709-2a8efcac1eb2" />
