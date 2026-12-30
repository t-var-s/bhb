<?php
if (!isset($page)) { http_response_code(404); exit; }
foreach ([$_GET, $_POST] as $fields) {
    foreach ($fields as $value) {
        if (is_array($value)) { http_response_code(400); exit; }
    }
}
if ($_SERVER['REQUEST_METHOD'] === 'POST' && ($_SERVER['HTTP_SEC_FETCH_SITE'] ?? '') === 'cross-site') {
    http_response_code(403);
    exit;
}
$db = new PDO('sqlite:' . dirname(__DIR__, 2) . '/data/bloodbook.db', options: [
    PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    PDO::ATTR_TIMEOUT => 5,
]);
$db->exec('PRAGMA foreign_keys=ON');
if (getenv('BLOODBOOK_FULL_FLUSH')) { $db->exec('PRAGMA checkpoint_fullfsync=ON'); }
