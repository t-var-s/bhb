<?php if (!isset($title)) { http_response_code(404); exit; } ?>
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= htmlspecialchars($title) ?> · Bloodbook</title>
<link rel="stylesheet" href="/style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header><nav class="wrap" aria-label="Main">
<a class="brand" href="/"><svg aria-hidden="true" width="32" height="32" viewBox="0 0 32 32"><rect x="4" y="2" width="24" height="28" rx="3" fill="currentColor"/><path d="M9 2v28" stroke="#fff" stroke-width="1.5"/><path d="M18.5 7.5c3 4.2 5.5 7 5.5 10.2a5.5 5.5 0 0 1-11 0c0-3.2 2.5-6 5.5-10.2z" fill="#e3152f"/></svg>Bloodbook</a>
<a href="/">Contacts</a>
<a class="button" href="/edit/"><span aria-hidden="true">＋</span> New contact</a>
</nav></header>
<main id="main" class="wrap">
