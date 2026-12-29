<?php if (!isset($title)) { http_response_code(404); exit; } ?>
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= htmlspecialchars($title) ?> · Fieldbook</title>
<link rel="stylesheet" href="/style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header><nav class="wrap" aria-label="Main">
<a class="brand" href="/"><svg aria-hidden="true" width="32" height="32" viewBox="0 0 32 32" fill="currentColor"><path d="M2 3h7a6 6 0 0 1 6 6v6H8a6 6 0 0 1-6-6zm28 0v6a6 6 0 0 1-6 6h-7V9a6 6 0 0 1 6-6zM2 17h7a6 6 0 0 1 6 6v6H8a6 6 0 0 1-6-6z"/><circle cx="23.5" cy="23.5" r="6.5" fill="#e69350"/></svg>Fieldbook</a>
<a href="/">Contacts</a>
<a class="button" href="/edit/"><span aria-hidden="true">＋</span> New contact</a>
</nav></header>
<main id="main" class="wrap">
