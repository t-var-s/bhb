# Security policy

BHB is experimental. Run only scripts you trust, including code written by an agent. Review the script and its includes before running it. [Blood's ownership checks have known gaps](../references/blood.md#risks-accepted-by-choosing-blood), so BHB cannot safely run arbitrary untrusted code.

Even a trusted script can receive untrusted input. We want to hear when BHB gives a script access it should lack, treats data as code or lets one invocation interfere with another.

## Report privately

[Report a vulnerability to BHB](https://github.com/t-var-s/bhb/security/advisories/new). Please keep the details out of public issues. If you are unsure whether a problem belongs here, report it privately.

Include the commit from git rev-parse --short HEAD, your operating system and architecture, and the smallest example you can provide using synthetic data. Tell us how you ran it, which restriction you expected to hold and what the failure exposed or allowed. For a problem involving repeated calls, include the order of inputs and any failure between calls.

We will acknowledge your report and agree with you on when to disclose it. Only the latest commit on main receives fixes. For a vulnerability in Blood itself that you can reproduce independently, [report privately to Blood](https://github.com/anomalyco/blood/security/advisories/new).

## What to report

- **Script access.** File operations escape the data directory or reach SQLite files directly, including through links or races. An include loads code outside the application, from the data directory or from a file other than a .bhb file. A script can access the network, start another program or read the host's environment.
- **Isolation between calls.** A later call inherits private input, variables, buffered output, a database handle or an unfinished transaction, even after an error. File writes and committed database changes can persist by design.
- **Data treated as code.** BHB accepts external input as SQL source, executes a bound value as SQL, or fails to escape HTML text or a quoted attribute value through <?= ?> or html_escape.
- **Execution limits and failures.** Input bypasses a [documented limit](../references/implementations.md#limits), causes memory corruption, or crashes or stalls the caller, local server or database processes.
- **Local serving.** A request exposes .bhb source, the data directory or files outside the served directory.
- **Toolchain integrity.** bin/setup accepts a download with the wrong checksum or bin/blood accepts a compiler version that differs from the project pin.

## Embedding experiments

There is no public embedding API yet. The [exploration plan](../references/plans/exploration.md#3-separate-computation-from-access-to-the-host) describes permissions we want to test. If a prototype enforces a restriction and you can bypass it, include the host setup and the permissions granted for each call. For example, a call denied database access might reuse a handle from a previous call that had access.

A script's description of what it needs does not grant permission. The host must enforce access when it performs an operation. Missing capabilities in a proposed design belong in the exploration discussion.

## Known limits

- bhb serve and Bloodbook are for local development. They lack authentication, sessions and CSRF protection. Keep them off the public internet.
- HTML escaping does not validate URLs or cover inline scripts, styles or unquoted attributes. Raw echo deliberately leaves output unchanged.
- A single SQLite query can exceed the interpreter's memory estimate. Keep the data directory private and stop the server before replacing or repairing a database. [Reused connections](../references/implementations.md#database-processes) can miss damage to an open file.
