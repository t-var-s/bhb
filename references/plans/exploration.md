# What comes next

Work in progress, started 2026-12-30. This file orders the work that follows the first CRUD application. Scope and decisions stay in specifications.md. As each part is proven, its technical decisions move to implementations.md and its expectations to tests.yaml. The file goes away when nothing in it is left to do.

## Where things stand

- Working: templates, arrays, control flow, includes, JSON, the local web server, SQLite through PDO, and Bloodbook, a CRUD application compared with PHP over HTTP.
- First-version scope still unbuilt: user-defined functions, exceptions, file functions, time and date.
- Measured on an Apple M4 and, since 2026-12-30, on a fanless four-core Linux machine reached over SSH. That machine is for disposable checks only, not development. Every test suite and the Bloodbook checks pass there. Its results are in benchmarks.md.

## Suggested order

1. User-defined functions and exceptions, designed together and built one after the other
2. File functions, time and date, which completes the first version
3. Database performance experiments
4. A comparison behind a web server, where php-fpm is the PHP setup that matters
5. Small helpers, which the owner added to the first version

Part 6 is the likely direction after these. It does not change their order, but limited file access shapes the design of part 2.

Parts 3 and 4 do not depend on the others and can move earlier. File functions come after exceptions because their failures must be catchable.

Decided by the owner on 2026-12-30: the first experiment of part 3 runs before part 1. It is small, and if it ends in a report to Blood, the fix will take time to arrive.

## 1. Functions and exceptions

Both change how the evaluator enters and leaves code, so the design of one constrains the other: an exception has to leave several function calls at once and run every finally block on the way out.

### Functions

- Scope already proposed: by-value parameters, default values and return values.
- Main risk: the memory collector runs at loop boundaries and assumes no unfinished expression is holding a value. A function containing a loop, called in the middle of an expression, breaks that. Each call needs its own registers, and the collector has to trace those of every suspended caller. The background is in implementations.md, under Program and request state.
- Recursion must stop with depth-limit and never crash the process. The limit has to be measured.
- Copying an array argument must stay cheap until the function changes it.

### Exceptions

- Scope already decided: built-in types only, with getMessage, getCode and getPrevious.
- Two ways of failing stay separate. Exceptions run catch and finally. Language errors and limits end the request and run neither.
- Every existing failure marked catchable in tests.yaml has to become the right exception type: type errors, division by zero, invalid JSON and database errors.
- An exception caught during a transaction leaves the transaction open until the script commits or rolls back, as in PHP. The end of the request still rolls back what is left.

### Decided by the owner on 2026-12-30

- Text keeps its "written in the source" mark when it passes through a user-defined function, as an argument or as a return value, so a helper such as find_all($db, $sql, $values) can exist. Built-in functions keep removing the mark.
- A call with too few or too many arguments is a language error that a script cannot catch. PHP throws for too few and silently ignores extra ones.

### Still to confirm

- Where can functions be declared? Suggested: only at the top level of a file, usable anywhere in that file, and available to other files once the include has run. Declarations inside if blocks or other functions are refused.
- How does a script tell a duplicate value from other database errors? PHP's getCode returns "23000" for every constraint failure. Suggested: return the same code as PHP, and keep the kind of constraint in the message.
- Not suggested: global, static variables, named arguments and variadic parameters. Each stays refused with a clear message.

### Done when

- The functions.*, errors.* and limits.deep_recursion_hits_depth_limit cases that are not deferred pass, along with arrays.passed_by_value, semantics.division_by_zero, semantics.unhandled_match, json.parse_throws_on_invalid_input and sqlite.foreign_keys_enforced. The case errors.unsupported_feature_refused_before_running also needs file functions.
- Generated programs mixing calls, loops, recursion, try and finally give the same output as PHP, including a build that collects memory at every opportunity.
- The table benchmark is not slower than today, about 0.46 ms per render.
- Bloodbook uses functions for its repeated queries and validation, and shows a useful message for a database error.

## 2. File functions, time and date

