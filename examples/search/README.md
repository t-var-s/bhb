# Bloodbook search host

A small Blood web application that answers Bloodbook's contact list API. Blood owns the SQLite database and the HTTP server. One BHB function, [search_plan](rules/search.bhb), decides which page of contacts a request asks for. You can edit that function while the application runs.

The interface it uses is [experimental](../../references/implementations.md#embedding).

## Try it

From the project root, after the [README build steps](../../README.md#build), build the application. Create Bloodbook's sample data unless you already did for [Try Bloodbook](../../README.md#try-bloodbook); the seed command refuses to overwrite it.

```sh
bin/blood build --release bloodbook_search.main -o build/bloodbook-search
uv run bench/crud.py --seed bench/crud/data --rows 150
build/bloodbook-search bench/crud/data/sqlite/bloodbook.db examples/search/rules/search.bhb
```

Open http://127.0.0.1:8080/api/?q=Ana. Use --port N for another port and Ctrl-C to stop. The responses match Bloodbook's /api/ for the same data.

Now change the default order. In examples/search/rules/search.bhb replace

```php
$sort = $fields['sort'] ?? 'name';
```

with

```php
$sort = $fields['sort'] ?? ($term === '' ? 'name' : 'company');
```

Save and reload the page. A search without a sort key is now ordered by company, without restarting the application. If an edit fails to parse, the application logs the error and keeps serving the previous version.

## Who does what

- **The host** decodes the query string and passes the fields to the rule as a map of text. It refuses fields written as arrays with status 400, as Bloodbook does.
- **The rule** returns a plan: the trimmed search term, a sort key and a page number. It gets no access to files, the database or the clock, and at most 100,000 steps per request.
- **The host** checks the plan before using it. The term must be UTF-8 text of at most 4,096 bytes, the sort key one of name, company or recent, and the page a whole number from 1 to 9,999,999. Otherwise the request fails with status 500 and the host logs why.
- **The host** maps the sort key to its own ORDER BY clause, fixes the page size at 50 and runs two prepared read-only queries. It never runs SQL from the rule.

A rule that tries to open the database or read a file is refused before it runs. A rule that loops forever stops at the step limit. Both fail the request and leave the host running.

## Check it

```sh
uv run tests/search_host.py
```

The [check](../../tests/search_host.py) seeds 10,000 contacts and runs this application beside bhb serve with Bloodbook. It compares 17 requests, edits the rule while both run, and then tries a syntax error, an unknown sort key, an excessive page, database access and an endless loop before recovering.
