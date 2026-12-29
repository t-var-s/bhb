<?php
if (!isset($db)) { http_response_code(404); exit; }
$id = $_GET['id'] ?? '';
$contact = false;
if ($id !== '' && strlen($id) <= 19 && trim($id, '0123456789') === '') {
    $find = $db->prepare('SELECT id, name, company, email, phone FROM contacts WHERE id = ?');
    $find->execute([$id]);
    $contact = $find->fetch(PDO::FETCH_ASSOC);
    $find->closeCursor();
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
