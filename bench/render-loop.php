<?php
function render(string $file): string
{
    ob_start();
    include $file;
    return ob_get_clean();
}

$file = $argv[1];
$iterations = (int) ($argv[2] ?? 200);
$bytes = strlen(render($file));
$start = hrtime(true);
for ($iteration = 0; $iteration < $iterations; $iteration++) {
    render($file);
}
$perRender = (hrtime(true) - $start) / $iterations / 1e6;
printf("%.3f ms per render, %d bytes, %d iterations\n", $perRender, $bytes, $iterations);
