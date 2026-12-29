<?php
$rows = [];
for ($i = 0; $i < 1000; $i++) {
    $rows[] = ['id' => $i, 'name' => "Item <$i> & \"friends\"", 'note' => "it's #" . ($i * 7 % 13), 'price' => $i * 1.25];
}
?>
<table>
<?php foreach ($rows as $row): ?>
<tr><td><?= htmlspecialchars($row['id']) ?></td><td><?= htmlspecialchars($row['name']) ?></td><td><?= htmlspecialchars($row['note']) ?></td><td><?= htmlspecialchars(number_format($row['price'], 2)) ?></td></tr>
<?php endforeach; ?>
</table>
