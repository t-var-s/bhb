# What comes next

Work in progress. This file orders the work that follows the first version. Scope and decisions stay in specifications.md. As each part is proven, its technical decisions move to implementations.md and its expectations to tests.yaml. The file goes away when nothing in it is left to do.

## Where things stand

- The first version is complete: templates, arrays, control flow, functions, exceptions, includes, JSON, files in the data directory, dates, the basic helpers, the local web server and SQLite through PDO. Every case in tests.yaml that is not deferred passes.
- Bloodbook uses functions for its queries and validation and shows a useful message for a duplicate note or a database error.
- bhb cgi exists as an experiment and has been compared with php-cgi and php-fpm behind Apache on the Mac.
- Databases live in data/sqlite, which only PDO can reach.
- Until Blood is predictable, work is limited to bug fixes, security fixes, Blood upgrades and measurements. Parts 1 and 2 fit that. Parts 3 and 4 need a decision from the owner first.

## 1. Database performance

SQLite stays in scope alongside the lean towards command-line scripts, because of the write problem found on Linux. BHB does not optimise much around bsqlite while Blood is still working on it, which it is, heavily: blood.md has the pace. Measuring and reporting to Blood comes before working around it in BHB.

### What is known

The figures are in benchmarks.md, under Bloodbook over HTTP and bsqlite without BHB.

- Most of the cost of opening for writing is bsqlite's writer admission. Every open_rw walks each B-tree page and the free list before the first statement, at about 1.6 ms per MB on the Mac and 2 ms per MB on Linux. On Linux, Bloodbook's database of 10,000 contacts takes about 9 ms to open, against 0.7 ms in SQLite, while the commit costs the same in both. open_rw_trusted skips the walk and opens in about 0.5 ms at any size. Milestone 4's figure, 0.82 ms for a file of 516 KB, fits the same rate. This explains why a database a third larger cut concurrent inserts from about 280 to 190 per second.
- The walk is also why concurrent writes stop growing on Linux. With eight processes, bsqlite alone gives about 80 inserts per second with open_rw, 377 with open_rw_trusted and 352 for SQLite. How the walk makes writers queue is not explained. A writer that keeps its connection is not delayed while another process loops on open_rw. The earlier suspicions, the writers' sleeping backoff and BHB's busy timeout, are not needed to explain it.
- Closing is expensive because each request is the last one using the database. The last connection copies the write-ahead log back and removes it, as SQLite does. With open_rw_trusted, one Linux writer still gets about 104 inserts per second against SQLite's 200. Per insert, bsqlite spends 4.9 ms in disk flushes against 3.3 ms, because it syncs the folder after removing the log and uses fsync where SQLite uses fdatasync. The rest of the gap is about 1.5 ms more computation per insert, not traced yet.
- The engine is slower at scanning: 1.4 times SQLite's time on the Bloodbook search and twice on a full scan. It does not use an index to avoid sorting or to answer a count. This is reported to Blood, with the links in benchmarks.md.
- v0.0.28 behaves like v0.0.26 in all of this.
- The cost of the walk is documented by bsqlite and already reported to Blood for its command-line tool, in https://github.com/anomalyco/blood/issues/1204. A comment with BHB's figures is drafted in issues/, which git ignores, and the owner decides whether to post it.
- Readers never run the walk. Only writers do, so a damaged or planted file already reaches bsqlite unchecked whenever it is only read.

### Done: a folder only PDO can reach

Databases now live in data/sqlite. PDO opens names only there and creates the folder on first use, and file functions cannot reach it under any spelling. The mechanics are in implementations.md, under Database folder, and the cases in tests.yaml under files.database_folder and sqlite.database_folder_created.

It replaced two holes in the earlier protection, which sniffed for the SQLite header and guarded companion files only beside an existing database:

- A request could plant a database. file_put_contents created a new file with any bytes, and PDO opened it. A rule refusing the header in written data would have raced: a concurrent replacement empties the file, so an append checked against other contents could land at the start.
- A request could plant the files bsqlite reads beside a database before the database existed. A script wrote new.db-wal, and the first PDO use of new.db read it. On 2026-12-31 that open failed with "corrupt page, cell, or record", and without the planted file it created the database normally.

Outside data/sqlite, a SQLite header and names ending in -wal, -shm or -journal are now ordinary data. The header check, the name reservation and the companion checks were removed.

### Proposed for specifications.md

Drafted for the owner to apply.

- Under Files and folders, replace "Relative paths in file functions and in PDO's sqlite: name resolve against the data directory." with "Relative paths in file functions resolve against the data directory, and PDO's sqlite: names against its database folder."
- Under Files and folders, replace the bullet on file_put_contents and file_delete with "SQLite databases live in a folder of their own inside the data directory, named sqlite. PDO opens databases only there, and file functions cannot reach it. As a consequence, a script cannot change, delete or plant a database, or the files SQLite keeps beside one."
- Under SQLite, add "BHB creates the database folder on first use when the data directory exists."

### Next: reused request processes or trusted writers

The owner is open to giving up one process per request. Trusted writers and kept connections only help the web server: bhb run opens a database once per script either way.