On 2026-12-30 the owner described safe limited access as something that can make BHB attractive, so the design of this part matters beyond the first version.

- file_get_contents, file_put_contents, file_exists and file_delete, confined to the data directory. The path checks already exist for databases and includes.
- Suggested: one check decides every file and database access, from a list of allowed folders that each permit reading or reading and writing. The first version has a single entry, the data directory. Command-line scripts could later be given more folders without changing how the functions work.
- An error for a refused path should name the path and the folders that are allowed.
- Writing is new. The open risks are symbolic links, and folders being replaced while a write is in progress.
- A script could overwrite its own open database file through file_put_contents. Suggested: refuse to write or delete a database the request has open, and its companion files. A database opened by another request needs a separate check.
- time and date, always in UTC, with the format letters in the specification.
- Done when the files.*, dates.* and names.unlink_alias_deletes cases pass.

## 3. Database performance

On 2026-12-30 the owner kept SQLite in scope alongside the lean towards command-line scripts, because of the write problem found on Linux. The owner also asked not to optimise much around bsqlite while Blood is still working on it. It is: pkg/bsqlite received 71 commits between 2026-12-28 and 2026-12-30, several of them cutting the cost of commits and WAL writes, and two Blood releases, v0.0.27 and v0.0.28, have come out since BHB's pin. Measuring and reporting to Blood comes before working around it in BHB.

### What the measurements say

Requests per second on Bloodbook, one at a time and then eight at a time. PHP is php -S with eight workers. The full results are in benchmarks.md.

- List of 50 contacts: BHB 308 and 1,544, PHP 1,099 and 5,182
- Search: BHB 144 and 758, PHP 225 and 1,207
- Insert: BHB 55 and 277, PHP 1,088 and 3,079
- Insert with PHP set to flush its checkpoints as BHB does: PHP 78 and 1,495

On the Linux machine, with four cores:

- List of 50 contacts: BHB 219 and 465, PHP 975 and 2,253
- Search: BHB 84 and 159, PHP 144 and 247
- Insert: BHB 122 and 73, PHP 1,701 and 3,462

Reads keep roughly the macOS proportions. Writes do not. Linux has no weak flush for PHP to rely on, yet PHP still inserts about 14 to 16 times as fast as BHB one at a time. BHB also inserts more slowly eight at a time than one at a time.

An insert takes about 17.9 ms. Roughly 2.1 goes on opening the database, 4.8 on the query and 8.3 on closing it. Closing is expensive because each request is the last one using the database, so it copies the log back into the main file and waits for the disk every time.

A list takes about 3.3 ms, of which 1.4 is starting the process.

### Experiments, cheapest first

1. Find out why concurrent writes wait. On Linux, BHB's inserts peak at two at a time, about 121 per second, and fall to about 85 per second at four and eight, while the CPU stays half idle. A connection kept open beside the server did not change this, so the closing copy back is not the cause. Suggested: time a few processes writing directly through bsqlite, without the server, first with the pinned release and then with the newest one, so a fix already made upstream is not reported again. If the problem remains, report it to Blood with that small program and its measurements. This replaces the earlier first experiment, repeating the write benchmark on Linux, which was done on 2026-12-30.
2. Keep an idle read-only connection open beside the requests, in a separate process. This works around bsqlite rather than measuring it, so it waits until Blood's SQLite settles. While any connection is open, closing a writer should not trigger the copy back. An idle connection cut an insert from 17.9 to 5.1 ms in an earlier trial on macOS. On Linux it took single inserts only from 70 to 96 per second. The cost is that replacing the database file or changing its journal mode while the server runs becomes riskier. The conditions it must meet are in implementations.md, under Keeping a database open between requests.
3. Start the next request's process before the request arrives. Each process would still serve one request, so isolation does not change. It could hide most of the 1.4 ms start when requests come one at a time. It will not raise the maximum throughput.
4. Compare the search query alone, BHB's SQLite against the standard one, to learn whether the engine itself is slower at scanning. If it is, report it to Blood rather than work around it.

