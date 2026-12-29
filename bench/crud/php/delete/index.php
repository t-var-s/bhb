<?php
if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    header('Allow: POST');
    exit;
}
$page = 'delete';
include '../parts/db.php';
include '../parts/find.php';
$db->prepare('DELETE FROM contacts WHERE id = ?')->execute([$id]);
http_response_code(303);
header('Location: /');
