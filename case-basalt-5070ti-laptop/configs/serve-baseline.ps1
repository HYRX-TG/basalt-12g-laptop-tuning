# Baseline (production) launch script - Basalt 0.8.0 @ 12G laptop
# decode ~192 tok/s (median), TTFT ~3.0s

$EXE   = 'D:\basalt\basalt-v0.8.0-windows-x64\bin\basalt.exe'
$MODEL = 'D:\basalt\models\Qwen4-35B-A3B-NVFP4.basalt'
$PY    = '<path-to-python>\python.exe'
$LOG   = 'D:\basalt\logs\serve-256k-baseline.log'
$PORT  = 8080

$ARGS = @(
    '--max-context', '262144',
    '--kv', 'int8',
    '--max-running', '1',
    '--kv-resident', '20480',
    '--ple-io', 'direct',
    '--vision', 'dynamic',
    '--resident-budget-gib', '7',
    '--ram-reserve-mib', '1024',
    '--port', "$PORT"
)

& $EXE serve $MODEL --python $PY @ARGS *> $LOG
Write-Host "Baseline server starting on port $PORT, log: $LOG"