#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Closed-source engine param sweep: blind-punch the exposed flag surface.

Each arm: stop server -> start with arm flags -> wait health -> two-stage
warmup -> N x standard bench -> incremental JSON write (crash-safe).

Edit the CONFIG block, adjust ARMS per round, then:
    python sweep.py
"""
import json
import os
import statistics
import subprocess
import time
import urllib.request

# ---------------- CONFIG (edit me) ----------------
ENGINE_CMD = [
    r"D:\basalt\basalt-v0.8.0-windows-x64\bin\basalt.exe",
    "serve",
    r"D:\basalt\models\Qwen4-35B-A3B-NVFP4.basalt",
    "--python", r"<path-to-python>\python.exe",
]
LOG_DIR = r"D:\basalt\logs"
WORK_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = 8090
PROCESS_NAME = "basalt.exe"          # killed between arms (see README caveat)
RESULTS = os.path.join(WORK_DIR, "sweep_results.json")
WARMUP_TOKENS = (60, 200)            # adaptive expert tiers need heat
BENCH_TOKENS = 600
RUNS_PER_ARM = 3

# Production flags = baseline anchor
BASELINE = [
    "--max-context", "262144",
    "--kv", "int8",
    "--max-running", "1",
    "--kv-resident", "20480",
    "--ple-io", "direct",
    "--vision", "dynamic",
    "--resident-budget-gib", "7",
    "--ram-reserve-mib", "1024",
]

# Each arm: (name, extra_flags, drop_flags_from_baseline)
# drop set removes the flag AND its value (e.g. --kv-resident is valueful)
ARMS = [
    ("base", [], set()),
    ("budget9", ["--resident-budget-gib", "9"], set()),
    ("budget10", ["--resident-budget-gib", "10"], set()),
    ("vram256", ["--vram-reserve-mib", "256"], set()),
    ("spec12", ["--spec", "12"], set()),
    ("spec16", ["--spec", "16"], set()),
    ("dmtp-bf16", ["--dmtp-weights", "bf16"], set()),
    ("kv-nvfp4", ["--kv", "nvfp4"], set()),
    ("kv-k8v4", ["--kv", "k8v4"], {"--kv-resident"}),   # incompatible
    ("adapt192", ["--adapt-swaps", "192"], set()),
    ("ple-ram", ["--ple-io", "ram"], set()),
    ("lossy-relaxed", ["--relaxed-drafting", "0.5"], set()),
    ("lossy-route", ["--route-tail-skip"], set()),
]
# ---------------- END CONFIG ----------------

URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
PROMPT = (
    "请详细分析一个现代 LLM 推理引擎从加载模型权重到产出第一个 token 的完整流程，"
    "包括权重布局、专家缓存、KV cache 分配、投机解码的验证窗口机制，"
    "以及每个阶段可能出现的性能瓶颈和对应的调优手段。分小标题展开。"
)


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def api(path, payload=None, timeout=10):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(payload).encode() if payload else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def stop_server():
    subprocess.run(["taskkill", "/IM", PROCESS_NAME, "/T", "/F"], capture_output=True)
    # residual python service bound to our port
    try:
        out = subprocess.run(
            ["wmic", "process", "where",
             f"commandline like '%--port {PORT}%' and name='python.exe'",
             "get", "processid"],
            capture_output=True, timeout=15)
        for ln in out.stdout.decode("utf-8", "replace").splitlines():
            ln = ln.strip()
            if ln.isdigit():
                subprocess.run(["taskkill", "/PID", ln, "/T", "/F"], capture_output=True)
    except Exception:
        pass
    time.sleep(3)


def start_server(extra, drop):
    flags = []
    skip_next = False
    for a in BASELINE:
        if skip_next:
            skip_next = False
            continue
        if a in drop:
            skip_next = True   # drop flag together with its value
            continue
        flags.append(a)
    flags += extra + ["--port", str(PORT)]
    out = open(os.path.join(LOG_DIR, "serve-sweep.log"), "w", encoding="utf-8")
    err = open(os.path.join(LOG_DIR, "serve-sweep.err.log"), "w", encoding="utf-8")
    cf = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    subprocess.Popen(ENGINE_CMD + flags, stdout=out, stderr=err,
                     creationflags=cf, close_fds=True)
    for i in range(75):
        time.sleep(2)
        try:
            api("/health", timeout=3)
            return (i + 1) * 2
        except Exception:
            pass
    return -1


def bench_once(max_tokens=BENCH_TOKENS):
    payload = {"model": "qwen4",
               "messages": [{"role": "user", "content": PROMPT}],
               "max_tokens": max_tokens, "stream": True,
               "temperature": 0.0,
               "stream_options": {"include_usage": True}}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time(); first = None; usage = None; chunks = 0
    with urllib.request.urlopen(req, timeout=300) as resp:
        for line in resp:
            line = line.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except Exception:
                continue
            if obj.get("usage"):
                usage = obj["usage"]
            ch = obj.get("choices")
            if ch and ch[0].get("delta", {}).get("content"):
                chunks += 1
                if first is None:
                    first = time.time() - t0
    total = time.time() - t0
    ctoks = usage["completion_tokens"] if usage else chunks
    decode = ctoks / (total - first) if first and total > first else 0.0
    return {"completion_tokens": ctoks, "ttft": round(first, 2),
            "total": round(total, 2), "decode": round(decode, 1)}


def run_arm(name, extra, drop):
    log(f"=== ARM {name}: stop old ===")
    stop_server()
    log(f"=== ARM {name}: starting ===")
    t = start_server(extra, drop)
    if t < 0:
        log(f"=== ARM {name}: START FAILED, see serve-sweep.err.log ===")
        return {"arm": name, "error": "start_failed"}
    log(f"=== ARM {name}: ready in {t}s, warming up ===")
    try:
        for wt in WARMUP_TOKENS:
            bench_once(wt)
        runs = [bench_once() for _ in range(RUNS_PER_ARM)]
    except Exception as ex:
        log(f"=== ARM {name}: BENCH FAILED {ex} ===")
        return {"arm": name, "error": f"bench_failed: {ex}"}
    decodes = [r["decode"] for r in runs]
    res = {"arm": name, "flags": extra, "runs": runs,
           "decode_med": round(statistics.median(decodes), 1),
           "decode_max": round(max(decodes), 1),
           "ttft_med": round(statistics.median([r["ttft"] for r in runs]), 2)}
    log(f"=== ARM {name}: decode_med={res['decode_med']} max={res['decode_max']} "
        f"ttft={res['ttft_med']} runs={decodes} ===")
    return res


def main():
    results = []
    for name, extra, drop in ARMS:
        try:
            results.append(run_arm(name, extra, drop))
        except Exception as ex:
            results.append({"arm": name, "error": str(ex)})
        json.dump(results, open(RESULTS, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)   # incremental, crash-safe
    stop_server()
    log("ALL DONE")
    ok = sorted([r for r in results if "decode_med" in r],
                key=lambda r: -r["decode_med"])
    log("RANKING: " + " | ".join(f"{r['arm']}={r['decode_med']}" for r in ok))


if __name__ == "__main__":
    main()
