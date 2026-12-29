<img width="1200" height="900" alt="bhb_banner" src="https://github.com/user-attachments/assets/7cc603f1-de6e-4661-adce-7672ac4b3d0b" />


In its current scope, BHB is a small PHP-inspired templating language for server-rendered CRUD web applications, implemented in [Blood](https://github.com/anomalyco/blood) instead of C. BHB is not PHP and does not yet run PHP files. It escapes HTML by default, stops on mistakes PHP only warns about, and gives functions consistent names.

```php
<?php $name = "Ana <admin>"; $total = 3 * 1.25; ?>
<p>Hello, <?= $name ?>. You owe <?= $total ?>.</p>
```

```html
<p>Hello, Ana &lt;admin&gt;. You owe 3.75.</p>
```

## Status

This is an early experiment, not ready for real applications. It can now render bench/table.bhb, including all 1,000 rows and 4,000 escaped values.

- Template text, <?php ... ?> and <?bhb ... ?> code islands, escaped <?= ... ?> output, raw echo and comments
- Variables, arithmetic, concatenation, comparisons, logical operators, ternaries, null coalescing and interpolation of variables and array elements
- Lists and ordered maps, nested reads and writes, append, unset, isset and empty
- if, elseif, else, while, for, foreach by value, break, continue, alternative template syntax and match
- Byte string functions, HTML escaping, URL encoding, number formatting, array functions and JSON encoding and parsing, with the PHP aliases and argument orders listed in references/specifications.md
- Literal include, require and their once variants, bare return and exit without an argument

Run a template with build/bhb run FILE. To measure rendering with one parse and fresh request state each time, use build/bhb bench bench/table.bhb --iterations 300.

The entry file’s folder is the application directory. Includes resolve relative to the file containing the statement. BHB parses every referenced .bhb file before rendering and rejects symlinks, paths outside the application and files in data.

User-defined functions, exceptions, file and date functions, SQLite and the local web server are still planned. Unsupported code is refused during parsing.

Blood is very young and changes constantly, so BHB keeps a small first-version scope and adds nothing beyond it until Blood becomes more predictable. Blood's memory-safety checks also have known holes, described in references/blood.md. Do not run templates you do not trust.

## Build

You need macOS on Apple Silicon, or Linux on x86-64 or arm64, with Clang 16 or later (Xcode's command line tools are enough on macOS), curl and git. BHB has only been built and tested on macOS so far.

```sh
bin/setup
bin/blood build --release -o build/bhb
build/bhb run bench/hello.bhb
```

bin/setup downloads the pinned Blood compiler into the project and checks its SHA-256. Blood's caches go to ~/.cache/bhb. bin/setup --source also fetches Blood's source and guides into vendor/, for working on BHB itself.

## Test

The tests need [uv](https://docs.astral.sh/uv/). The second command also needs PHP 8.3 or later with php-cgi: it checks the expectations themselves against the official PHP.

```sh
uv run tests/run.py
uv run tests/run.py --target php
bin/blood test
```

## Where things are

- references/specifications.md: purpose, decisions, scope and open questions (owned by the project owner)
- references/implementations.md: technical design, including the process for keeping up with Blood
- references/tests.yaml: verifiable expectations; cases marked oracle: php must give the same output under the official php command
- references/blood.md: what we know about Blood, why BHB starts from a value-only subset of PHP, and the risks that come with the choice
- src/: the interpreter
- tests/: the test runner, the list of cases that pass today, and BHB's canonical names defined in PHP for the oracle
- bench/: the two benchmarks where BHB aims to beat PHP (cold start, escaped template rendering)
- bin/blood: the only way this project runs Blood; it checks the version pinned in toolchain.yaml and keeps Blood offline

## License

MIT, see LICENSE.


<img width="1200" height="900" alt="bhb_portraits" src="https://github.com/user-attachments/assets/697fb8b8-ab29-41e1-9709-2a8efcac1eb2" />