Relaxing SQLite's synchronous setting is not suggested. It can lose recent commits in a power failure, and on its own it leaves the cost of closing in place. bsqlite has no public option to skip the copy when closing.

### Safety gap

A single query can use memory beyond BHB's limit: one cross join reached about 221 MiB against a limit of 128 MiB. Nothing inside the process can interrupt it, so it runs until the server's 30-second deadline. For development this is acceptable. Production needs a limit from the operating system or from bsqlite.

## 4. A comparison behind a web server

### Where it stands

- BHB has no CGI mode, so this comparison cannot run on either machine yet. The specification defers production, CGI included, until Blood is predictable.
- The PHP side is ready on the Mac: its own Apache has the CGI and FastCGI modules, and php-cgi and php-fpm are installed from Homebrew.
- On the Linux machine Apache has the CGI and FastCGI modules and mod_php, and php-cgi is installed. php-fpm is not installed yet. On 2026-12-30 the owner asked the admin for php8.5-fpm, to have it ready, with its system service left disabled. Apache already runs there as a system service, so the comparison would need a separate instance on a local port. That has not been tried.
- A first measurement found BHB about 30 times as fast as php-cgi to start on the Mac and more than 20 times on Linux. The figures are in benchmarks.md, under php-cgi.
- The owner expects php-cgi to favour BHB but sees it as of little relevance to modern PHP, which runs on php-fpm. php-cgi stays in the comparison only as the design closest to BHB's.

### What each PHP setup means

- CGI, with php-cgi: the web server starts a new PHP process for every request. This was common on early shared hosting and is rare today. It is the closest match to how BHB works, so it is a comparison of designs, not of what people run.
- Classic LAMP, with mod_php: PHP lives inside Apache's own processes, which stay alive between requests.
- Usual setup today, with php-fpm: a pool of PHP processes stays alive behind nginx or Apache. Variables are cleared after each request, but the process and its cache of compiled code remain.
- php -S with eight workers, used in the Bloodbook benchmark, also keeps its processes alive. It is a rough stand-in for a pool, not a substitute for measuring one.

### The comparison to build

- Three candidates behind the same web server: bhb cgi, php-cgi and php-fpm. The php-fpm result is the one that says how BHB compares with PHP as people run it.
- Use the Apache that comes with macOS, with its own configuration on a local port. It has the modules for CGI and for php-fpm, so nothing needs installing. nginx cannot run CGI programs without an extra wrapper, and it is not installed here.
- Measure speed at low and high concurrency, memory while idle, memory under load, and the first request after a quiet period. BHB's likely strengths against php-fpm are idle memory and isolation, not speed.
- Run it on both machines once bhb cgi exists. On Linux, mod_php can stand for classic LAMP as a fourth candidate.

### Decided by the owner on 2026-12-30

- A bhb cgi command can be built for this comparison, as an experiment. Production stays deferred.

### If BHB needs to compete with a pool

- Starting the next process before its request arrives keeps one process per request and hides the start. This is experiment 3 under Database performance.
- Reusing processes, as php-fpm does, would remove the start entirely. It goes against the decision that each request runs in a process of its own, so it would need a new decision from the owner. Without the 1.4 ms start, the Bloodbook list would take about 1.9 ms, against roughly 0.6 to 0.9 ms for php -S, so reuse alone would not be enough to win.

## 5. Other core functionality

On 2026-12-30 the owner agreed to add the basic helpers to the first version, because a CRUD application needs them. The names are in specifications.md. Expectations for them still have to be added to tests.yaml.

### Added to the first version

- Type checks: is_array, is_string, is_int and is_numeric. A form field can arrive as an array, and today the only way to detect that is a trick with comparison operators.
- Converting and checking input: int_parse, which turns text into an integer and throws a ValueError when it is not a whole number. There are no casts and no intval, so every id from a URL needs this.
- Numbers for pagination: min, max, round, floor and ceil.
- Inspecting a value while developing: var_dump. There is no way to do it today, because printing an array is an error.
- Not included: destructuring, switch and do-while. They are convenient but can wait, since match and while cover most uses.

