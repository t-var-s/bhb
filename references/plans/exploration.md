# What comes next

Work in progress. This file orders the work that follows the first version. Scope and decisions stay in specifications.md. As each part is proven, its technical decisions move to implementations.md and its expectations to tests.yaml. The file goes away when nothing in it is left to do.

## Where things stand

- The first version is complete: templates, arrays, control flow, functions, exceptions, includes, JSON, files in the data directory, dates, the basic helpers, the local web server and SQLite through PDO. Every case in tests.yaml that is not deferred passes.
- Bloodbook uses functions for its queries and validation and shows a useful message for a duplicate note or a database error.
- bhb cgi exists as an experiment and has been compared with php-cgi and php-fpm behind Apache on the Mac.
- Until Blood is predictable, work is limited to bug fixes, security fixes, Blood upgrades and measurements. Parts 1 and 2 fit that. Parts 3 and 4 need a decision from the owner first.

## 1. Database performance

SQLite stays in scope alongside the lean towards command-line scripts, because of the write problem found on Linux. BHB does not optimise much around bsqlite while Blood is still working on it, which it is, heavily: blood.md has the pace. Measuring and reporting to Blood comes before working around it in BHB.

### What is known

The figures are in benchmarks.md, under Bloodbook over HTTP and bsqlite without BHB.

- An insert takes about 18 ms on the Mac, mostly opening the database for writing, starting the write-ahead log and copying it back when closing. Closing is expensive because each request is the last one using the database.
- Opening for writing costs more as the database grows. A new index that made Bloodbook's database a third larger cut concurrent inserts from about 280 to 190 per second.
- The engine is slower at scanning: 1.4 times SQLite's time on the Bloodbook search and twice on a full scan. It does not use an index to avoid sorting or to answer a count.
- v0.0.28 behaves like v0.0.26 in all of this.

### Next

1. On Linux, find out why concurrent writes wait. Inserts there peak at two at a time and get slower at four and eight, while the CPU stays half idle. The Mac does not reproduce it. On a checkout prepared with bin/setup --source, run uv run bench/sqlite/run.py. It downloads v0.0.28 and compares it with the pinned release and with SQLite. If bsqlite alone gets slower with a mostly idle CPU, report it to Blood with that program. If it does not, the cause is in BHB.
2. Report the scanning result to Blood. A draft is in issues/, which git ignores, and the owner posts issues.
3. Keep an idle read-only connection open beside the requests, in a separate process. This works around bsqlite rather than measuring it, so it waits until Blood's SQLite settles. An idle connection cut an insert from 17.9 to 5.1 ms in an earlier trial on macOS. On Linux it took single inserts only from 70 to 96 per second. The conditions it must meet are in implementations.md, under Keeping a database open between requests.
4. Start the next request's process before the request arrives. Each process would still serve one request, so isolation does not change. It could hide most of the 1.4 ms start when requests come one at a time. It will not raise the maximum throughput.

Relaxing SQLite's synchronous setting is not suggested. It can lose recent commits in a power failure, and on its own it leaves the cost of closing in place. bsqlite has no public option to skip the copy when closing.

### Safety gap

A single query can use memory beyond BHB's limit: one cross join reached about 221 MiB against a limit of 128 MiB. Nothing inside the process can interrupt it, so it runs until the server's 30-second deadline. For development this is acceptable. Production needs a limit from the operating system or from bsqlite.

## 2. The next occasion on Linux

Everything built since the SQLite milestone has only run on macOS.

- Build and run every suite listed in the README, including both fuzzers and tests/file_access.py, because the file functions depend on how each system opens files and refuses links.
- Run bench/sqlite/run.py, as described in part 1.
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
