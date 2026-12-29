<?php
$page = 'api';
include '../parts/db.php';
include '../parts/list.php';
header('Content-Type: application/json; charset=utf-8');
echo json_encode(['total' => $total, 'page' => $number, 'contacts' => $rows], JSON_THROW_ON_ERROR);
