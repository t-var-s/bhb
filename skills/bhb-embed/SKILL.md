---
name: bhb-embed
description: Call functions in .bhb files from a Blood application through BHB's experimental embedding interface, or try a script as an embedded function with build/bhb-host. Use when a task loads, describes, grants access to, calls or reloads a BHB script from Blood. Writing the .bhb file itself belongs to the bhb skill.
---

# Embed BHB in a Blood application

The interface is experimental and can change. A host loads a .bhb file once, then calls a named function with fresh state for each call. The script receives only its arguments unless the host grants files, a database or the clock. Write the script with the [bhb skill](../bhb/SKILL.md). Use trusted scripts only.

## Try a script without writing Blood

In the BHB checkout, build the example host after the README build steps.

~~~sh
bin/blood build --release bhb_host.main -o build/bhb-host
build/bhb-host describe examples/timeline/rules/timeline.bhb
build/bhb-host call examples/timeline/rules/timeline.bhb timeline '[100, 120, 400]'
~~~

call prints {"value":{"metric":"event_count","buckets":400,"current":[100,120],"previous":[80,100]},"output":"","exited":false}. Arguments are a JSON array. A failure prints FILE:LINE: CATEGORY: MESSAGE on stderr and exits with status 1.

- describe lists each function's parameters and the operations it can reach, including through helpers and includes, with "granted" for those the current options allow.
- lines FILE FUNCTION keeps the script loaded and reads one JSON argument array per line from stdin. It reloads the script before each call when a source file changed and answers each line with one JSON result or {"error": ...}.
- bench FILE FUNCTION ARGS --iterations N times loading, the first call and later calls.
- Grant access with --grant read-files, write-files, database, clock or clock=SECONDS. --root DIR sets the application folder, --data DIR the data folder and --steps N lowers the step limit.

## Set up the host package

Depend on the bhb package in the checkout's src folder. It declares only .Clock, .Stdio, .Fs and .Random, and the dependency must allow its FFI. The command line and server live in a separate package, so a host grants no network, process or scheduler access. The host provides std.os.Libc, which needs ffi: Ffi {}, and std.sys.Host, which needs .Env. Use only the items documented here and bhb.Directory. Other public bhb items serve the command line and can change at any time.

~~~blood
Package {
    name: "timeline_host"
    entry: "timeline_host.main"
    src: "src"
    caps: [.Env, .Clock, .Stdio, .Fs, .Random]
    ffi: Ffi {}
    deps: [
        Dep { name: "bhb", source: .Path { path: "../../src" }, caps: [.Clock, .Stdio, .Fs, .Random], allow_ffi: true }
    ]
}
~~~

Add the package to the members of workspace.blood. This is [examples/timeline](../../examples/timeline/src/main.blood), which loads a rule, calls it twice and checks the shape of one field before using it.

~~~blood
namespace timeline_host

@derive(Copy)
priv struct Range { start: i64, end: i64 }

priv fn unexpected(message: str) -> bhb.Diagnostic {
    bhb.Diagnostic { file: "timeline.bhb", line: 0, category: "unexpected-result", message: message.clone() }
}

// The script can be edited at any time, so check the shape of everything it returns before using it.
priv fn previous_period(script: bhb.Script, from: i64, to: i64, width: i64) -> Range needs { std.sys.Clock, std.os.Libc } fails { bhb.Diagnostic } {
    let outcome = bhb.invoke(script, "timeline", [.Int(from), .Int(to), .Int(width)])?
    let .Some(.List(bounds)) = bhb.value_at(outcome.value, "previous") else { fail unexpected("previous is not a list") }
    let .Some(.Int(start)) = bounds.get_cloned(0) else { fail unexpected("previous needs an integer start") }
    let .Some(.Int(end)) = bounds.get_cloned(1) else { fail unexpected("previous needs an integer end") }
    if bounds.len() != 2 || start > end || end > from { fail unexpected("previous must be two ordered bounds ending by $from") }
    Range { start, end }
}

pub fn main() -> u8 {
    provide { std.sys.Host, std.os.Libc, std.sys.FsSys } {
        let path = std.sys.Env.arg(0) ?? "examples/timeline/rules/timeline.bhb"
        let result = try {
            let script = bhb.load(path, bhb.Options { steps: 100_000 })?
            let range = previous_period(script, 100, 120, 400)?
            let outcome = bhb.invoke(script, "timeline", [.Int(100), .Int(120), .Int(1200)])?
            "previous period ${range.start}..${range.end}, ${bhb.json(outcome.value)?}\n"
        } catch {
            d => {
                std.sys.Stdio.eprintln(bhb.format_diagnostic(d))
                return 1
            },
        }
        std.sys.Stdio.write_out(result) catch { std.sys.IoError { .. } => return 1 }
    }
    0
}
~~~

