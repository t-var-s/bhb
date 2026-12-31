## Purpose

BHB is a small PHP-inspired language implemented in Blood (https://github.com/anomalyco/blood) instead of C. It is a subset of PHP that fits Blood as it is today, able to grow as Blood matures.

The project is exploratory: given some identifiable use cases, where can Blood present BHB with opportunities for better performance? Each decision should position BHB to benefit from Blood as much as possible.

BHB aims to offer, on a runtime whose host code is memory-safe:

- a PHP-style developer experience: drop a file, write HTML with code islands, reload the page;
- limited access: a script reaches only the application's own files and the folders it has been given, with no network access and no way to run other programs.

The first version is just enough to build server-rendered CRUD applications. From there BHB leans towards command-line scripts, while CRUD web applications stay supported.

The one speed goal is to stay faster than PHP at cold start, meaning starting the program and running a small file. Results are kept in benchmarks.md.

Background for the choice of Blood and for the value-only subset is in blood.md. Everything in this document is decided, unless it is listed under Open questions.

## Identity

- The project is called BHB. The name does not stand for anything: it is PHP written in Blood, with Blood's B in place of the P.
- BHB is described publicly as a small PHP-inspired language written in Blood, never as PHP or as PHP-compatible. Existing PHP code is not expected to run.
- Source files use the extension .bhb, so nobody mistakes them for PHP files and no web server hands them to PHP by accident.
- BHB is released under the MIT license.

## Relationship to PHP

- BHB does not have to match PHP exactly. It can fix PHP's inconsistent function names and argument orders.
- A name that also exists in PHP means exactly what it means in PHP, including argument order. Anything that behaves differently gets a name PHP does not use. This protects PHP developers from familiar names with surprising behavior.
- The one exception is strictness. Where PHP would only warn or report a deprecation, BHB stops with an error. Reading an undefined variable or a missing array key is an error, and ?? and isset are the ways to read optional values. Built-in functions throw on failure instead of returning false or null.
- The official php command is an internal test reference only. A small polyfill.php defines BHB's canonical names in terms of PHP's, so every BHB program that runs without errors also runs under PHP 8 and produces the same output. For that comparison each <?bhb is rewritten to <?php and each <?= expr ?> is rewritten to escape.

## Keeping up with Blood

- Blood is a very early language that changes constantly. BHB keeps a small, solid scope and a clear process for keeping up, described in implementations.md, under Keeping up with Blood.
- No new features until Blood becomes predictable. Until then, work is limited to the first-version scope, bug fixes, security fixes and Blood upgrades.
- Blood counts as predictable when either Blood 1.0 is released, or a period of 30 days contains at least three Blood releases and none of them removed or changed a public API item in the Blood modules BHB uses, read from each release's api-diff. A new ownership-checker security advisory restarts the 30 days.
- Meeting the criteria allows new features to be considered. The owner still decides each one.
- The toolchain is kept and updated at the project level: the compiler, Blood's own packages and a clone of the Blood repository belong to the BHB project, not to a user-wide or system-wide installation. Blood's caches are the one exception. Blood refuses to keep them inside a project, so BHB uses a cache directory of its own that no other project shares.

## Language

### Templating

- Text outside BHB tags is output as-is. The tags are <?php ... ?>, also written <?bhb ... ?>, and <?= ... ?>.
- <?= expr ?> escapes the value for HTML, exactly as html_escape does: &, <, >, double and single quotes, with invalid UTF-8 replaced by U+FFFD. Printing an array is an error, not the word Array.
- echo and print are raw, as in PHP. They are the explicit way to output trusted HTML or other formats such as JSON.
- html_escape is for code that builds HTML strings. Wrapping it inside <?= ... ?> escapes twice, so documentation should warn PHP developers about the habit.
- Known limit: HTML escaping is only correct in HTML text and quoted attribute values. It does not make values safe inside <script> or <style>, in unquoted attributes, or as URLs (a javascript: link survives escaping). Context-aware escaping is a possible later step, and Blood's pkg/html already has context-aware escapers.

### Values and operators

- Values are null, bool, int, float, string (binary-safe bytes) and array (ordered map with int and string keys, also used as a list).
- Arrays behave as values. Assigning or passing an array copies it, as in PHP.
- Operators are arithmetic, string concatenation, comparison (== and ===), logical operators, the ternary operator and the null-coalescing operator ??.
- Comparisons, numeric strings, integer overflow to float and string conversion follow PHP 8, for every operation BHB supports.
- Strings in double quotes interpolate simple variables and one level of array access: "$name", "$row[name]" and "{$row['name']}". Method calls, nested expressions, heredoc and nowdoc are refused.
- There are no type declarations: no typed parameters, return types or declare(strict_types=1). Writing one is an error, never silently ignored, so a later version could add them without changing what existing programs mean.

### Control flow and includes

- if, elseif, else, while, for, foreach (with key and value, by value only), break, continue, match and return, with the alternative template syntax (if: ... endif; foreach: ... endforeach;).
- include, require, include_once and require_once load other .bhb files, with literal paths only, for layouts and partials.

### Functions

- User-defined functions have by-value parameters, default values and return values.
- They are declared only at the top level of a file, are usable anywhere in that file, and become available to other files once the include has run. Declarations inside if blocks or other functions are refused.
- global, static variables, named arguments and variadic parameters are refused.
- Calling a function with too few or too many arguments is a language error.

### Errors

- Unsupported features are refused when a file is parsed, so a file that uses them never runs halfway, even if the code would not be reached.
- Language errors and limits end the request, and a script cannot catch them. Language errors include an undefined variable, a missing array key, an unsupported feature and SQL that is not from the source. Limits include steps, memory and call depth.
- Failures of built-in functions throw exceptions that a script can catch, such as a missing file, invalid JSON, a SQLite error or a division by zero.
- try, catch, finally and throw work with built-in exception types only. Scripts can create, throw and catch them, and cannot define new types. The types, with PHP's hierarchy between them, are Throwable (for catch only), Exception, RuntimeException, JsonException, PDOException, Error, TypeError, ValueError, ArithmeticError, DivisionByZeroError and UnhandledMatchError. File failures throw RuntimeException, because PHP has no exception class for them.
- Exceptions have getMessage, getCode and getPrevious.
- return inside finally is refused, because PHP 8.6 deprecates it.
- The whole response is held back until the script finishes. If the request ends in an error, nothing the script printed is sent, and the response is a complete error page with status 500. This also means header and http_response_code work at any point in a script.
- Known limit: held-back output counts towards the memory limit, so BHB does not stream long responses.

## Built-in functions

### Naming

- Every built-in function has one descriptive, consistent canonical name, used in documentation, examples and error messages.
- Canonical names are snake_case, start with their family (str_, array_, json_, file_, html_, url_) and say what the function does in full words: html_escape, not htmlspecialchars, and file_delete, not unlink.
- The value being operated on comes first: str_slice($text, 0, 3), array_contains($items, $value).
- PHP functions that already follow these rules are canonical under their PHP names, such as str_contains, array_keys, json_encode and file_get_contents.
- Where a PHP function can behave exactly the same, its PHP name is also accepted as a familiar alias, so PHP developers and coding agents can use the names they know. When the canonical function changes the argument order or the behavior, the PHP name is offered as a separate function with PHP's order and behavior.
- Familiar functions accept the arguments listed below. Other PHP arguments and forms, such as count's mode or explode's limit, are refused, never ignored.
- Calling a PHP function that cannot exist in BHB gives an error that names the replacement: sort and ksort (they change their argument through a reference), json_decode without its second argument set to true (BHB has no objects), urlencode and nl2br (left out of the first version).
- Documentation lists familiar names in one alias table, never in examples. A later bhb lint could suggest canonical names.
- isset, unset and empty are language constructs, not functions. PDO keeps PHP's method names.

### List

Canonical names first, familiar PHP names after.

- Strings:
  - str_length($s); alias strlen
  - str_slice($s, $start, $length = null); alias substr
  - str_contains, str_starts_with, str_ends_with
  - str_lower($s) and str_upper($s); aliases strtolower and strtoupper (ASCII letters only, as in PHP 8)
  - str_trim($s, $characters = default), str_trim_start and str_trim_end; aliases trim, ltrim and rtrim
  - str_replace_all($s, $search, $replace), with string arguments; PHP's str_replace($search, $replace, $s) is separate, with string arguments only
  - str_split_by($s, $separator); PHP's explode($separator, $s) is separate, without its limit argument
- HTML and URLs:
  - html_escape($s); alias htmlspecialchars with one argument (PHP 8.1 defaults give identical output)
  - url_encode($s) (RFC 3986); alias rawurlencode
- Arrays:
  - array_count($a); alias count with one argument
  - array_keys, array_values, array_merge, array_slice, array_column, range
  - array_contains($a, $value), comparing strictly (===); PHP's in_array($value, $a) is separate and compares loosely (==)
  - array_has_key($a, $key); PHP's array_key_exists($key, $a) is separate
  - array_join($a, $glue); PHP's implode($glue, $a) is separate
  - array_sorted($a) and array_sorted_by_key($a), returning a new array
- Numbers and types:
  - is_array, is_string, is_int, is_numeric, min, max, round, floor, ceil and number_format, as in PHP
  - int_parse($text), which returns an integer or throws a ValueError when the text is not a whole number
  - var_dump, as in PHP, for inspecting a value while developing
- JSON:
  - json_encode with the flags JSON_PRETTY_PRINT, JSON_UNESCAPED_SLASHES, JSON_UNESCAPED_UNICODE and JSON_PRESERVE_ZERO_FRACTION, throwing on failure
  - json_parse($s), always returning arrays and throwing on invalid input; alias json_decode($s, true)
- Files, confined as described under Files and folders:
  - file_get_contents, file_put_contents (with FILE_APPEND) and file_exists
  - file_delete($path); alias unlink
- Dates and times:
  - time(), the current Unix time
  - date($format, $timestamp = now), always in UTC, with the letters d, D, j, l, N, m, M, n, F, Y, y, H, G, h, g, A, a, i, s and U, and a backslash to print a letter as-is. Other letters that PHP would interpret are refused, never printed unchanged.
- Requests and responses: header, http_response_code, request_body and exit, which ends the response

## Limited access

### Files and folders

- The only folder a script is given in the first version is the data directory. It is DIRECTORY/data, where DIRECTORY is the application directory, and a command-line option can place it elsewhere.
- One check decides every file and database access, from a list of allowed folders that each permit reading or reading and writing. Paths that leave them, including through symbolic links, fail.
- Relative paths in file functions resolve against the data directory, and PDO's sqlite: names against its database folder. Relative include paths resolve against the folder of the including file. All differ from PHP, which uses the current working directory.
- Whether a path is inside the data directory is judged on the real file it leads to, not on how it is spelled. On macOS /DATA/app.db and /data/app.db are the same file.
- include and require refuse files inside the data directory, so a script cannot write code and then run it.
- SQLite databases live in a folder of their own inside the data directory, named sqlite. PDO opens databases only there, and file functions cannot reach it. As a consequence, a script cannot change, delete or plant a database, or the files SQLite keeps beside one.

### SQLite

- SQLite is used through a subset of PHP's PDO: new PDO('sqlite:...'), prepare, execute with positional or named parameters, fetch and fetchAll in associative mode, lastInsertId, rowCount, beginTransaction, commit and rollBack. These handles are built in, and scripts cannot extend or define others.
- Only prepared statements exist. PDO::query and PDO::exec are left out.
- SQL cannot call changes(), total_changes() or last_insert_rowid(). Scripts use rowCount and lastInsertId instead, which start at zero for each PDO connection.
- prepare accepts only SQL that comes from the source code, because prepared statements alone do not stop SQL from being built out of request data. Text written as a string in a .bhb file qualifies, and so does joining such texts, with the . and .= operators or by interpolation. Text from anywhere else does not, and neither does anything joined with it: request input, files, the database, numbers and results of built-in functions. Passing such SQL to prepare is a language error. Values always travel as parameters.
- Text keeps that status when it passes through a user-defined function, as an argument or as a return value, so applications can write their own query helpers.
- getCode returns "23000" for every constraint failure, as in PHP. The message names the kind of constraint, so a script can tell a duplicate value from other failures.
- Foreign keys are enforced on every connection. SQLite and PHP leave them off unless asked.
- BHB creates the database folder on first use when the data directory exists.
- Databases BHB creates use SQLite's WAL journal mode, because concurrent writers were unreliable in Blood's SQLite without it.
- Known limit: SQL kept in separate files, such as a schema.sql, cannot be run by a script. It has to be written in a .bhb file.

### Isolation and limits

- Each request runs in a process of its own. A script error, a limit hit, an internal failure or a crash ends that request with an error response, and neither the server nor any other request is affected.
- Each request starts with a fresh state. Nothing a script creates survives into the next request, apart from files and the database.
- Each request has limits on execution steps, elapsed time, memory, call depth, request size, input fields and field nesting. The defaults are a technical decision, listed in implementations.md, under Limits.
- A request over a limit on its input is refused, never silently truncated. The cap on input fields also limits hash-flooding attacks.

## Running BHB

### Command line

- bhb run FILE renders one file to standard output, for scripts, tests and the cold-start benchmark. The application directory is the folder of FILE. Request input is empty, headers and status are ignored, and only the body is printed.
- When bhb run ends in an error, it prints the error to standard error, nothing to standard output, and exits with a non-zero status.
- bhb bench FILE renders one file repeatedly in fresh request states and reports the time per render.
- bhb cgi is an experiment, only for comparing BHB with php-cgi and php-fpm.

### Local web server

- bhb serve DIRECTORY starts a web server for development, listening on 127.0.0.1 only by default. It came before CGI, which would be simpler to isolate but gives worse developer tooling.
- URL paths map to .bhb files in the directory, the way PHP's built-in server works. Other files are served as static files. Edited files take effect on the next request, without a restart.
- The data directory is never served, even when it sits inside the served directory.
- The source of a .bhb file is never sent as text, however the extension is spelled in the URL.
- Errors show details (message, file, line) in the browser, since this server is for development.
- The server keeps SQLite connections open between requests in a few long-lived database processes that only run SQL, while each request still runs in a process of its own. This removes most of the cost of opening and closing a database on every request. bhb run and bhb cgi open databases themselves.
- Stop the server before replacing or repairing a database file. Damage that appears while the server runs may go unnoticed until it restarts.

### Requests and responses

- $_GET and $_POST follow PHP's naming rules. tags[]=a&tags[]=b gives $_GET['tags'] = ['a', 'b'], item[id]=7 gives a nested array, and dots and spaces in names become underscores.
- $_SERVER contains REQUEST_METHOD, REQUEST_URI, QUERY_STRING, SCRIPT_NAME, HTTP_HOST, REMOTE_ADDR, HTTPS (only when the request arrived over HTTPS) and the request headers as HTTP_ keys. CONTENT_TYPE and CONTENT_LENGTH keep PHP's names, without HTTP_.
- request_body() returns the raw request body, for example JSON sent by JavaScript. There is no php://input.
- File uploads (multipart/form-data) are refused with status 415 and a clear message.
- The default response content type is text/html; charset=UTF-8.

## Not included

### Deferred until Blood is predictable

- Closures, arrow functions and every function that takes a callback, such as PHP's array_map, array_filter and usort. CRUD filtering and sorting can happen in SQL meanwhile.
- Formatted strings (PHP's sprintf). number_format covers numbers.
- Sessions, cookies and CSRF protection. Their server-side state will be stored in SQLite only, never in separate files.
- Running BHB in production, with CGI, FastCGI or a production server.

### Out of scope until decided otherwise

- Classes, interfaces, traits and user-defined objects
- References (the & operator in any position)
- Destructors, weak references, generators and fibers
- eval, variable variables, extract, compact, writes to $GLOBALS, include with computed paths
- Superglobals other than $_GET, $_POST and $_SERVER
- Network access from scripts, including URLs passed to file functions
- Authentication (login, passwords, user accounts)
- PHP extensions and the Zend extension API

## Open questions

These need a decision from the owner. Technical unknowns that need experiments rather than decisions are listed in implementations.md, under Open points.

### Production

- How BHB runs in production, once Blood is predictable. The candidates are in implementations.md. Nothing in the first version depends on this.

### What BHB can grow into

- One kind of growth is much more expensive than the others.
  - Today every BHB value is independent: $b = $a gives $b its own copy, and changing one never changes the other. Blood can check that model for memory errors.
  - PHP references (&$x) and objects break it, because two variables then point at the same thing. Supporting them means replacing how BHB stores every value, and losing much of Blood's checking. That is closer to a rewrite than to a new feature.
  - Closures that copy what they capture, sprintf, sessions and uploads all fit the current model.
- Nothing in the first version depends on the answer. It matters for what BHB promises and for how much effort goes into keeping the door open.
- Options:
  - rule out references and user-defined classes for good, which makes BHB permanently a small language;
  - leave them undecided, accepting that adding them later would mean a rewrite of the interpreter's core (suggested until the owner has a reason to choose).

### Choices to confirm

These are built as described above, and a different choice is still plausible:

- deferring closures, callback functions and sprintf until Blood is predictable;
- array_contains comparing strictly while its familiar counterpart in_array compares loosely;
- the canonical function names.