### Worth deciding soon, built later

- Sessions, cookies and CSRF protection. They are deferred, and they are what separates Bloodbook from an application more than one person can safely use. They also need a source of random tokens, which BHB does not have.
- The default limits. The specification left them open until the interpreter could be measured, and it now can be. Suggested: confirm the current values, which are 20 million steps, 128 MiB of memory, 30 seconds, 8 MiB per request body, 1,000 input fields and 64 levels of field nesting. The call depth is set in part 1.

### Testing

- Comparing thousands of generated programs with PHP found many of the faults in the earlier milestones, but those scripts were temporary. Suggested: add a small version to tests/ during part 1, so it also covers future Blood upgrades.

## 6. Likely direction: command-line scripts

On 2026-12-30 the owner leaned towards command-line scripts as the future after parts 1 to 5, with safe limited access as what could make them attractive. CRUD stays supported and is still measured on Linux, even if it does not beat PHP. The owner expects Linux to show PHP roughly on par with BHB for CRUD, which would leave cold start as BHB's clearest advantage. That points to BHB as a PHP-like language for command-line scripts.

The Linux run on 2026-12-30 did not show PHP on par for CRUD. PHP is still clearly ahead, by about the same margins as on the Mac. It confirmed the conclusion, though: BHB still starts about 20 times as fast as PHP, so cold start stays its clearest advantage.

### What a first measurement says

BHB starts in about 1 ms, faster than every other language measured except sh on Linux, and wins while a script is short. Once running, PHP is about 4 times as fast on a word count and about 17 times on arithmetic, so the two meet at a few hundred thousand loop rounds. The figures are in benchmarks.md, under Command-line scripts.

### What is missing for scripts

- Arguments, standard input, writing to standard error and choosing the exit status. Scripts can do none of these today. A #! first line is printed as text, so a script cannot be run directly by name.
- Output as it is produced. BHB holds everything back until the script ends, which suits web pages but not long scripts or pipes.
- Access to files outside the data directory. The specification confines scripts to it. A script tool would need folders granted on the command line, which keeps the idea of limited access.
- Limits that fit longer work than a web request.
- Regular expressions, sprintf and sorting with a callback, which scripts use far more than web pages do.
- Running other programs, which many shell scripts exist to do and which goes against limited access.

### Next steps

- Keep to the plan. Functions, exceptions, files, dates and the basic helpers are needed for both web pages and scripts.
- After part 2, write three real scripts, for example a CSV import into SQLite, a log summary and a JSON report, in BHB, PHP and Python. Compare them and note what BHB lacked.
- Static site builders: on 2026-12-30 the owner noted that, with Blood's packages growing fast, a builder is better written directly in Blood than in BHB. Blood v0.0.26 already ships md (Markdown to HTML), regex, yaml, toml, html and watch. A builder written in BHB could only beat a PHP one by calling such packages as built-ins, as PHP leans on C extensions, while PHP builders parse Markdown in PHP itself. The role left for BHB would be the template language inside a builder written in Blood: themes editable without compiling, in familiar syntax, unable to reach beyond their folders. That would make BHB a language other Blood programs embed, which is a separate direction for the owner to weigh.
- Cold start on Linux, measured 2026-12-30: BHB 0.9 ms, PHP 19 ms. PHP does not start in a few milliseconds there, so the fast start remains an argument beside limited access.
- SQLite in a single program stays part of the case for scripts. A script that imports or updates data pays BHB's per-write cost, which is why part 3 still matters.
- Perl and sh already start about as fast as BHB. The case rests on PHP's syntax, SQLite in a single program and limited access, with the fast start as support.
- Decide how folders are granted, for example with options such as --read DIR and --write DIR, and what a script may reach when none is given.
- Limited access cannot be promised for untrusted scripts while Blood's memory-safety checks have known holes.
