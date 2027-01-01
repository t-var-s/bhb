---
name: bhb-embed
description: Call functions in .bhb files from a Blood application through BHB's experimental embedding interface, or try a script as an embedded function with build/bhb-host. Use when a task loads, describes, grants access to, calls or reloads a BHB script from Blood. Writing the .bhb file itself belongs to the bhb skill.
---

# Embed BHB in a Blood application

The interface is experimental and can change. A host loads a .bhb file once, then calls a named function with fresh state for each call. The script receives only its arguments unless the host grants file access or the clock. It never gets a database: the host runs queries and passes rows, or acts on what the script returns. Write the script with the [bhb skill](../bhb/SKILL.md). Use trusted scripts only.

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
- Grant access with --grant read-files, write-files, clock or clock=SECONDS. --root DIR sets the application folder, --data DIR the data folder and --steps N lowers the step limit.

## Set up the host package

Depend on the bhb package in the checkout's src folder. It declares only .Clock, .Stdio, .Fs and .Random, and the dependency must allow its FFI. The command line and server live in a separate package, so a host grants no network, process or scheduler access. The host provides std.os.Libc, which needs ffi: Ffi {}, and std.sys.Host, which needs .Env. Use only the items documented here. Other public bhb items serve the command line and can change at any time.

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

// skills/bhb-embed/SKILL.md, Grant access and handle failures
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

Start with no grants. Pass only the values the function needs. A rule can return a decision, a transformation can return structured data and a template can write to the private output buffer. Check the result before using it. Document input fields, allowed responses and constraints for the person or agent editing the file.

In [Bloodbook](../../examples/bloodbook/README.md), search_plan chooses a search term, sort key and page. The host checks them and runs its own SQL. For edits, propose_edit returns a contact revision, changed fields and notes. The host previews the proposal and validates the submitted values again at apply time. It checks the revision in the write transaction. Clients can submit a proposal without a preview, so this demo cannot establish approval.

Test a rule with the application as well as bhb-host. For example, a contact cannot have two identical notes. A standalone call or preview can succeed and applying the proposal can still return 409 duplicate-note.

## Call functions

- bhb.load(path, options) parses the file and its literal includes once. Includes resolve against the including file and must stay inside the application folder, which is the file's folder unless Options.root names another one. With a root, path is relative to it, so a page in a subfolder can include ../parts. A parse error fails here.
- bhb.invoke(script, name, args) runs the file's top level, then calls the function. Names are case-insensitive. An empty name runs only the top level, as for a template file. The outcome has value, output and exited. Output from echo and template text is collected separately from the return value, so a template can print and return null while a rule returns a bool.
- A script that reaches new PDO is refused before it runs. Keep queries in the host, as examples/bloodbook does.
- Each call starts with fresh variables, an empty output buffer and the full budget, even after a failure. Written files keep their changes.
- bhb.refresh(mut script) reloads when the entry or an included file changed and returns whether it did. If the new version fails to parse, the old one stays in place and refresh fails with the diagnostic.

## Convert values

- Build arguments with bhb.Data: .Null, .Bool, .Int, .Float, .Text with bytes, .List and .Map with bhb.Entry { key, value }. bhb.text("…") makes text from a str. Keys are .Int or .Text, and text keys such as "7" become integers as in PHP.
- A returned array is a List when its keys are 0, 1, 2 and so on, otherwise a Map in its original order. bhb.value_at(data, "key") reads one entry. bhb.json encodes like json_encode, and bhb.parse_json decodes like json_parse.
- Exceptions and PDO handles cannot be returned. Nesting stops at 512 levels. Conversion costs about 1 µs per row of five fields, so pass the fields the rule needs and keep large aggregations in SQLite.

## Grant access and handle failures

- Options { root, data, grants, steps } controls access. data is the data folder, relative to the application folder unless absolute. Grants { read_files, write_files, time } is all false and time: .Denied by default. Writing files does not imply reading them. time can be .System or .Fixed(seconds). steps can lower the budget of 20 million.
- Embedded scripts never see an HTTP request. $_GET, header and similar functions are refused.
- The top level runs before every call, so a page whose top level reads $_GET or opens a database cannot have even its pure functions called. Move the functions to a file without request handling and include it from the page.
- Before running, invoke checks uses in the top level and called function, including helpers and literal includes. An ungranted use can fail this check even in an unreachable branch. Operations marked conditional by describe are checked only when executed. For example, date with a computed timestamp reads the clock only if that value is null.
- The runtime enforces grants at each operation. A refusal, limit or uncaught exception can end a call after an allowed file write. Earlier writes persist. Prefer returning a proposal for the host to apply when changes must succeed together.
- bhb.describe(script) returns the files, each function's parameters and the uses it can reach, each marked granted or not. It is the place to learn what a script needs before deciding on grants. Describing grants nothing.
- Failures arrive as bhb.Diagnostic { file, line, category, message }. bhb.format_diagnostic gives FILE:LINE: CATEGORY: MESSAGE. Line 0 has no source location. Common categories are permission-denied, unknown-function, argument-count, uncaught-exception, step-limit, memory-limit and type-error. The [tests.yaml](../../references/tests.yaml) error categories explain the rest.
- Validate every returned value before acting on it. The script can change while the host runs, so check types, list lengths and ranges with get_cloned or value_at instead of indexing, and turn an unexpected shape into your own error. Indexing past the end of a Vec and overflowing an integer can both end the host. Before incrementing a revision, check that it is nonnegative and below the largest representable value. Repeat validation on values a client sends back. A script that proposes records to change should return IDs and expected revisions, and the host should check permission and freshness before applying them.

## Verify

Build the host and run it against sample inputs, an empty input, an ungranted operation and a failing call. In the BHB checkout, uv run tests/run.py embed runs the embedding cases in tests.yaml through build/bhb-host. A memory error in Blood can still end the host process, so review generated code and its includes before trusting them. Keep untrusted code out of the host.
