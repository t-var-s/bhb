# Security policy

BHB is an early experiment, not ready for real applications. It limits what a script can reach to protect against mistakes, but it is not yet a safe way to run code you do not trust.

## Report a vulnerability

Report it privately through GitHub: https://github.com/t-var-s/bhb/security/advisories/new

Please do not open a public issue. Include:

- the commit you built, from git rev-parse --short HEAD;
- your operating system and architecture;
- the command you ran and the smallest .bhb file or request that shows the problem;
- what an attacker could do with it.

You will get an acknowledgement, and we will agree together on when to make the problem public. Only the latest commit on main receives fixes.

## In scope

- Escaping the data folder: reading, writing, listing or deleting anything outside it, including through links, races or path tricks.
- Includes that load a file from outside the application folder, from the data folder, or that is not a .bhb file.
- File functions that reach the sqlite folder, or a script that changes, deletes or plants a database.
- bhb serve sending the source of a .bhb file, anything from the data directory, or anything outside the served directory.
- One request seeing or changing another request's state, apart from files and the database.
- Values passed separately to SQL that end up executed as SQL.
- <?= ?> or html_escape failing to escape in HTML text or in a quoted attribute value.
- A request that gets past the limits on steps, time, memory, request size or input fields, apart from the known gap below.
- Request input that crashes or hangs bhb serve or its database processes.
- bin/setup or bin/blood accepting a toolchain whose checksum or version does not match toolchain.yaml.

## Known limits, not vulnerabilities

- Running BHB code you do not trust. Blood's memory-safety checks have known holes, described in references/blood.md. Report a hole in Blood itself to Blood: https://github.com/anomalyco/blood/security/advisories/new
- Escaping inside <script> or <style>, in unquoted attributes or in URLs, where <?= ?> is not meant to be enough.
- A single large database query using more memory than the limit.
- The missing sessions, logins and CSRF protection, in BHB and in the Bloodbook demo.
- Exposing bhb serve or bhb cgi to the internet. bhb serve is a development server on 127.0.0.1, and bhb cgi exists only for benchmarks.
