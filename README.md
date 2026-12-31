<img width="1200" height="900" alt="bhb_banner" src="https://github.com/user-attachments/assets/7cc603f1-de6e-4661-adce-7672ac4b3d0b" />


BHB is a small PHP-inspired language written in [Blood](https://github.com/anomalyco/blood). You can run a script from the command line or drop a file into a folder and serve a page backed by SQLite.

BHB uses .bhb files and accepts <?php tags, familiar syntax and many of PHP's function names. It escapes HTML by default, stops on mistakes PHP only warns about, and names its functions consistently. Existing PHP applications won't run as they are.

```php
<?php $name = "Ana <admin>"; $total = 3 * 1.25; ?>
<p>Hello, <?= $name ?>. You owe <?= $total ?>.</p>
```

```html
<p>Hello, Ana &lt;admin&gt;. You owe 3.75.</p>
```

## Performance

- BHB starts in about 1 ms, 20 to 30 times as fast as PHP, so short scripts finish quickly.
- It renders HTML about as fast as PHP with OPcache.
- Once running, PHP is faster. It is quicker at long loops and calculations, and its web server answers two to four times as many requests, whether they read or write a database. Where each commit waits for the disk, as on the Linux test machine, both write at about the same rate one at a time. BHB starts a fresh process for every web request, which keeps requests isolated from each other.
- BHB's web server keeps database connections open between requests, so writes cost about as much as reads.

Every result and its conditions are in [references/benchmarks.md](references/benchmarks.md).

## Limited access

A PHP script can normally open any file its user can, connect to other computers and start other programs. A BHB script starts with much less.

- Files and databases stay inside one data folder, which you choose with --data.
- Includes load only .bhb files from the application's own folder, and never from the data folder.
- Absolute paths, parent folders and symbolic links are refused, and the error names the folder that is allowed.
- Databases live in their own folder inside the data folder, which file functions cannot reach. A script cannot change, delete or plant a database, not even by mistake.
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

This protects against mistakes. It is not yet a safe way to run code you do not trust, because Blood's memory-safety checks have [known gaps](references/blood.md#risks-accepted-by-choosing-blood).

## Status

BHB is an early experiment and isn't ready for production. The first version runs [Bloodbook](#try-bloodbook), a contact directory with search, sorting, pages, notes and a JSON list. There are no sessions, logins or CSRF protection yet. Command-line scripts can read files in the data folder but can't receive arguments or read standard input. Unsupported code is refused during parsing.

## What we're exploring

Could a Blood application give a BHB template just the data it needs? An invoicing app could supply a customer and a list of purchases. Someone could edit the invoice template without rebuilding the app, and the template could render the invoice without access to files, the database or the clock.

We also want to see how much BHB can tell you about the access a script might request before you run it. For a command-line script that imports a CSV file into SQLite, could you see which files it might read and which databases it might change? How much time and memory could you save by letting Blood parse the file in batches?

These are [experiments we want to try](references/plans/exploration.md). BHB will keep supporting web applications like Bloodbook. New features wait until [Blood becomes more predictable](references/specifications.md#keeping-up-with-blood).


## Build

You need macOS on Apple Silicon, or Linux on x86-64 or arm64, with Clang 16 or later (Xcode's command line tools are enough on macOS), curl and git. BHB is developed on macOS, and every test suite also passes on Linux x86-64.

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

To compare the speed of both versions, see [references/benchmarks.md](references/benchmarks.md), under Bloodbook over HTTP.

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

- references/specifications.md: purpose, decisions, scope and open questions (owned by the project owner)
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
