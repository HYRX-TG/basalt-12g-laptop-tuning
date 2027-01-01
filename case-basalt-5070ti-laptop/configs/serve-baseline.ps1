# Baseline (production) launch script — Basalt 0.8.0 @ 12G laptop
# decode ~192 tok/s (median), TTFT ~3.0s

$EXE   = "D:\basalt\basalt-v0.8.0-windows-x64\bin\basalt.exe"
$MODEL = "D:\basalt\models\Qwen4-35B-A3B-NVFP4.basalt"
$PY    = "<path-to-python>\python.exe"
$LOG   = "D:\basalt\logs\serve-256k-baseline.log"
$PORT  = 8080

& $EXE serve $MODEL --python $PY `
    "--max-context", "262144