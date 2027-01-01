<?php
// Defines BHB canonical names that PHP lacks so tests.yaml cases marked oracle: php can run under the official php command.
// The list must match BHB's built-in table (references/implementations.md, Interpreter shape).

function str_length(string $s): int { return strlen($s); }
function str_slice(string $s, int $start, ?int $length = null): string { return substr($s, $start, $length); }
function str_replace_all(string $s, string $search, string $replace): string { return str_replace($search, $replace, $s); }
function str_lower(string $s): string { return strtolower($s); }
function str_upper(string $s): string { return strtoupper($s); }
function str_trim(string $s, ?string $characters = null): string { return $characters === null ? trim($s) : trim($s, $characters); }
function str_trim_start(string $s, ?string $characters = null): string { return $characters === null ? ltrim($s) : ltrim($s, $characters); }
function str_trim_end(string $s, ?string $characters = null): string { return $characters === null ? rtrim($s) : rtrim($s, $characters); }
function str_split_by(string $s, string $separator): array { return explode($separator, $s); }

function html_escape(mixed $value): string { return htmlspecialchars((string) $value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
function url_encode(string $s): string { return rawurlencode($s); }

function array_count(array $a): int { return count($a); }
function array_contains(array $a, mixed $value): bool { return in_array($value, $a, true); }
function array_has_key(array $a, int|string $key): bool { return array_key_exists($key, $a); }
function array_join(array $a, string $glue): string { return implode($glue, $a); }
function array_sorted(array $a): array { sort($a); return $a; }
function array_sorted_by_key(array $a): array { ksort($a); return $a; }

function json_parse(string $s): array|string|int|float|bool|null { return json_decode($s, true, 512, JSON_THROW_ON_ERROR); }

function file_delete(string $path): bool { return unlink($path) ?: throw new RuntimeException("cannot delete $path"); }

function request_body(): string { return file_get_contents('php://input'); }

function int_parse(mixed $text): int {
    if (is_int($text)) { return $text; }
    if (is_array($text)) { throw new TypeError("int_parse cannot parse an array"); }
    if (is_string($text) && preg_match('/^[+-]?[0-9]+$/D', $text)) {
        $digits = ltrim($text, '+-0');
        if ($digits === '') { return 0; }
        $canonical = ($text[0] === '-' ? '-' : '') . $digits;
        if ((string) (int) $canonical === $canonical) { return (int) $canonical; }
    }
    throw new ValueError("int_parse expects a signed 64-bit decimal integer");
}
