# Draft issue for Blood

For the owner to post at https://github.com/anomalyco/blood/issues, with the files in bench/sqlite and bench/crud.py attached. Trash this file afterwards.

Title: bsqlite scans about 1.4 to 2 times slower than SQLite, and does not use an index for ordering or counting

I'm comparing bsqlite with SQLite on a small contact directory. The attached standalone benchmark runs without a web server. It measures 100 warm runs of each prepared query on the same database of 10,000 contacts. This is an Apple M4 with macOS 27.3.1, release builds of Blood v0.0.28 and v0.0.26, and SQLite 3.55.0 through Python. Both Blood versions give the same times.

- A search returning 50 contacts ordered by company, name and id takes 2.08 ms in bsqlite and 1.43 ms in SQLite.
- Counting the matches takes 1.87 ms and 1.42 ms.
- SELECT sum(id + revision) FROM contacts takes 0.39 ms and 0.21 ms.

There is an index on (company, name, id). SQLite uses it for the search, which avoids the sort, and as a covering index for the count. When I force SQLite to scan the table, it takes 1.68 ms and 1.63 ms. bsqlite's query_params reports TableScan for all three queries, and EXPLAIN QUERY PLAN is a syntax error.

The filter is instr(lower(name), lower(?)) > 0 OR instr(lower(company), lower(?)) > 0. All results agree between the engines.

Could the planner use the index for the ordering and as a covering index? And is there a way to see the access path of a prepared statement?

To reproduce, run uv run bench/sqlite/run.py.
