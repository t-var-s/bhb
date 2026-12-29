<?php
$page = 'directory';
include 'parts/db.php';
include 'parts/list.php';
$title = 'Contacts';
$filter = '?q=' . rawurlencode($q) . '&sort=' . $sort;
$last = $offset + count($rows);
include 'parts/top.php';
?>
<div class="line"><h1>Contacts <small><?= htmlspecialchars(number_format($total)) ?></small></h1>
<a class="subtle" href="/api/<?= htmlspecialchars($filter) ?>&amp;page=<?= htmlspecialchars($number) ?>">View JSON ↗</a></div>
<form class="filters" action="/" method="get" role="search">
<label class="search"><span class="sr">Search by name or company</span>
<svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="8" cy="8" r="6"/><path d="m13 13 5 5"/></svg>
<input type="search" name="q" value="<?= htmlspecialchars($q) ?>" placeholder="Search by name or company"></label>
<label><span class="sr">Sort contacts by</span><select name="sort">
<?php foreach ($orders as $key => $label): ?>
<option value="<?= htmlspecialchars($key) ?>"<?php if ($key === $sort): ?> selected<?php endif; ?>><?= htmlspecialchars($label) ?></option>
<?php endforeach; ?>
</select></label>
<button>Apply</button>
</form>
<?php if ($q !== ''): ?>
<p>Results for “<?= htmlspecialchars($q) ?>” &nbsp; <a href="/">Clear search</a></p>
<?php endif; ?>
<?php if ($rows): ?>
<div class="panel directory">
<table>
<caption class="sr">Contacts, page <?= htmlspecialchars($number) ?></caption>
<thead><tr><th scope="col">Name</th><th scope="col">Company</th><th scope="col">Email</th><th scope="col">Phone</th></tr></thead>
<tbody>
<?php foreach ($rows as $row): ?>
<tr><th scope="row"><a href="/contact/?id=<?= htmlspecialchars($row['id']) ?>"><?= htmlspecialchars($row['name']) ?></a></th><td><?= htmlspecialchars($row['company'] ?: '—') ?></td><td><?= htmlspecialchars($row['email']) ?></td><td><?= htmlspecialchars($row['phone'] ?: '—') ?></td></tr>
<?php endforeach; ?>
</tbody></table>
<nav class="pager" aria-label="Pages">
<span><?= htmlspecialchars(number_format($offset + 1)) ?>–<?= htmlspecialchars(number_format($last)) ?> of <?= htmlspecialchars(number_format($total)) ?></span>
<?php if ($number > 1): ?><a href="<?= htmlspecialchars($filter) ?>&amp;page=<?= htmlspecialchars($number - 1) ?>">← Previous</a><?php endif; ?>
<?php if ($last < $total): ?><a href="<?= htmlspecialchars($filter) ?>&amp;page=<?= htmlspecialchars($number + 1) ?>">Next →</a><?php endif; ?>
</nav></div>
<?php else: ?>
<section class="panel empty"><h2>No contacts here</h2>
<p>Try another search or add a new contact.</p><a href="/">Show all contacts</a></section>
<?php endif; ?>
<?php include 'parts/end.php'; ?>
