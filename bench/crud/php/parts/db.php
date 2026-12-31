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

function digits_only($value, $limit) {
    return $value !== '' && strlen($value) <= $limit && trim($value, '0123456789') === '';
}

function database_unavailable() {
    http_response_code(503);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Bloodbook cannot access the contact database. Please try again later.';
    exit;
}

function run_query($db, $sql, $values, $read = false) {
    try {
        $statement = $db->prepare($sql);
        $statement->execute($values);
        if ($read) { return $statement->fetchAll(PDO::FETCH_ASSOC); }
    } catch (PDOException) {
        database_unavailable();
    }
}

function find_all($db, $sql, $values) {
    return run_query($db, $sql, $values, true);
}

try {
    $db = new PDO('sqlite:' . dirname(__DIR__, 2) . '/data/sqlite/bloodbook.db', options: [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_TIMEOUT => 5,
    ]);
    $db->exec('PRAGMA foreign_keys=ON');
    if (getenv('BLOODBOOK_FULL_FLUSH')) { $db->exec('PRAGMA checkpoint_fullfsync=ON'); }
} catch (PDOException) {
    database_unavailable();
}
