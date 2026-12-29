<img width="1200" height="900" alt="bhb_banner" src="https://github.com/user-attachments/assets/7cc603f1-de6e-4661-adce-7672ac4b3d0b" />


In its current scope, BHB is a small PHP-inspired templating language for server-rendered CRUD web applications, implemented in [Blood](https://github.com/anomalyco/blood) instead of C. BHB is not PHP and does not yet run PHP files. It escapes HTML by default, stops on mistakes PHP only warns about, and gives functions consistent names.

```php
<?php $name = "Ana <admin>"; $total = 3 * 1.25; ?>
<p>Hello, <?= $name ?>. You owe <?= $total ?>.</p>
```

```html
<p>Hello, Ana &lt;admin&gt;. You owe 3.75.</p>
```

## Status

This is an early experiment, not ready for real applications. It can now render bench/table.bhb, including all 1,000 rows and 4,000 escaped values.

- Template text, <?php ... ?> and <?bhb ... ?> code islands, escaped <?= ... ?> output, raw echo and comments
- Variables, arithmetic, concatenation, comparisons, logical operators, ternaries, null coalescing and interpolation of variables and array elements
- Lists and ordered maps, nested reads and writes, append, unset, isset and empty
- if, elseif, else, while, for, foreach by value, break, continue, alternative template syntax and match
- Byte string functions, HTML escaping, URL encoding, number formatting, array functions and JSON encoding and parsing, with the PHP aliases and argument orders listed in references/specifications.md
- Literal include, require and their once variants, bare return and exit without an argument
- A local HTTP server with a fresh process for each template request, query and form fields, request_body, header and http_response_code
- SQLite through PDO with prepared statements, bound parameters, associative rows and transactions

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

User-defined functions, exceptions, file and date functions are still planned. Unsupported code is refused during parsing.

Blood is very young and changes constantly, so BHB keeps a small first-version scope and adds nothing beyond it until Blood becomes more predictable. Blood's memory-safety checks also have known holes, described in references/blood.md. Do not run templates you do not trust.

## Build

You need macOS on Apple Silicon, or Linux on x86-64 or arm64, with Clang 16 or later (Xcode's command line tools are enough on macOS), curl and git. BHB has only been built and tested on macOS so far.

```sh
bin/setup --source
BHB_UPGRADE=1 bin/blood pkg fetch
bin/blood build --release -o build/bhb
build/bhb run bench/hello.bhb
```

bin/setup --source downloads the pinned Blood compiler, checks its SHA-256 and fetches the matching repository under vendor/. The initial package fetch uses that local clone and the committed package.lock. Blood requires offline mode to be lifted to populate an empty cache. Subsequent builds and tests use bin/blood offline. Blood's caches go to ~/.cache/bhb.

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
- references/blood.md: what we know about Blood, why BHB starts from a value-only subset of PHP, and the risks that come with the choice
- src/: the interpreter, CLI and local HTTP server
- tests/: the test runner, the list of cases that pass today, and BHB's canonical names defined in PHP for the oracle
- bench/: the two benchmarks where BHB aims to beat PHP (cold start, escaped template rendering)
- bin/blood: the only way this project runs Blood; it checks the version pinned in toolchain.yaml and keeps Blood offline

## License

MIT, see LICENSE.


<img width="1200" height="900" alt="bhb_portraits" src="https://github.com/user-attachments/assets/697fb8b8-ab29-41e1-9709-2a8efcac1eb2" />
