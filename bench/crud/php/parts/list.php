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
if ($number === '' || strlen($number) > 7 || trim($number, '0123456789') !== '' || $number < 1) {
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
$count = $db->prepare('SELECT count(*) AS total FROM contacts' . $where);
$count->execute($params);
$total = $count->fetch(PDO::FETCH_ASSOC)['total'];
$count->closeCursor();
$offset = ($number - 1) * $limit;
$list = $db->prepare('SELECT id, name, company, email, phone FROM contacts' . $where . ' ORDER BY ' . $order . ' LIMIT ? OFFSET ?');
$params[] = $limit;
$params[] = $offset;
$list->execute($params);
$rows = $list->fetchAll(PDO::FETCH_ASSOC);
