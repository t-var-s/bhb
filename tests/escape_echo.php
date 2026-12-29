<?php
function open_as_php(string $source): string
{
    $searched = 0;
    while (preg_match('/<\?bhb(?=[ \t\r\n]|\z)/i', $source, $match, PREG_OFFSET_CAPTURE, $searched)) {
        $tag = $match[0][1];
        foreach (PhpToken::tokenize($source) as $token) {
            if ($token->id === T_INLINE_HTML && $token->pos <= $tag && $tag < $token->pos + strlen($token->text)) {
                $source = substr_replace($source, '<?php', $tag, 5);
            }
        }
        $searched = $tag + 5;
    }
    return $source;
}

foreach (array_slice($argv, 1) as $path) {
    $tokens = PhpToken::tokenize(open_as_php(file_get_contents($path)));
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
