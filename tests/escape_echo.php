<?php
foreach (array_slice($argv, 1) as $path) {
    $tokens = PhpToken::tokenize(file_get_contents($path));
    foreach ($tokens as $i => $token) {
        if ($token->id !== T_OPEN_TAG_WITH_ECHO) {
            continue;
        }
        $token->text .= ' html_escape(';
        $last = $i;
        for ($j = $i + 1; isset($tokens[$j]) && $tokens[$j]->id !== T_CLOSE_TAG; $j++) {
            if (!$tokens[$j]->isIgnorable()) {
                $last = $j;
            }
        }
        if ($tokens[$last]->is(';')) {
            $tokens[$last]->text = ');';
        } else {
            $tokens[$last]->text .= ');';
        }
    }
    file_put_contents($path, implode('', $tokens));
}
