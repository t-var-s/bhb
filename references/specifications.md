# BHB specifications

This file belongs to the project owner. The first draft was written by an agent at the owner's request on 2026-12-29. Statements marked "Decided" come from the owner. Statements marked "Proposed" are the agent's suggestions, kept until the owner confirms, changes or removes them.

## Purpose

BHB is a small PHP-inspired templating language for server-rendered CRUD web applications, implemented in Blood (https://github.com/anomalyco/blood) instead of C. It starts as a prototype of PHP built on Blood: a small subset of PHP that fits Blood as it is today, able to grow as Blood matures.

The motivation is a PHP-style developer experience (drop a file, write HTML with code islands, reload the page) on a runtime whose host code is memory-safe and whose access to the outside world is limited by design.

Background for the choice of Blood and for the value-only subset approach is in blood.md.

## Decided

### Identity

- The project is called BHB. The name does not stand for anything: it is PHP written in Blood, with Blood's B in place of the P.
- BHB is not compatible with PHP files, at least initially, and the project makes that clear. Existing PHP code is not expected to run, and BHB does not claim to be PHP.
- BHB does not have to match PHP exactly. It can fix PHP's inconsistent function names and argument orders.
- Every built-in function has one descriptive, consistent canonical name, used in documentation, examples and error messages.
- Where a PHP function can behave exactly the same in BHB, its PHP name is also accepted as a familiar alias, so PHP developers and coding agents can use the names they know.

### Scope

- BHB works as a templating language: HTML text with embedded code.
- BHB has control flow, associative arrays and foreach loops.
- BHB works with SQLite, through a subset of PHP's PDO with prepared statements only. Prepared statements alone do not stop SQL from being built out of request data, so BHB also refuses SQL that is not written in the source code (see SQLite below).
- BHB can encode JSON.
- BHB can read and write files (file_get_contents and file_put_contents, under their PHP names).
- <?= ... ?> escapes HTML by default.
- BHB has no type declarations: no typed parameters, return types or declare(strict_types=1). Writing one is an error (unsupported syntax), never silently ignored, so a later version could add them without changing what existing programs mean.
- The target is just enough to build CRUD applications.
- The first version runs on a local web server built into BHB, for development. It takes priority over CGI, which would be simpler to isolate but gives worse developer tooling. How BHB runs in production is decided later.
- Sessions, and the cookies and CSRF protection that go with them, are not in the first version. When they come, their server-side state is stored in SQLite only, never in separate files.
- BHB is released under the MIT license.
- BHB aims to stay faster than PHP at cold start (starting the program and running a small file) and at rendering a template with every value HTML-escaped. It also aims to serve a complete CRUD page faster than PHP when both start a new process for every request. It does not aim to be faster than PHP setups that keep their processes alive, such as php-fpm, or to beat PHP on CPU-heavy code. Against those setups its goals are stronger isolation between requests, low memory use when idle and simple deployment. Every published comparison names the PHP setup it was measured against. Benchmark details are in implementations.md, under Benchmarks.
- Limited access is BHB's main idea: a script can reach only the application's own files and the folders it has been given, with no network access and no way to run other programs. In the first version the only such folder is the data directory. After the initial exploration, BHB leans towards command-line scripts, while CRUD web applications stay supported.

Text written in the source code stays acceptable to prepare when it passes through a user-defined function, as an argument or as a return value, so applications can write their own query helpers. Built-in functions still remove that status, and so does joining the text with anything from outside the source. Calling a user-defined function with too few or too many arguments is a language error, which a script cannot catch. The first version also includes a small set of helpers that CRUD pages need: is_array, is_string, is_int, is_numeric, min, max, round, floor, ceil and var_dump, which behave as in PHP, and int_parse($text), which returns an integer or throws a ValueError when the text is not a whole number. A bhb cgi command may be built as an experiment, only to compare BHB with php-cgi and php-fpm. Running BHB in production stays deferred.

### Keeping up with Blood

- Blood is a very early language that changes constantly. BHB defines a small, solid scope and a clear process for keeping up with Blood.
- No new features until Blood becomes predictable. Until then, BHB work is limited to the first-version scope, bug fixes, security fixes and Blood upgrades.
- The Blood toolchain is kept and updated at the project level: the compiler, Blood's own packages and a clone of the Blood repository belong to the BHB project, not to a user-wide or system-wide installation. Blood's caches are the one exception: Blood refuses to keep them inside a project, so BHB uses a cache directory of its own that no other project shares.

## Proposed

### When Blood counts as predictable

- Decided: Blood counts as predictable when either Blood 1.0 is released, or a period of 30 days contains at least three Blood releases and none of the releases in it removed or changed a public API item in the Blood modules BHB uses (read from each release's api-diff). A new ownership-checker security advisory restarts the 30 days.
- Proposed: meeting the criteria allows new features to be considered; the owner still decides each one.
- The upgrade process itself is in implementations.md, under "Keeping up with Blood".

### Relationship to PHP

- Proposed: BHB is described publicly as "a small PHP-inspired templating language written in Blood", never as PHP or as PHP-compatible.
- Proposed naming rule: a function name that also exists in PHP means exactly what it means in PHP. Anything that behaves differently gets a name PHP does not use. This protects PHP developers from familiar names with surprising behavior, and it keeps the official php command usable as a test reference.
- Proposed: the official php command is an internal test reference only. A small polyfill.php defines BHB's canonical names in terms of PHP's (familiar aliases need nothing, they are PHP's own functions), so every BHB program that runs without errors also runs under PHP 8 (with the polyfill, and with each <?bhb rewritten to <?php and each <?= expr ?> rewritten to escape) and produces the same output.
- Proposed: BHB source files use the extension .bhb, so nobody mistakes them for PHP files and no web server hands them to PHP by accident.
- Decided: BHB is stricter than PHP where PHP would only warn. Reading an undefined variable or a missing array key, and similar situations PHP reports as warnings or deprecations, stop the request with an error. ?? and isset are the ways to read optional values.
- Decided: built-in functions throw on failure instead of returning false. For example, reading a missing file is an error, not false.

### Naming conventions

- Proposed canonical names are snake_case and start with their family: str_, array_, json_, file_, html_, url_.
- Proposed: in canonical names, the value being operated on always comes first: str_slice($text, 0, 3), array_contains($items, $value).
- Proposed: canonical names say what the function does in full words (html_escape, not htmlspecialchars; file_delete, not unlink), instead of adding underscores to PHP's names.
- Proposed: PHP functions that already follow these rules are canonical under their PHP names: str_contains, str_starts_with, str_ends_with, array_keys, array_values, array_merge, array_slice, array_column, range, number_format, json_encode, file_get_contents, file_put_contents, file_exists, header, http_response_code.
- Proposed: isset, unset and empty stay as they are; they are language constructs, not functions.
- Proposed: PDO keeps PHP's method names (prepare, fetchAll, lastInsertId), because the PDO subset is decided and its camelCase applies to methods only.

### Familiar PHP names

- Proposed: a familiar PHP name always behaves exactly like the PHP function, including argument order. The one exception is BHB's general strictness: where PHP would warn or quietly return false or null on failure, BHB throws.
- Proposed: when the canonical function changes the argument order or the behavior, the PHP name is still offered with PHP's order and behavior, as a separate function rather than an alias. Both are listed below.
- Proposed: familiar functions accept the arguments listed below. Other PHP arguments and forms (such as count's mode or explode's limit) are refused with an unsupported-feature error, never ignored.
- Proposed: some PHP functions cannot exist in BHB at all, and calling them gives an error that names the BHB replacement: sort and ksort (they change their argument through a reference), json_decode without its second argument set to true (BHB has no objects), urlencode and nl2br (left out of the first version).
- Proposed: documentation lists familiar names in one alias table, never in examples. A later bhb lint could suggest canonical names, but that is not first-version scope.

### Language scope for the first version

- Proposed values: null, bool, int, float, string (binary-safe bytes) and array (ordered map with int and string keys, also used as a list).
- Proposed: arrays behave as values. Assigning or passing an array copies it, as in PHP.
- Proposed control flow: if, elseif, else, while, for, foreach (with key and value, by value only), break, continue, match, return, and the alternative template syntax (if: ... endif; foreach: ... endforeach;).
- Proposed operators: arithmetic, string concatenation, comparison (== and ===), logical operators, the ternary operator and the null-coalescing operator ??.
- Proposed: user-defined functions with by-value parameters, default values and return values.
- Proposed: include and require of other .bhb files, with literal paths only, for layouts and partials.
- Proposed: exceptions with try, catch, finally and throw, limited to built-in exception types.
- Proposed: PHP 8 rules for comparisons, numeric strings, integer overflow to float and string conversion, for every operation BHB supports.
- Decided: "..." strings interpolate simple variables and one level of array access ("$name", "$row[name]" and "{$row['name']}"). Method calls, nested expressions, heredoc and nowdoc are refused.
- Decided: include_once and require_once are available, with the same literal-path rule as include and require.

### Errors

- Decided: failures of built-in functions (a missing file, invalid JSON, a SQLite error, division by zero) throw exceptions that a script can catch. They use PHP's exception class where PHP has one.
- Decided: language errors (undefined variable, missing array key, unsupported feature, SQL that is not from the source) and limit hits (steps, memory, call depth) end the request. A script cannot catch them.
- Decided: unsupported features are refused when a file is parsed, so a file that uses them never runs halfway, even if the code would not be reached.
- Decided: exceptions are built-in values with getMessage, getCode and getPrevious. Scripts can create, throw and catch them, and cannot define new types.
- Proposed exception types, with PHP's hierarchy between them: Throwable (for catch only), Exception, RuntimeException, JsonException, PDOException, Error, TypeError, ValueError, ArithmeticError, DivisionByZeroError and UnhandledMatchError. File failures throw RuntimeException, because PHP has no exception class for them.
- Decided: the whole response is held back until the script finishes. If the request ends in an error, nothing the script printed is sent, and the response is a complete error page with status 500. This also means header and http_response_code work at any point in a script.
- Known limit: held-back output counts towards the memory limit, so BHB does not stream long responses.

### Deferred until Blood is predictable

- Proposed: closures, arrow functions and every function that takes a callback (PHP's array_map, array_filter, usort). CRUD filtering and sorting can happen in SQL meanwhile.
- Proposed: formatted strings (PHP's sprintf); number_format covers numbers.
- Sessions, cookies and CSRF protection (decided: not in the first version).
- Running BHB in production (CGI, FastCGI or a production server).

### Out of scope until decided otherwise

- Classes, interfaces, traits and user-defined objects
- References (the & operator in any position)
- Destructors, weak references, generators and fibers
- eval, variable variables, extract, compact, writes to $GLOBALS, include with computed paths
- Superglobals beyond the request input listed below
- Network access from scripts, including URLs passed to file functions
- Authentication (login, passwords, user accounts)
- PHP extensions and the Zend extension API

### Templating

- Decided: text outside BHB tags is output as-is. The tags are <?php ... ?>, also written <?bhb ... ?>, and <?= ... ?>.
- Decided: <?= expr ?> escapes the value for HTML, exactly as html_escape does (escaping &, <, >, double and single quotes; invalid UTF-8 replaced with U+FFFD).
- Proposed: echo and print inside <?php ... ?> print raw, as in PHP. They are the explicit way to output trusted HTML or other formats such as JSON.
- Proposed: html_escape stays available for code that builds HTML strings. Wrapping it inside <?= ... ?> escapes twice, so documentation should warn PHP developers about the habit.
- Proposed: printing an array through <?= ... ?> is an error, not the word Array.
- Known limit: HTML escaping is only correct in HTML text and quoted attribute values. It does not make values safe inside <script> or <style>, in unquoted attributes, or as URLs (a javascript: link survives escaping). Context-aware escaping is a possible later step; Blood's pkg/html already has context-aware escapers.

### Built-in functions for the first version

Canonical names first; familiar PHP names follow each entry.

- Proposed strings:
  - str_length($s); alias strlen
  - str_slice($s, $start, $length = null); alias substr
  - str_contains, str_starts_with, str_ends_with
  - str_lower($s) and str_upper($s); aliases strtolower and strtoupper (ASCII letters only, as in PHP 8)
  - str_trim($s, $characters = default), str_trim_start and str_trim_end; aliases trim, ltrim and rtrim
  - str_replace_all($s, $search, $replace), with string arguments; PHP's str_replace($search, $replace, $s) is offered separately with PHP's order, string arguments only
  - str_split_by($s, $separator); PHP's explode($separator, $s) is offered separately, without its limit argument
  - number_format
- Proposed HTML and URLs:
  - html_escape($s), escaping quotes and substituting invalid UTF-8; alias htmlspecialchars with one argument (PHP 8.1 defaults give identical output)
  - url_encode($s) (RFC 3986); alias rawurlencode
- Proposed arrays:
  - array_count($a); alias count with one argument
  - array_keys, array_values, array_merge, array_slice, array_column, range
  - array_contains($a, $value), comparing strictly (===); PHP's in_array($value, $a) is offered separately and compares loosely (==), as in PHP
  - array_has_key($a, $key); PHP's array_key_exists($key, $a) is offered separately
  - array_join($a, $glue); PHP's implode($glue, $a) is offered separately
  - array_sorted($a) and array_sorted_by_key($a), returning a new array; no aliases, because PHP's sort and ksort work through references
- Proposed JSON:
  - json_encode with the flags JSON_PRETTY_PRINT, JSON_UNESCAPED_SLASHES, JSON_UNESCAPED_UNICODE and JSON_PRESERVE_ZERO_FRACTION, throwing on failure
  - json_parse($s), always returning arrays; alias json_decode($s, true); both throw on invalid input
- Proposed files:
  - file_get_contents, file_put_contents (with FILE_APPEND) and file_exists
  - file_delete($path); alias unlink
  - Decided: all paths are confined to the data directory (see Data directory and paths); paths that leave it, including through symbolic links, fail
- Decided dates and times:
  - time(), the current Unix time
  - date($format, $timestamp = now), always in UTC
  - Proposed format letters: d, D, j, l, N, m, M, n, F, Y, y, H, G, h, g, A, a, i, s and U, with a backslash to print a letter as-is. Other letters that PHP would interpret are refused, never printed unchanged.
- Proposed request and response: $_GET, $_POST, $_SERVER, header, http_response_code, request_body and an exit that ends the response. See Requests and responses.

### Requests and responses

- Decided: form and query fields follow PHP's naming rules. tags[]=a&tags[]=b gives $_GET['tags'] = ['a', 'b'], item[id]=7 gives a nested array, and dots and spaces in names become underscores. Nesting deeper than the limit is refused, not silently dropped.
- Decided: $_SERVER contains REQUEST_METHOD, REQUEST_URI, QUERY_STRING, SCRIPT_NAME, HTTP_HOST, REMOTE_ADDR, HTTPS (only when the request arrived over HTTPS) and the request headers as HTTP_ keys. CONTENT_TYPE and CONTENT_LENGTH keep PHP's names, without HTTP_.
- Decided: request_body() returns the raw request body, for example JSON sent by JavaScript. There is no php://input.
- Decided: file uploads (multipart/form-data) are not in the first version. Such a request is refused with status 415 and a clear message.
- Decided: the default response content type is text/html; charset=UTF-8.

### Data directory and paths

- Decided: the data directory is DIRECTORY/data, where DIRECTORY is the application directory. A command-line option can place it elsewhere.
- Decided: relative paths in file functions and in PDO's sqlite: name resolve against the data directory. Relative include paths resolve against the folder of the including file. Both differ from PHP, which uses the current working directory.
- Decided: whether a path is inside the data directory is judged on the real file it leads to, not on how it is spelled. On macOS /DATA/app.db and /data/app.db are the same file.
- Decided: include and require refuse files inside the data directory, so a script cannot write code and then run it.

### SQLite

- Decided: SQLite access through a subset of PHP's PDO, prepared statements only.
- Decided: prepare accepts only SQL that comes from the source code. Text written as a string in a .bhb file qualifies, and so does joining such texts, with the . and .= operators or by interpolation. Text from anywhere else (request input, files, the database, numbers, results of built-in functions) does not, and neither does anything joined with it. Passing such SQL to prepare is a language error. Values always travel as parameters.
- Known limit: SQL kept in separate files, such as a schema.sql, cannot be run by a script. It has to be written in a .bhb file.
- Proposed: foreign keys are enforced on every connection. SQLite and PHP leave them off unless asked.
- Proposed: databases BHB creates use SQLite's WAL journal mode, because concurrent writers were unreliable in Blood's SQLite without it (measurements in implementations.md, under SQLite).
- Proposed members: new PDO('sqlite:...'), prepare, execute with positional or named parameters, fetch and fetchAll in associative mode, lastInsertId, rowCount, beginTransaction, commit, rollBack. These are built-in handle types, an exception to "no objects" that users cannot extend or define.
- Proposed: PDO::query and PDO::exec are left out to enforce prepared statements.
- Proposed: the database file must sit inside the application's data directory.

### Command line

- Proposed: bhb run FILE renders one file to standard output, for scripts, tests and the cold-start benchmark.
- Decided: under bhb run, request input is empty and headers and status are ignored; only the body is printed.
- Proposed: when bhb run ends in an error, it prints the error to standard error, nothing to standard output, and exits with a non-zero status. The application directory is the folder of FILE.
- Proposed: bhb bench FILE renders one file repeatedly in fresh request states and reports the time per render, for the rendering benchmark.

### Local web server

- Decided: the first version ships a local web server for development.
- Proposed: started with bhb serve DIRECTORY, listening on 127.0.0.1 only by default. URL paths map to .bhb files in the directory, the way PHP's built-in server works; other files are served as static files.
- Proposed: edited files take effect on the next request, without a restart.
- Decided: the data directory is never served, even when it sits inside the served directory.
- Decided: the source of a .bhb file is never sent as text, however the extension is spelled in the URL.
- Proposed: errors show details (message, file, line) in the browser, since this server is for development.

### Safety and limits

- Decided: each request runs in a process of its own. A script error, a limit hit, an internal failure or a crash ends that request with an error response, and neither the server nor any other request is affected.
- Proposed: each request has limits on execution steps, elapsed time, memory, call depth, request size and field nesting, with documented defaults.
- Proposed: each request starts with a fresh state. Nothing a script creates survives into the next request, apart from files and the database.
- Proposed: the number of request input variables is capped, like PHP's max_input_vars, to limit hash-flooding attacks. A request over the cap is refused instead of silently truncated.

## Open questions

These need a decision from the owner. Each one says why it matters and what the agent suggests. Technical unknowns that need experiments rather than decisions are listed in implementations.md, under Open points.

### Production

- How BHB runs in production, once Blood is predictable. The candidates are in implementations.md. Nothing in the first version depends on this.

### What BHB can grow into

- The purpose says BHB is able to grow as Blood matures. It does not say into what, and one kind of growth is much more expensive than the others.
  - Today every BHB value is independent: $b = $a gives $b its own copy, and changing one never changes the other. Blood can check that model for memory errors.
  - PHP references (&$x) and objects break it, because two variables then point at the same thing. Supporting them means replacing how BHB stores every value, and losing much of Blood's checking. That is closer to a rewrite than to a new feature.
  - Functions, closures that copy what they capture, sprintf, sessions and uploads all fit the current model.
- Nothing in the first version depends on the answer. It matters for what BHB promises and for how much effort goes into keeping the door open.
- Options:
  - rule out references and user-defined classes for good, which makes BHB permanently a small templating language;
  - leave them undecided, accepting that adding them later would mean a rewrite of the interpreter's core (suggested until the owner has a reason to choose).

### Limits

- The defaults for steps, elapsed time, memory, call depth, request size, input variables and field nesting are decided once the interpreter can be measured. PHP's defaults are the starting point: memory_limit 128M, max_input_vars 1000, post_max_size 8M, max_input_nesting_level 64.

### Confirmations of proposals with real alternatives

Most "Proposed" items are routine. These are the ones where a different choice is plausible:

- deferring closures, callback functions and sprintf until Blood is predictable;
- array_contains comparing strictly while its familiar counterpart in_array compares loosely;
- every name in the canonical function list.