- Trusted writers remove writer admission, about 2 ms of the 17.9 ms Bloodbook insert on the Mac. They would need a check of every database at server start, and damage appearing while the server runs would reach writers unchecked.
- Reused workers, as in php-fpm, keep each worker's connections and compiled files across requests, with a fresh BHB state per request. They remove the 1.4 ms start, the open and the 8.3 ms close. Each worker opens with the full check once, so nothing needs trusting. bsqlite alone did 1,500 to 3,700 inserts per second with kept connections on the Mac against about 200 when reopening. The list page might fall from 3.3 to about 1.2 ms, against 0.6 to 0.9 ms for php -S. These are estimates from separate experiments.
- What reuse gives up is isolation between requests. A request that exploits a hole in Blood's memory-safety checks could reach later requests' input and responses. A crash or timeout kills a worker holding open connections. Workers would need recycling after a number of requests and fresh hash keys per request. The specification's one process per request would change, though each request could still start from a fresh state.
- A separate process keeping one idle connection beside the requests, the earlier idea, keeps isolation but needs the most supervision for a partial gain, and reads do not get faster.
- Starting the next request's process before the request arrives could hide most of the 1.4 ms start when requests come one at a time, without raising maximum throughput. Reused workers would make it unnecessary.

Steps:

1. Prototype bhb serve with reused workers that keep their database connections and compiled files, recycled after a fixed number of requests, behind an option so the current mode stays the default.
2. Measure Bloodbook over HTTP on the Mac against the current mode and php -S. Development stays on the Mac for now.
3. The owner decides between reuse, trusted writers or neither. The figures move to benchmarks.md and the decision to specifications.md and implementations.md.

Relaxing SQLite's synchronous setting is not suggested. It can lose recent commits in a power failure, and on its own it leaves the cost of closing in place. bsqlite has no public option to skip the copy when closing.

### Safety gap

A single query can use memory beyond BHB's limit: one cross join reached about 221 MiB against a limit of 128 MiB. Nothing inside the process can interrupt it, so it runs until the server's 30-second deadline. For development this is acceptable. Production needs a limit from the operating system or from bsqlite.

## 2. The next occasion on Linux

Everything built since the SQLite milestone has only run on macOS.

- Build and run every suite listed in the README, including both fuzzers and tests/file_access.py, because the file functions depend on how each system opens files and refuses links.
- Check that the launcher for bhb cgi works. bench/apache.py is written for the Apache that ships with macOS and would need its module paths changed. php-fpm has been requested from the admin there. The Mac already answers the main question, so this comparison is optional.

## 3. Worth deciding soon, built later

- Sessions, cookies and CSRF protection. They are deferred, and they are what separates Bloodbook from an application more than one person can safely use. They also need a source of random tokens, which BHB does not have.
- What the comparison with php-fpm means for web pages. php-fpm answers most Bloodbook pages 8 to 14 times as fast behind the same Apache. BHB holds no memory between requests and starts a new process for each one. Reusing processes would remove the 1.4 ms start, but it goes against the decision that each request runs in a process of its own, and would not be enough to win: without the start, the Bloodbook list would take about 1.9 ms, against 0.6 to 0.9 ms for php -S. Suggested: keep one process per request and do not compete on speed for web pages.

## 4. Likely direction: command-line scripts

Command-line scripts are the likely direction once Blood is predictable and the owner admits new features, with safe limited access as what could make them attractive. CRUD stays supported and measured, even where it does not beat PHP. PHP serves CRUD pages clearly faster on both machines, while BHB starts about 20 times as fast. Cold start is BHB's clearest advantage, which points to BHB as a PHP-like language for command-line scripts.

### What a first measurement says

BHB starts in about 1 ms, faster than every other language measured except sh on Linux, and wins while a script is short. Once running, PHP is about 4 times as fast on a word count and about 17 times on arithmetic, so the two meet at a few hundred thousand loop rounds. The figures are in benchmarks.md, under Command-line scripts.

### What is missing for scripts

- Arguments, standard input, writing to standard error and choosing the exit status. Scripts can do none of these today. A #! first line is printed as text, so a script cannot be run directly by name.
- Output as it is produced. BHB holds everything back until the script ends, which suits web pages but not long scripts or pipes.
- Access to files outside the data directory. The specification confines scripts to it. A script tool would need folders granted on the command line, which keeps the idea of limited access. The check that decides every access already takes a list of folders, each with its own permissions, so the file functions would not change.
- Limits that fit longer work than a web request.
- Regular expressions, sprintf and sorting with a callback, which scripts use far more than web pages do.
- Running other programs, which many shell scripts exist to do and which goes against limited access.

### Next steps

- Write three real scripts, for example a CSV import into SQLite, a log summary and a JSON report, in BHB, PHP and Python. Compare them and note what BHB lacked.
- Static site builders: with Blood's packages growing fast, a builder is better written directly in Blood than in BHB. Blood v0.0.26 already ships md (Markdown to HTML), regex, yaml, toml, html and watch. A builder written in BHB could only beat a PHP one by calling such packages as built-ins, as PHP leans on C extensions, while PHP builders parse Markdown in PHP itself. The role left for BHB would be the template language inside a builder written in Blood: themes editable without compiling, in familiar syntax, unable to reach beyond their folders. That would make BHB a language other Blood programs embed, which is a separate direction, not yet chosen.
- Cold start on Linux: BHB 0.9 ms, PHP 19 ms. PHP does not start in a few milliseconds there, so the fast start remains an argument beside limited access.
- SQLite in a single program stays part of the case for scripts. A script that imports or updates data pays BHB's per-write cost, which is why part 1 still matters.
- Perl and sh already start about as fast as BHB. The case rests on PHP's syntax, SQLite in a single program and limited access, with the fast start as support.
- Decide how folders are granted, for example with options such as --read DIR and --write DIR, and what a script may reach when none is given.
- Limited access cannot be promised for untrusted scripts while Blood's memory-safety checks have known holes.
