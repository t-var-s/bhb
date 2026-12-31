## Purpose

BHB is a small PHP-inspired scripting language written in [Blood](https://github.com/anomalyco/blood). Its purpose is to let people and coding agents give a running Blood application new behavior by editing a file, without recompiling the application.

A BHB file should be as simple to use as a function. The application supplies inputs, controls access to its services and decides what to do with the result. The script should be easy to inspect, test, replace and run again without the agent.

Today BHB runs scripts from the command line and serves HTML and JSON through a local development server. There is no embedding API yet. We are [exploring which capabilities to keep](#exploration-and-scope) while Blood stabilizes.

## Identity

- The project is called BHB. The name replaces both Ps in PHP with the B from Blood.
- BHB is described publicly as a small PHP-inspired language written in Blood, never as PHP or as PHP-compatible. Existing PHP code is not expected to run.
- Source files use the extension .bhb, so nobody mistakes them for PHP files and no web server hands them to PHP by accident.
- BHB is released under the MIT license.

## Relationship to PHP

- Preserve the experience of dropping a file in a folder, mixing HTML and code and reloading the page. A small script should need no framework, build step or entry point declaration.
- Keep familiar control flow, associative arrays and functions that take and return values. Favor operations that leave their inputs alone, such as array_sorted.
- BHB does not have to match PHP exactly. It can fix PHP's inconsistent function names and argument orders.
- A name that also exists in PHP means exactly what it means in PHP, including argument order. Anything that behaves differently gets a name PHP does not use. This protects PHP developers from familiar names with surprising behavior.
- The one exception is strictness. Where PHP would only warn or report a deprecation, BHB stops with an error. Reading an undefined variable or a missing array key is an error, and ?? and isset are the ways to read optional values. Built-in functions throw on failure instead of returning false or null.
- Use PHP as an independent test reference where BHB deliberately shares its behavior. Mark these cases in tests.yaml and compare results after the documented test adaptations. A BHB program can be valid even when it cannot run under PHP. Give BHB-specific behavior its own expected results.

## Execution model

A request is one invocation of a program. The caller supplies input and receives a result or an error. HTTP is one way to make a request. Running a file from the command line is another.

- A host may reuse the compiled program. Each invocation starts with fresh variables and an empty output buffer, even after a failure. Changes to files or databases can persist.
- Today, literal text, echo, print and <?= ... ?> build the response body. The web server also sends a status and headers. The command line prints the body. A function can return a value to its caller. At file level a bare return ends the file and a return with a value is refused.

The goal for embedding is to make evaluating a file as simple as calling a function. Consider three files that receive the same article from the host.

- A template renders the title and excerpt as HTML.
- A transformation returns an array containing the title and estimated reading time.
- A rule returns a boolean indicating whether to feature the article.

All three should use the same calling convention. The host should be able to use the result directly and encode it as JSON only when needed.

## Coding agents

People and coding agents are both intended users of BHB. An agent should be able to write a small program, run it against sample data and correct a mistake without reading the interpreter's source. A person should be able to review the resulting file and run it again without the agent.

- Keep the [writing skill](../skills/bhb/SKILL.md) short enough to use alongside a task. Focus on where assumptions carried over from PHP produce wrong answers or rejected code. Examples should run on the current interpreter. Document how to check the result and interpret a failure.
- Make diagnostics useful to both readers. Identify the source location and the kind of mistake. When BHB rejects a familiar PHP operation and offers a replacement, name it.
- Keep the language separate from the application that embeds it. A future host should be able to describe the inputs it supplies and the operations available to this caller, including arguments, results, effects and required permissions. Describing an operation never grants access to it.
- Judge usability by whether agents produce correct programs on the first attempt, how much guidance and correction they need, and whether they stay within the intended permissions. A program that runs but gives the wrong answer fails that test.

## Purity and effects

BHB favors pure computation. Given the same program, including its source dependencies, and the same inputs, a pure computation produces the same value or application error without observing changing external state or changing anything outside the invocation.

- Local assignments, loops and building a private response buffer all fit this model. A template can be pure when the caller supplies all its data and the host collects the output.
- Reading the clock, a file or a live database is an effect, even when the script writes nothing. A caller can instead supply a timestamp, file contents or a snapshot of the relevant rows.
- Describing a query or proposing a change can be pure. Carrying it out is a separate operation. For example, a script can return the IDs of records it proposes to archive. The host can preview the list and must check authorization before acting on it.
- When a script needs direct access to a service, the goal is to make that dependency visible before execution, including access through functions and includes. The host must enforce permissions when the operation runs. A script cannot grant itself access by naming an operation.
- Fresh state, purity and limited access are separate properties. A web request can start fresh and still update a database. A pure script can still exhaust its budget or reveal private input in its output.

## Performance

Keep the cost of running a script small for its caller. [Measure](benchmarks.md) startup, preparation, repeated calls, memory use and the cost of exchanging values with the host. Judge performance by the needs of representative applications. PHP timings provide context only.

## Exploration and scope

BHB is in active exploration. The CLI, templates, local server and [Bloodbook](../README.md#try-bloodbook) give us working examples to evaluate. The [exploration plan](plans/exploration.md) guides what we try next.

- Prototype changes to the interpreter, language, commands or host interfaces when they answer a specific question in the plan. Keep experimental behavior distinct from supported behavior in documentation and tests. The [deferred features](#deferred-until-blood-is-predictable) stay deferred.
- Compare working examples with the simplest reasonable alternative, including writing the behavior directly in Blood or JavaScript. Consider what we could simplify or remove and what it costs to keep working across Blood upgrades.
- The owner decides which changes to adopt and when to freeze the scope. We may decide to keep less than we have today.

We can stop exploring when we can show who benefits from BHB, why they would choose it, what the host can rely on, and which capabilities those examples actually need. Record what to keep, simplify, remove or reconsider later. Skip experiments that would no longer change the decision.

## Keeping up with Blood

Once the owner freezes the scope, pause feature development until Blood is predictable. Maintain the agreed behavior through bug and security fixes, Blood upgrades, compatibility work, documentation and tests. Record new ideas for later. The owner may reopen exploration if a change in Blood undermines a fundamental assumption.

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

Includes load application code. File and database operations stay within the folders given to the script. Scripts cannot use the network or start other programs.

Use trusted scripts. Access restrictions help prevent mistakes. [Blood's ownership checks have known gaps](blood.md#risks-accepted-by-choosing-blood), and BHB manages its own shared storage and handles. BHB cannot safely run arbitrary untrusted code.

### Files and folders

- File functions currently have access to one data directory. It is DIRECTORY/data, where DIRECTORY is the application directory, and a command-line option can place it elsewhere.
- One check decides every file and database access, from a list of allowed folders that each permit reading or reading and writing. Paths that leave them, including through symbolic links, fail.
- Relative paths in file functions resolve against the data directory, and PDO's sqlite: names against its database folder. Relative include paths resolve against the folder of the including file. All differ from PHP, which uses the current working directory.
- Whether a path is inside the data directory is judged on the real file it leads to, not on how it is spelled. On macOS /DATA/app.db and /data/app.db are the same file.
- include and require refuse files inside the data directory, so a script cannot write code and then run it.
- SQLite databases live in a folder of their own inside the data directory, named sqlite. PDO opens databases only there, and file functions cannot reach it. Scripts can change records through PDO.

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

### Web request isolation and limits

- Each request runs in a process of its own. A script error, a limit hit, an internal failure or a crash ends that request with an error response, and neither the server nor any other request is affected.
- Each request starts with a fresh state. Nothing a script creates survives into the next request, apart from files and the database.
- Each request has limits on execution steps, elapsed time, memory, call depth, request size, input fields and field nesting. The defaults are a technical decision, listed in implementations.md, under Limits.
- A request over a limit on its input is refused, never silently truncated. The cap on input fields also limits hash-flooding attacks.

## Running BHB

### Command line

- bhb run FILE renders one file to standard output, for scripts, tests and the cold-start benchmark. The application directory is the folder of FILE. Request input is empty, headers and status are ignored, and only the body is printed.
- When bhb run ends in an error, it prints the error to standard error, nothing to standard output, and exits with a non-zero status.
- bhb bench FILE renders one file repeatedly in fresh request states and reports the time per render.

### Local web server

- bhb serve DIRECTORY starts a web server for local development on 127.0.0.1. Use it to try edits in a browser and test request handling, isolation and database access.
- URL paths map to .bhb files in the directory, the way PHP's built-in server works. Other files are served as static files. Edited files take effect on the next request, without a restart.
- The data directory is never served, even when it sits inside the served directory.
- The source of a .bhb file is never sent as text, however the extension is spelled in the URL.
- Errors show details (message, file, line) in the browser, since this server is for development.
- The server keeps SQLite connections open between requests in a few long-lived database processes that only run SQL, while each request still runs in a process of its own. This removes most of the cost of opening and closing a database on every request. bhb run opens databases directly.
- Stop the server before replacing or repairing a database file. Damage that appears while the server runs may go unnoticed until it restarts.

### Requests and responses

- $_GET and $_POST follow PHP's naming rules. tags[]=a&tags[]=b gives $_GET['tags'] = ['a', 'b'], item[id]=7 gives a nested array, and dots and spaces in names become underscores.
- $_SERVER contains REQUEST_METHOD, REQUEST_URI, QUERY_STRING, SCRIPT_NAME, HTTP_HOST, REMOTE_ADDR and the request headers as HTTP_ keys. CONTENT_TYPE and CONTENT_LENGTH keep PHP's names, without HTTP_.
- request_body() returns the raw request body, for example JSON sent by JavaScript. There is no php://input.
- File uploads (multipart/form-data) are refused with status 415 and a clear message.
- The default response content type is text/html; charset=UTF-8.

## Not included

### Deferred until Blood is predictable

- Closures, arrow functions and every function that takes a callback, such as PHP's array_map, array_filter and usort. CRUD filtering and sorting can happen in SQL meanwhile.
- Formatted strings (PHP's sprintf). number_format covers numbers.
- Sessions, cookies and CSRF protection. Their server-side state will be stored in SQLite only, never in separate files.
- Running BHB in production.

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

These need a decision from the owner. The [exploration plan](plans/exploration.md) describes experiments to inform those decisions. Technical questions about the current implementation are in [Open points](implementations.md#open-points).

### Scope

- Which parts of the CLI, templates and SQLite support are essential to the chosen uses?
- Should the local server stay part of BHB, become a separate development tool or be simplified? Which parts of its isolation and database handling would an embedded host also need?

### Files as functions

- Should the host evaluate the file directly with named inputs, pass one request value or call an ordinary function defined in the file? Who supplies includes?
- Should an entry file be able to return a value directly? Which values can cross the boundary? What should the caller receive if a script both prints and returns a value, or does neither?
- Should the same file be usable from a web view, the command line and an agent? How should each caller handle structured results, errors and diagnostics?

### Effects and permissions

- Should embedded scripts be pure by default? Should BHB infer effects, let authors declare them or check declarations against inferred effects?
- Which host operations should scripts be able to call directly? When should they return a query or proposed change for the host to review instead?
- How should agents discover the host's available operations? Can people and agents use the same description? Would structured diagnostics improve recovery from mistakes?
- What can BHB report before execution when a file name is computed, a write is conditional or SQL is assembled from source strings? How should it show uncertainty?
- Which permissions should also be available on the command line? What happens when permission is denied, and can a script catch that failure?
- What isolation and resource limits can an application offer when running a script in its own process? The local web server gives each request its own process today.

### Production

- What isolation and supervision would a production host need once Blood is predictable?

### What BHB can grow into

- Should references and user-defined classes stay out of scope permanently, or should BHB revisit them when a concrete use case calls for them?
- Arrays behave as values. After $b = $a, changing an array entry in $b leaves the corresponding entry in $a alone. BHB can share the underlying storage until a write. The interpreter keeps track of that sharing and of the handles it uses to find live values. Built-in handles such as PDO connections already have identity.
- PHP references and user-defined objects would let scripts share mutable state in new ways. Before admitting them, BHB would need to settle how changes are seen through other variables and how to handle cycles and object lifetimes. How much of the interpreter would change is still unknown.
- Closures that copy what they capture, sprintf, sessions and uploads all fit the current model.

### Choices to confirm

These are built as described above, and a different choice is still plausible:

- deferring closures, callback functions and sprintf until Blood is predictable;
- array_contains comparing strictly while its familiar counterpart in_array compares loosely;
- the canonical function names.
