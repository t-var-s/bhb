<?php
if (!isset($db)) { http_response_code(404); exit; }
$id = $_GET['id'] ?? '';
$contact = false;
if (digits_only($id, 19)) {
    $contact = find_all($db, 'SELECT id, name, company, email, phone FROM contacts WHERE id = ?', [$id])[0] ?? false;
}
if (!$contact) {
    http_response_code(404);
    $title = 'Contact not found';
    include 'top.php';
    ?>
<section class="panel narrow"><p class="label">404</p><h1>Contact not found</h1>
<p>This contact may have been deleted.</p><a href="/">Return to contacts →</a></section>
<?php
    include 'end.php';
    exit;
}
$id = $contact['id'];
