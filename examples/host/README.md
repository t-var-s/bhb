# Example embedding host

bhb-host is a small Blood program that uses only BHB's public [embedding interface](../../references/implementations.md#embedding). It lets people and agents try a .bhb file as an embedded function from the shell, without writing Blood. The interface is experimental.

Build it from the project root after the [README build steps](../../README.md#build).

```sh
bin/blood build --release bhb_host.main -o build/bhb-host
```

## Commands

```sh
build/bhb-host describe FILE [OPTIONS]
build/bhb-host call FILE FUNCTION [ARGS] [OPTIONS]
build/bhb-host lines FILE FUNCTION [OPTIONS]
build/bhb-host bench FILE FUNCTION [ARGS] --iterations N [OPTIONS]
```

- describe prints the files, functions, parameters and reachable operations as JSON.
- call passes ARGS, a JSON array that defaults to [], and prints {"value": ..., "output": "...", "exited": false}.
- lines keeps the script loaded. Each line on standard input is a JSON array of arguments and each answer is one line of JSON, either a result or {"error": {"file", "line", "category", "message"}}. Before each call it reloads the script if the entry file or an include changed. A failed reload answers with the error and keeps the previous version for later calls.
- bench times loading, the first call and later calls.

Options grant access, which is denied by default.

- --grant read-files, --grant write-files, --grant clock or --grant clock=SECONDS for a fixed time. Embedded scripts never get a database.
- --root DIR for the application folder that includes must stay inside. FILE is then relative to DIR, so a page in a subfolder can include shared parts. Without it the application folder is the folder of FILE.
- --data DIR for the data folder, relative to the application folder unless absolute
- --steps N to lower the step limit of 20 million

A diagnostic goes to standard error as FILE:LINE: CATEGORY: MESSAGE with exit status 1. Usage errors exit with status 2.

## Example

```sh
build/bhb-host call examples/timeline/rules/timeline.bhb timeline '[100, 120, 400]'
```

```json
{"value":{"metric":"event_count","buckets":400,"current":[100,120],"previous":[80,100]},"output":"","exited":false}
```

The embedding cases in [tests.yaml](../../references/tests.yaml) run through lines, including edits between calls. The [embedding skill](../../skills/bhb-embed/SKILL.md) explains how to call the same interface from your own Blood program.
