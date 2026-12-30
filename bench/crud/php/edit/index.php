<?php
$page = 'form';
include '../parts/db.php';

function field_error($key, $label, $value) {
    if (strlen($value) > 160) { return "$label must be at most 160 bytes."; }
    if ($key === 'name' && $value === '') { return 'Enter a name.'; }
    if ($key === 'email') {
        $parts = explode('@', $value);
        if (count($parts) !== 2 || $parts[0] === '' || !str_contains($parts[1], '.') ||
            str_starts_with($parts[1], '.') || str_ends_with($parts[1], '.') || str_contains($value, ' ')) {
            return 'Enter an email like ana@example.org.';
        }
    }
    return '';
}

$editing = isset($_GET['id']);
$contact = ['name' => '', 'company' => '', 'email' => '', 'phone' => ''];
$back = '/';
if ($editing) {
    include '../parts/find.php';
    $back = "/contact/?id=$id";
}
$title = $editing ? 'Edit contact' : 'New contact';
$labels = ['name' => 'Name', 'company' => 'Company', 'email' => 'Email', 'phone' => 'Phone'];
$types = ['name' => 'text', 'company' => 'text', 'email' => 'email', 'phone' => 'tel'];
$errors = [];
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $values = [];
    foreach ($labels as $key => $label) {
        $contact[$key] = $_POST[$key] ?? '';
        $value = trim($contact[$key]);
        $values[] = $value;
        $error = field_error($key, $label, $value);
        if ($error !== '') { $errors[$key] = $error; }
    }
    if (!$errors) {
        if ($editing) {
            $values[] = $id;
            run_query($db, 'UPDATE contacts SET name=?, company=?, email=?, phone=?, revision=revision+1 WHERE id=?', $values);
        } else {
            run_query($db, 'INSERT INTO contacts (name, company, email, phone) VALUES (?, ?, ?, ?)', $values);
            $id = $db->lastInsertId();
        }
        http_response_code(303);
        header("Location: /contact/?id=$id");
        exit;
    }
    http_response_code(422);
}
include '../parts/top.php';
?>
<section class="narrow">
<a class="back" href="<?= htmlspecialchars($back) ?>">← Cancel</a>
<h1><?= htmlspecialchars($title) ?></h1>
<form class="panel editor" method="post" novalidate>
<?php if ($errors): ?><p role="alert">Please correct the marked fields.</p><?php endif; ?>
<?php foreach ($labels as $key => $label): ?>
<label for="<?= htmlspecialchars($key) ?>"><?= htmlspecialchars($label) ?><?php if ($key === 'company' || $key === 'phone'): ?> <span>Optional</span><?php endif; ?></label>
<input id="<?= htmlspecialchars($key) ?>" name="<?= htmlspecialchars($key) ?>" type="<?= htmlspecialchars($types[$key]) ?>" value="<?= htmlspecialchars($contact[$key]) ?>"<?php if ($key === 'email' || $key === 'name'): ?> required<?php endif; ?><?php if (isset($errors[$key])): ?> aria-invalid="true" aria-describedby="<?= htmlspecialchars($key) ?>-error"<?php endif; ?>>
<?php if (isset($errors[$key])): ?><p class="error" id="<?= htmlspecialchars($key) ?>-error"><?= htmlspecialchars($errors[$key]) ?></p><?php endif; ?>
<?php endforeach; ?>
<div class="actions"><button><?= htmlspecialchars($editing ? 'Save changes' : 'Create contact') ?></button><a href="<?= htmlspecialchars($back) ?>">Cancel</a></div>
</form></section>
<?php include '../parts/end.php'; ?>
