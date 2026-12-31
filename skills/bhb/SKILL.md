---
name: bhb
description: Write, adapt, debug and test .bhb scripts, HTML templates and SQLite pages. Use for PHP-to-BHB ports and BHB script diagnostics. Ordinary PHP development and changes to the BHB interpreter itself are outside this skill.
---

# Write BHB

Target the current BHB executable. Start with a single .bhb file and ordinary PHP syntax. Use the [function reference](references/functions.md) to check names, argument order, supported options and SQLite calls before assuming a PHP API exists.

## Decide what the file receives and produces

- A CLI run has no script arguments or stdin. Use explicit sample inputs or a file in the data directory. On the web use $_GET, $_POST, $_SERVER or request_body(). Query and form fields may be arrays. Validate their shape before using them as strings.
- Keep calculations in named functions with by-value arguments. Supply data and timestamps explicitly when the same inputs should reproduce the same result. Put file, clock and database access at the call site when practical.
- Return values inside functions. A bare return ends a file. A top-level return with a value is rejected. A return value never becomes a response by itself. A Blood host can call a named function and receive its value through the experimental interface in the [embedding skill](../bhb-embed/SKILL.md). The host runs the top level first, so keep sample echo lines out of files meant for embedding.
- Use <?= ... ?> for HTML text and quoted attributes. It already escapes, so avoid double escaping. Validate URLs separately and keep interpolated values out of script and style blocks. echo is raw. For JSON responses set the content type and echo json_encode($result).

For example, this file prints {"names":["Ada","Lin"]} with no trailing newline.

~~~php
<?php
function report($rows) {
    $names = [];
    foreach ($rows as $row) {
        if ($row['active'] ?? false) {
            $names[] = $row['name'];
        }
    }
    return ['names' => array_sorted($names)];
}

echo json_encode(report([
    ['name' => 'Lin', 'active' => true],
    ['name' => 'Sam'],
    ['name' => 'Ada', 'active' => true],
]));
~~~

## Avoid common PHP mistakes

- Use <?php or <?bhb. Text outside tags becomes output, including a shebang. For pure code omit the closing tag.
- Declare named functions at file scope with untyped positional parameters. Constant defaults work. Use foreach by value for filtering and mapping. Avoid closures, callbacks, references, user-defined classes, global and static variables, type declarations, named and variadic arguments, and casts. Use int_parse for decimal integers.
- Read optional values with ?? or isset. Missing keys and undefined variables otherwise stop execution. Arrays are ordered and behave as values. Use array_sorted or array_sorted_by_key and keep the result.
- Includes take literal .bhb paths relative to the including file, outside the data folder. Keep them at file scope. Include a file before calling its functions. BHB checks all included source and calls before execution, even in unreachable branches.
- Built-in failures such as invalid JSON, unavailable files and SQL errors can throw JsonException, RuntimeException and PDOException. Parse errors, missing keys, forbidden SQL origins and resource limits cannot be caught. A failed invocation discards buffered output. Earlier file writes and committed database changes can persist.
- Scripts cannot read environment variables, open network connections or launch processes. Sessions and uploads are unavailable.

## Verify with BHB

Use the project's BHB binary. In the BHB checkout, a trusted example saved as report.bhb can run with build/bhb run report.bhb. Check stdout and exit status. On failure read the file, line, category and message on stderr. A PHP syntax check alone misses unsupported constructs and different escaping. Exercise an empty input, an optional field and the relevant failure path.

For an embedded rule, check the application's input and result requirements. Test a copy with bhb-host and sample values, review the edit, then check it in the application with disposable data. Exercise repeated changes as well as the first one. A host may reject a result that is valid BHB, for example when a note duplicates an earlier one.

~~~sh
build/bhb run report.bhb
~~~

Check stdout and exit status. On failure read the file, line, category and message on stderr. A PHP syntax check alone misses unsupported constructs and different escaping. Exercise an empty input, an optional field and the relevant failure path.

For file or SQLite work use a disposable data folder that already exists and pass --data DIR after the script path. To test web input, serve only the intended public directory with build/bhb serve DIRECTORY --data DIR and check the response status, headers and body. Stop the server after testing. The interpreter is experimental and unsafe for untrusted code.