From the checkout root, bin/blood build --release timeline_host.main -o build/timeline-host and then build/timeline-host print previous period 80..100, {"metric":"event_count","buckets":800,"current":[100,120],"previous":[80,100]}.

## Keep data in the host

The preferred pattern is a host that owns its data and services and asks the script for a decision. [examples/search](../../examples/search/README.md) serves Bloodbook's contact list from Blood. It passes the query fields to search_plan as a map, checks the returned term, sort key and page, and runs its own prepared SQLite queries. The rule needs no grants, and an edit takes effect on the next request. Start there before granting a script files or a database.

## Call functions

- bhb.load(path, options) parses the file and its literal includes once. Includes resolve against the including file and must stay inside the application folder, which is the file's folder unless Options.root names another one. With a root, path is relative to it, so a page in a subfolder can include ../parts. A parse error fails here.
- bhb.invoke(script, name, args) runs the file's top level, then calls the function. Names are case-insensitive. An empty name runs only the top level, as for a template file. The outcome has value, output and exited. Output from echo and template text is collected separately from the return value, so a template can print and return null while a rule returns a bool.
- bhb.invoke_with_database works the same way and opens SQLite in the data folder when the grants include database. It links SQLite into the host and needs std.sys.Fs and bhb.Directory, which main must provide. Plain invoke refuses scripts that reach new PDO. SQLite changes the working directory of the whole process during the call, so avoid it in a host with threads. Prefer letting the host own SQLite and pass rows to the script.
- Each call starts with fresh variables, an empty output buffer and the full budget, even after a failure. Files and databases can keep changes.
- bhb.refresh(mut script) reloads when the entry or an included file changed and returns whether it did. If the new version fails to parse, the old one stays in place and refresh fails with the diagnostic.

## Convert values

- Build arguments with bhb.Data: .Null, .Bool, .Int, .Float, .Text with bytes, .List and .Map with bhb.Entry { key, value }. bhb.text("…") makes text from a str. Keys are .Int or .Text, and text keys such as "7" become integers as in PHP.
- A returned array is a List when its keys are 0, 1, 2 and so on, otherwise a Map in its original order. bhb.value_at(data, "key") reads one entry. bhb.json encodes like json_encode, and bhb.parse_json decodes like json_parse.
- Exceptions and PDO handles cannot be returned. Nesting stops at 512 levels. Conversion costs about 1 µs per row of five fields, so pass the fields the rule needs and keep large aggregations in SQLite.

## Grant access and handle failures

- Options { root, data, grants, steps } controls access. data is the data folder, relative to the application folder unless absolute. Grants { read_files, write_files, database, time } is all false and time: .Denied by default. Writing files does not imply reading them. time can be .System or .Fixed(seconds). SQLite's date functions see the same time, and 1970 when time is denied. steps can lower the budget of 20 million.
- Embedded scripts never see an HTTP request. $_GET, header and similar functions are refused.
- The top level runs before every call, so a page whose top level reads $_GET or opens a database cannot have even its pure functions called. Move the functions to a file without request handling and include it from the page.
- Before running, invoke refuses an operation reachable from the top level or the called function that the grants do not cover, even in an unreachable branch. It fails with permission-denied at the operation's source line, so nothing is printed, read or changed. Each operation is checked again when it runs. A date call with a timestamp variable reads the clock only when the timestamp is null and is checked then.
- A refusal at run time, a limit or an uncaught exception can end a call after it wrote files or committed database changes with the access it had. Nothing is rolled back except an open transaction. Grant writes only to scripts whose partial work is acceptable, or have the script return a proposal and apply it in the host.
- bhb.describe(script) returns the files, each function's parameters and the uses it can reach, each marked granted or not. It is the place to learn what a script needs before deciding on grants. Describing grants nothing.
- Failures arrive as bhb.Diagnostic { file, line, category, message }. bhb.format_diagnostic gives FILE:LINE: CATEGORY: MESSAGE. Line 0 has no source location. Common categories are permission-denied, unknown-function, argument-count, uncaught-exception, step-limit, memory-limit and type-error. The [tests.yaml](../../references/tests.yaml) error categories explain the rest.
- Validate every returned value before acting on it. The script can change while the host runs, so check types, list lengths and ranges with get_cloned or value_at instead of indexing, and turn an unexpected shape into your own error. Indexing past the end of a Vec traps and ends the host. A script that proposes records to change should return IDs and expected revisions, and the host should check permission and freshness before applying them.

## Verify

Build the host and run it against sample inputs, an empty input, an ungranted operation and a failing call. In the BHB checkout, uv run tests/run.py embed runs the embedding cases in tests.yaml through build/bhb-host. A memory error in Blood can still end the host process, so keep generated or untrusted code out of a long-running host.
