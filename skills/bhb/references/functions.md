# BHB function reference

Prefer these names in new code. Brackets in the signatures indicate optional trailing arguments. Use positional arguments. BHB rejects extra arguments while parsing, even in unreachable code. Both time and request_body take no arguments.

## Strings and HTML

~~~text
str_length(s)
str_slice(s, start[, length])
str_contains(s, part)
str_starts_with(s, prefix)
str_ends_with(s, suffix)
str_lower(s)
str_upper(s)
str_trim(s[, characters])
str_trim_start(s[, characters])
str_trim_end(s[, characters])
str_replace_all(s, search, replacement)
str_split_by(s, separator)
html_escape(s)
url_encode(s)
~~~

Lengths and slices count bytes. Default trimming removes form feeds as in PHP 8.6. An empty separator in str_split_by or explode raises ValueError. Case conversion is ASCII. Use url_encode on a URL component. Use html_escape for HTML text built as a string and sent through raw echo.

This template displays the name literally, including the angle brackets. The link encodes only the query value.

~~~php
<?php $name = 'Ada <editor>'; ?>
<a href="/search?q=<?= url_encode($name) ?>"><?= $name ?></a>
~~~

## Arrays

~~~text
array_count(a)
array_keys(a[, value[, strict]])
array_values(a)
array_merge(...arrays)
array_slice(a, offset[, length[, preserve_keys]])
array_column(rows, column[, index])
array_contains(a, value)
in_array(value, a)
array_has_key(a, key)
array_join(a, glue)
array_sorted(a)
array_sorted_by_key(a)
range(start, end[, step])
~~~

array_contains takes the collection first and compares strictly. PHP's in_array takes the value first and compares loosely. array_sorted returns a reindexed array of values. array_sorted_by_key keeps keys. Use array_merge to combine arrays. Adding arrays with + is unsupported. An invalid range step raises ValueError. Use foreach for filtering and mapping. isset, unset and empty are language constructs.

## Numbers and types

~~~text
is_array(value)
is_string(value)
is_int(value)
is_numeric(value)
int_parse(text)
min(a)
min(first, second, ...)
max(a)
max(first, second, ...)
round(number[, precision])
floor(number)
ceil(number)
number_format(number[, decimals[, decimal_separator[, thousands_separator]]])
var_dump(value, ...)
~~~

int_parse accepts an integer or signed decimal text in the 64-bit range. Catch ValueError for invalid text. number_format accepts precision from -18 to 18. var_dump writes to the response.

## JSON, HTTP and time

~~~text
json_parse(text)
json_encode(value[, flags])
request_body()
header(line[, replace])
http_response_code([status])
time()
date(format[, timestamp])
~~~

json_parse decodes objects as associative arrays. Combine JSON_PRETTY_PRINT, JSON_UNESCAPED_SLASHES, JSON_UNESCAPED_UNICODE and JSON_PRESERVE_ZERO_FRACTION with |. Use integer flags. BHB refuses | on two strings. Invalid JSON raises JsonException. request_body returns the raw body. Use exit without an argument to finish the response. Dates are UTC. Supported format letters are d D j l N m M n F Y y H G h g A a i s U.

## Files and SQLite

~~~text
file_exists(path)
file_get_contents(path)
file_put_contents(path, data[, flags])
file_delete(path)
~~~

Use relative paths within the data directory. Parent segments, links and access to the sqlite subdirectory through file functions are refused. Pass scalar data to file_put_contents. FILE_APPEND is the supported append flag. File operations can throw RuntimeException.

Use new PDO('sqlite:NAME') for a database under the data directory's sqlite folder. Write SQL as literals in the script. Only concatenate fragments from source literals. For sorting, select a literal column name with match. Pass dynamic values separately to execute with positional or named placeholders. Even a string returned by a built-in is rejected as SQL.

With an existing empty data directory, this example creates a database and prints [{"name":"Ada"}].

~~~php
<?php
$db = new PDO('sqlite:example.db');
$query = $db->prepare('SELECT ? AS name');
$query->execute(['Ada']);
echo json_encode($query->fetchAll(PDO::FETCH_ASSOC));
~~~

Use fetch(PDO::FETCH_ASSOC) for one row or false at the end. Use rowCount on the statement and lastInsertId on the connection. Transactions use beginTransaction, commit and rollBack. An open transaction rolls back when the request ends. Database errors raise PDOException. Direct query, exec, bindValue and bindParam are unsupported.
