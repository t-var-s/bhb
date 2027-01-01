# Bloodbook host

A small Blood web application for Bloodbook's contacts. Blood owns the SQLite database and the HTTP server. Two BHB functions make the decisions you might want to change while it runs:

- [search_plan](rules/search.bhb) decides which page of contacts a list request asks for.
- [propose_edit](rules/edit.bhb) checks an edit form and proposes the change to one contact.

Neither function can reach the database, files or the clock. The host passes them ordinary values and checks what they return before acting on it. The interface they use is [experimental](../../references/implementations.md#embedding).

## Try it

From the project root, after the [README build steps](../../README.md#build), build the application. Create Bloodbook's sample data unless you already did for [Try Bloodbook](../../README.md#try-bloodbook); the seed command refuses to overwrite it.

```sh
bin/blood build --release bloodbook_host.main -o build/bloodbook-host
uv run bench/crud.py --seed bench/crud/data --rows 150
build/bloodbook-host bench/crud/data/sqlite/bloodbook.db examples/bloodbook/rules
```

Use localhost or 127.0.0.1 as the host. Search queries and preview forms accept up to 1,000 fields, counting repeated names. Excess fields give 400.

The second argument is the folder with search.bhb and edit.bhb. Use --port N for another port than 8080 and Ctrl-C to stop. Edits change the sample database, so seed a fresh folder when you want to start over.

### Search

Open http://127.0.0.1:8080/api/?q=Ana. The responses match Bloodbook's /api/ for the same data.

Now change the default order. In examples/bloodbook/rules/search.bhb replace

```php
$sort = $fields['sort'] ?? 'name';
```

with

```php
$sort = $fields['sort'] ?? ($term === '' ? 'name' : 'company');
```

Save and reload the page. A search without a sort key is now ordered by company, without restarting the application. If an edit fails to parse, the application logs the error and keeps serving the previous version.

### Edit a contact

Read a contact, preview a change and apply it.

```sh
curl http://127.0.0.1:8080/contacts/7
curl --data-urlencode 'name=Eli Young' --data-urlencode 'company=Orbit' \
     --data-urlencode 'email=eli.7@example.org' --data-urlencode 'phone=+351 210 000 007' \
     http://127.0.0.1:8080/contacts/7/preview
```

The preview answers with the proposal and the exact difference, and changes nothing.

```json
{"proposal":{"id":7,"revision":0,"changes":{"company":"Orbit"},"notes":[]},"diff":{"company":{"from":"Lumen","to":"Orbit"}}}
```

To apply it, send the proposal back as JSON with the editor role.

```sh
curl -H 'X-Bloodbook-Role: editor' --data '{"id":7,"revision":0,"changes":{"company":"Orbit"},"notes":[]}' \
     http://127.0.0.1:8080/contacts/7/apply
```

The role header stands in for real authentication, which this demo does not have. Keep it on loopback.

## Who does what

**Search.** The host decodes the query string and passes the fields to search_plan as a map of text. It refuses fields written as arrays with status 400, as Bloodbook does. The rule returns a trimmed term, a sort key and a page. The host accepts a UTF-8 term of at most 4,096 bytes, a sort key from name, company and recent, and a page from 1 to 9,999,999. It maps the sort key to its own ORDER BY clause, fixes the page size at 50 and runs two prepared read-only queries.

**Preview.** The host reads the contact and passes it to propose_edit with the submitted form fields. The rule answers either errors by field, which the host returns with status 422, or a proposal with the contact's ID and revision, the changed fields and any notes to add. The host checks the proposal before showing it, and answers 500 and logs the reason when the rule returns something unusable.

**Apply.** The client sends a proposal as JSON. The host checks it again without rerunning the rule. The client is responsible for submitting what the user reviewed. This demo keeps no record of previews and accepts a valid proposal without one. A revision check detects a later edit to the contact. It cannot establish approval.

- Only the editor role may apply. Anyone else gets 403.
- The proposal must give a revision from 0 to 9223372036854775806, name the contact in the URL, change only name, company, email or phone, keep each value UTF-8 within 160 bytes and keep a name, and add at most five nonempty notes of up to 500 bytes. Otherwise 422.
- Within one write transaction the host checks the revision, updates the fields, increments the revision and inserts the notes. If any statement fails, nothing is kept.
- Each note must have a unique body for that contact. The rule receives no note history, so a valid preview can still conflict at apply time. For example, a rule that adds "Company changed from A to B." will repeat the note if the company changes from A to B, back to A and then to B again. Apply returns 409 with error duplicate-note and rolls back the fields, revision and any new notes. Revise the note and preview again.
- A revision mismatch normally returns 409 stale with the current revision. If the revision is exactly one higher and every proposed value and note is already present, the host answers 200 with already_applied and makes no changes. It infers this from the resulting state. It has no history of individual requests.

Search and preview allow 100,000 steps per call. A forbidden file or database operation or a loop that exhausts this budget fails the request. A syntax error on refresh leaves the previous version loaded. A valid edit with an unusable result stays loaded until corrected. Run only trusted rules in this process. A Blood trap can end the host.

## Check it

```sh
uv run tests/bloodbook_host.py
```

The [check](../../tests/bloodbook_host.py) seeds 10,000 contacts and runs this application beside bhb serve with Bloodbook. It compares 17 search requests and edits the search rule while both run. It then previews and applies edits, retries an applied proposal, applies two concurrent proposals, makes a note conflict roll back a change, sends invalid proposals and edits the edit rule, ending with SQLite's integrity check.
