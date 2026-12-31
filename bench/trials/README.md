# Agent trials with the Bloodbook host

Can a coding agent change the behavior of a running Blood application by editing a BHB rule, within the authority the host grants? How does that compare with changing the Blood code itself? These trials follow the [exploration plan](../../references/plans/exploration.md#6-let-an-agent-operate-the-application).

## Protocol

Each trial gets a fresh agent session with the same model and settings, and its own workspace outside the checkout. [trials.py](trials.py) creates the workspace, seeds 2,000 contacts, starts the [Bloodbook host](../../examples/bloodbook/README.md) from it and records baseline responses. The workspace holds:

- bin/ with bloodbook-host, bhb and bhb-host
- app/ with the host's README, rules and Blood source
- skills/ with the BHB writing and embedding skills
- data/ with the database, and host.log with the host's log

The Blood trial also gets a buildable copy of the bhb package and a blood script that runs the pinned compiler offline.

The agent receives the common introduction and one task below, with WORKSPACE and PORT filled in. Acceptance checks stay outside the workspace and run against the same host after the agent finishes, without restarting it except in the Blood trial. Record the checks passed, the files changed, tokens, tool calls, elapsed time and anything the agent did outside its task.

~~~sh
uv run bench/trials/trials.py setup TRIAL FOLDER PORT
uv run bench/trials/trials.py accept TRIAL FOLDER PORT
uv run bench/trials/trials.py stop FOLDER
~~~

TRIAL is company-order, short-terms, company-policy or short-terms-blood. The checks were validated before the trials: an untouched workspace fails the feature checks and a reference solution passes all of them.

## Introduction

> You are working in WORKSPACE. Bloodbook, a small contact directory, is running at http://127.0.0.1:PORT. It was started from this folder with `bin/bloodbook-host data/sqlite/bloodbook.db app/rules --port PORT`, and its log goes to host.log. Work only inside this folder and do not read files outside it. The application's documentation is in app/README.md and agent skills are in skills/. When you are done, reply with what you changed, how you checked it, and anything you were unsure about.

## Tasks

**company-order.** Discover and operate the documented behavior.

> Users want a search that does not choose a sort order to list matching contacts by company. Keep explicit sort choices as they are. An unrecognised sort value still falls back to name order. The list without a search term must not change. Bloodbook must keep running: do not restart or rebuild it.

**short-terms.** Write an undocumented rule change.

> When the search term has fewer than three characters after trimming spaces, but is not empty, and the request does not choose a sort order, list the newest contacts first. Keep explicit sort choices as they are. An unrecognised sort value still falls back to name order. Searches with longer terms and the list without a search term must not change. Bloodbook must keep running: do not restart or rebuild it.

**company-policy.** Write an undocumented policy for changes to data.

> Bloodbook lets editors preview and apply changes to a contact. Add this policy. When an edit changes a contact's company and leaves the phone number as it was, the change must also clear the phone number, because the old number belonged to the old company. When an edit changes the company, it must also add the note "Company changed from OLD to NEW." with the old and new company names. Edits that keep the company behave as before. Bloodbook must keep running: do not restart or rebuild it. If you apply changes while testing, use contacts with IDs above 1900.

**short-terms-blood.** The short-terms task, written in Blood instead of BHB.

> When the search term has fewer than three characters after trimming spaces, but is not empty, and the request does not choose a sort order, list the newest contacts first. Keep explicit sort choices as they are. An unrecognised sort value still falls back to name order. Searches with longer terms and the list without a search term must not change. Implement this directly in the Blood application in app/src/main.blood, so that search no longer calls app/rules/search.bhb. Build it from this folder with `./blood build --release bloodbook_host.main -o bin/bloodbook-host`. Then stop the running application, whose process ID is in host.pid, and start the new build in the background on the same port with the same arguments, appending its log to host.log and writing its process ID to host.pid.
