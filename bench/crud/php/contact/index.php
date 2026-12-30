<?php
$page = 'contact';
include '../parts/db.php';
include '../parts/find.php';
$note = '';
$error = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $note = $_POST['body'] ?? '';
    if (trim($note) === '' || strlen($note) > 2000) {
        $error = 'Enter a note of up to 2,000 bytes.';
        http_response_code(422);
    } else {
        try {
            $db->prepare('INSERT INTO notes (contact_id, body) VALUES (?, ?)')->execute([$id, trim($note)]);
            http_response_code(303);
            header("Location: /contact/?id=$id");
            exit;
        } catch (PDOException $e) {
            if ($e->getCode() !== '23000' || !str_contains($e->getMessage(), 'UNIQUE')) {
                database_unavailable();
            }
            $error = 'This note is already saved for this contact.';
            http_response_code(409);
        }
    }
}
$entries = find_all($db, 'SELECT body FROM notes WHERE contact_id = ? ORDER BY id DESC', [$id]);
$title = $contact['name'];
include '../parts/top.php';
?>
<a class="back" href="/">← All contacts</a>
<div class="line"><h1><?= htmlspecialchars($title) ?></h1><a class="button" href="/edit/?id=<?= htmlspecialchars($id) ?>">Edit contact</a></div>
<div class="columns">
<section class="panel"><h2>Details</h2>
<dl>
<dt>Company</dt><dd><?= htmlspecialchars($contact['company'] ?: '—') ?></dd>
<dt>Email</dt><dd><a href="mailto:<?= htmlspecialchars($contact['email']) ?>"><?= htmlspecialchars($contact['email']) ?></a></dd>
<dt>Phone</dt><dd><?= htmlspecialchars($contact['phone'] ?: '—') ?></dd>
</dl>
<details><summary>Delete contact</summary>
<p>This will permanently delete the contact and all their notes.</p>
<form action="/delete/?id=<?= htmlspecialchars($id) ?>" method="post"><button class="danger">Delete permanently</button></form>
</details></section>
<section class="panel"><h2>Notes <small><?= htmlspecialchars(count($entries)) ?></small></h2>
<form method="post">
<label for="body" class="sr">New note</label>
<textarea id="body" name="body" rows="3" placeholder="Add a note…" required><?= htmlspecialchars($note) ?></textarea>
<?php if ($error): ?><p role="alert"><?= htmlspecialchars($error) ?></p><?php endif; ?>
<button>Add note</button></form>
<?php foreach ($entries as $entry): ?>
<p class="note"><?= htmlspecialchars($entry['body']) ?></p>
<?php endforeach; ?>
</section></div>
<?php include '../parts/end.php'; ?>
