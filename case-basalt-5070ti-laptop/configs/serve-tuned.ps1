# Tuned launch script (winner config) - Basalt 0.8.0 @ 12G laptop
# decode ~220-310 tok/s short ctx (clean peak 312), ~120-250 tok/s long ctx
#
# Changes vs baseline:
#   --kv int8            -> --kv k8v4        (K: exact INT8, V: rotated 4-bit)
#   --kv-resident 20480  -> removed          (incompatible with k8v4)
#   --vram-reserve-mib   -> 256              (expert cache takes the rest of VRAM)
#   --resident-budget-gib -> 7 FIXED         (2027-01-01 rev2: auto-fit 99 grabbed all
#                         free RAM at startup; when background apps (chat UI, browser)
#                         later took ~2GB back, experts spilled and the 1GB RAM guard
#                         killed in-flight requests. Fixed 7GB leaves real headroom:
#                         costs ~6% short-ctx decode, buys stability + working long ctx.)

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
    '--resident-budget-gib', '7',
    '--vram-reserve-mib', '256',
    '--ram-reserve-mib', '1024',
    '--port', "$PORT"
)

& $EXE serve $MODEL --python $PY @ARGS *> $LOG
Write-Host "TUNED server starting on port $PORT, log: $LOG"