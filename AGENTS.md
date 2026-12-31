# Working on BHB

Start with [README.md](README.md) for what runs today, how to build it and how to try Bloodbook.

- Writing or fixing a .bhb script, page or template? Read the [BHB writing skill](skills/bhb/SKILL.md). Its examples target the current interpreter.
- Calling a BHB function from a Blood program? Read the [embedding skill](skills/bhb-embed/SKILL.md). The interface is experimental and lives in src/embed.blood.
- Changing the interpreter, CLI or server? Follow the project workflow below. BHB programs live in .bhb files. The interpreter is written in Blood.

## Scope and decisions

The owner maintains [specifications.md](references/specifications.md). Edit it only when asked. [Feature development is frozen](references/specifications.md#scope) while Blood stabilizes. Maintain the existing behavior through fixes, Blood upgrades, compatibility work, documentation and tests. Keep application experiments in separate projects. Record new needs for the owner to consider later. Only the owner can reopen the scope.

Use [implementations.md](references/implementations.md) for technical decisions and [tests.yaml](references/tests.yaml) for observable behavior. Keep the two aligned when a decision changes. Keep the behavioral tests independent of Blood internals. Mark cases for the PHP oracle only where the specified behavior agrees with PHP after the harness adaptations.

## Working in Blood

- Run Blood through bin/blood. It checks the project pin and keeps ordinary builds offline. For a fresh checkout follow [Build](README.md#build). For an upgrade follow [the upgrade procedure](references/implementations.md#procedure-for-one-upgrade).
- Read the pinned language guide in vendor/blood/docs/guide and the skill in vendor/blood/skills/blood/SKILL.md before editing Blood code. The upstream project's agent instructions apply to Blood development.
- The parser and preparation pass produce a reusable program. The evaluator creates fresh state for each invocation. Changes to values, calls or control flow should account for live handles across collection, including suspended callers and pending returns. See [Program and request state](references/implementations.md#program-and-request-state).
- When changing a built-in, check src/builtins.blood, tests/polyfill.php, the corresponding cases and the [skill reference](skills/bhb/references/functions.md) together. A built-in that reaches files, the clock, a database or the request also needs its capability in src/effects.blood and src/permissions.blood.
- The interpreter and embedding interface form the bhb package in src/. The command line and server form the bhb.cli package in cli/, at the project root. Items in src/ that cli/ uses must be pub, which does not make them part of the embedding interface.
- When changing the embedding interface, keep src/embed.blood, the example programs in examples/, the embed cases in tests.yaml and the [embedding skill](skills/bhb-embed/SKILL.md) in step. Rebuild every example, since the CLI build does not compile them, then run uv run tests/bloodbook_host.py after building bloodbook_host.main to build/bloodbook-host.
- For suspected Blood bugs, [start the investigation in issues/](references/implementations.md#reporting-issues-upstream). Keep drafts and reproductions local. Posting an issue or comment to GitHub requires explicit authorization. Use the public link for follow-up in tracked documents.

## Verification

Rebuild after changing source. The Python runner uses the existing executable. From the project root, a typical interpreter check is

~~~sh
bin/blood build --release -o build/bhb
bin/blood build --release bhb_host.main -o build/bhb-host
bin/blood test
uv run tests/run.py
~~~

- Pass case ID substrings to tests/run.py for focused checks. Add IDs to tests/implemented.txt as cases pass. Use --target php to check the oracle.
- For PDO changes run the default suite and then --pdo-http, which selects only the PDO cases. For database supervision also run tests/database_processes.py. For path changes run tests/file_access.py. For CRUD changes run uv run bench/crud.py --verify.
- For value or control flow changes use tests/generate.py to compare normal collection and forced collection against PHP. For parser robustness use tests/mutate.py. The [test commands](README.md#test) include seeds and durations.
- Run edited skill examples against BHB and check the documented results. Keep future APIs out of the writing skill.
- On Blood upgrades run the [invocation checks](references/benchmarks.md#invocation-checks). Reserve server throughput and standalone SQLite measurements for specific investigations.
