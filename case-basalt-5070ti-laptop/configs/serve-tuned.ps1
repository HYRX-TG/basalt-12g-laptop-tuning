# Tuned launch script (winner config) - Basalt 0.8.0 @ 12G laptop
# decode ~312 tok/s (median, peak 352), TTFT ~1.8s
#
# Changes vs baseline:
#   --kv int8            -> --kv k8v4        (K: exact INT8, V: rotated 4-bit)
#   --kv-resident 20480  -> removed          (incompatible with k8v4)
#   --vram-reserve-mib   -> 256              (expert cache takes the rest of VRAM)
#   --resident-budget-gib -> 99 auto-fit     (RAM-resident experts auto-sized)

$EXE   = 'D:\basalt\basalt-v0.8.0-windows-x64\bin\basalt.exe'
$MODEL = 'D:\basalt\models\Qwen4-35B-A3B-NVFP4.basalt'
$PY    = '<path-to-python>\python.exe'
$LOG   = 'D:\basalt\logs\serve-256k-tuned.log'
$PORT  = 8080

$ARGS = @(
    '--max-context', '262144',
    '--kv', 'k8v4',
    '--max-running', '1',
    '--ple-io', 'direct',
    '--vision', 'dynamic',
    '--resident-budget-gib', '99',
    '--vram-reserve-mib', '256',
    '--ram-reserve-mib', '1024',
    '--port', "$PORT"
)

& $EXE serve $MODEL --python $PY @ARGS *> $LOG
Write-Host "TUNED server starting on port $PORT, log: $LOG"