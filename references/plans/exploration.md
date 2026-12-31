# What comes next

Work in progress. This file orders the work that follows the first version. Scope and decisions stay in specifications.md. As each part is proven, its technical decisions move to implementations.md and its expectations to tests.yaml. The file goes away when nothing in it is left to do.

## Where things stand

- The first version is complete: templates, arrays, control flow, functions, exceptions, includes, JSON, files in the data directory, dates, the basic helpers, the local web server and SQLite through PDO. Every case in tests.yaml that is not deferred passes, and every suite in the README passes on macOS and Linux.
- Bloodbook uses functions for its queries and validation and shows a useful message for a duplicate note or a database error.
- bhb cgi exists as an experiment and has been compared with php-cgi and php-fpm behind Apache on the Mac.
- Databases live in data/sqlite, which only PDO can reach. bhb serve keeps connections open in its own database processes. bhb run and bhb cgi open databases themselves.
- Until Blood is predictable, work is limited to bug fixes, security fixes, Blood upgrades and measurements. Parts 3 and 4 need a decision from the owner first.

## 1. Database performance

The owner made database processes the default for bhb serve and removed the old way of opening databases in each request. The owner also decided to leave reads as they are. Each request keeps its own interpreter process. The design is in implementations.md under Database processes and the measurements are in benchmarks.md under Bloodbook over HTTP and bsqlite without BHB.

### Next: database processes

- Follow-up, not blocking: repeated writer admission is reported in https://github.com/anomalyco/blood/issues/2393#issuecomment-8258910078. issues/bsqlite-refresh-admission.md explains why it became that comment and why the time writers spend asleep waiting for the lock waits for the next Blood release.
- If Blood leaves the backoff unchanged, the fallback is for the server to hand out write turns.
- On Linux, inserts still fall by about a quarter from two or four clients to eight while updates keep rising (benchmarks.md, Linux with database processes). Recheck after the next Blood release before choosing the fallback.

### Safety gap

One cross join reached about 221 MiB against BHB's limit of 128 MiB. The server can stop a runaway query by restarting its database process after the 24-second database deadline. Production still needs a memory limit from the operating system or bsqlite.

## 2. Optional on Linux

Every suite in the README passes on Linux, as recorded in implementations.md under Testing.

- Check that the launcher for bhb cgi works behind Apache. bench/apache.py is written for the Apache that ships with macOS and would need its module paths changed. php-fpm has been requested from the admin there. The Mac already answers the main question, so this comparison is optional.

## 3. Worth deciding soon, built later

- Sessions, cookies and CSRF protection. They are deferred, and they are what separates Bloodbook from an application more than one person can safely use. They also need a source of random tokens, which BHB does not have.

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
