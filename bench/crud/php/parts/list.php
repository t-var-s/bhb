<?php
if (!isset($db)) { http_response_code(404); exit; }
$q = trim($_GET['q'] ?? '');
$sort = $_GET['sort'] ?? 'name';
$orders = ['name' => 'Name A–Z', 'company' => 'Company A–Z', 'recent' => 'Newest first'];
if (!isset($orders[$sort])) { $sort = 'name'; }
$order = match ($sort) {
    'company' => 'company, name, id',
    'recent' => 'id DESC',
    default => 'name, id',
};
$number = $_GET['page'] ?? '1';
if (!digits_only($number, 7) || $number < 1) {
    $number = '1';
}
$number = $number + 0;
$limit = 50;
$where = '';
$params = [];
if ($q !== '') {
    $where = ' WHERE instr(lower(name), lower(?)) > 0 OR instr(lower(company), lower(?)) > 0';
    $params = [$q, $q];
}
$total = find_all($db, 'SELECT count(*) AS total FROM contacts' . $where, $params)[0]['total'];
$offset = ($number - 1) * $limit;
$params[] = $limit;
$params[] = $offset;
$rows = find_all($db, 'SELECT id, name, company, email, phone FROM contacts' . $where . ' ORDER BY ' . $order . ' LIMIT ? OFFSET ?', $params);
