#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Long-context ladder: measure decode/TTFT/prefill at increasing context sizes.

Cold (fresh content) vs warm (KV hit from repeat request) per rung.
Calibrates tokens-per-para first, then assembles prompts to target sizes and
reads back usage.prompt_tokens for the real number.

Edit the CONFIG block, adjust TARGETS, then:
    python ladder.py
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
PORT = 8091
RESULTS = os.path.join(WORK_DIR, "ladder_results.json")
WARMUP_TOKENS = 80
RUNS_PER_RUNG = 2          # run 1 = cold, run 2 = warm (KV hit)
MAX_TOKENS_OUT = 400

# Rung targets in tokens; keep well below --max-context
TARGETS = [100_000, 200_000, 400_000]

# Long-context config (this case: 512K tuned; see case README)
FLAGS = [
    "--max-context", "524288",
    "--kv", "k8v4",
    "--max-running", "1",
    "--ple-io", "direct",
    "--vision", "dynamic",
    "--resident-budget-gib", "7",
    "--vram-reserve-mib", "256",
    "--ram-reserve-mib", "1024",
]

# Filler paragraph (repeat to build context). ~210 tokens per copy in this case.
PARA = ("\u73b0\u4ee3\u63a8\u7406\u5f15\u64ce\u7684\u6027\u80fd\u53d6\u51b3\u4e8e\u6743\u91cd\u5e03\u5c40\u4e0e\u663e\u5b58\u5e26\u5bbd\u7684\u534f\u540c\uff1a\u4e13\u5bb6\u7f51\u7edc\u6309\u8def\u7531\u70ed\u5ea6\u5206\u5c42\u9a7b\u7559\uff0c"
        "KV cache \u6309 QSA \u5c42\u4e0e\u6ce8\u610f\u529b\u5c42\u5206\u522b\u7ba1\u7406\uff0c\u6295\u673a\u89e3\u7801\u7684\u9a8c\u8bc1\u7a97\u53e3\u7531 drafter \u7684\u8054\u5408\u63a5\u53d7\u7387\u52a8\u6001\u51b3\u5b9a\uff0c"
        "\u800c\u4e3b\u673a\u5185\u5b58\u7684\u5206\u5c42\u7b56\u7565\u51b3\u5b9a\u4e86\u4e13\u5bb6\u6362\u9875\u7684\u9891\u7387\u4e0e decode \u7684\u4e0b\u9650\u3002") * 3

# Question appended after the filler
QUESTION = "\n\n\u8bf7\u7528\u4e09\u53e5\u8bdd\u603b\u7ed3\u4e0a\u9762\u8d44\u6599\u7684\u6838\u5fc3\u89c2\u70b9\u3002"
# ---------------- END CONFIG ----------------

URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def api(path, payload=None, timeout=10):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(payload).encode() if payload else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def stop_server():
    subprocess.run(["taskkill", "/IM", "basalt.exe", "/T", "/F"], capture_output=True)
    time.sleep(4)


def start_server():
    out = open(os.path.join(LOG_DIR, "serve-ladder.log"), "w", encoding="utf-8")
    err = open(os.path.join(LOG_DIR, "serve-ladder.err.log"), "w", encoding="utf-8")
    cf = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    subprocess.Popen(ENGINE_CMD + FLAGS + ["--port", str(PORT)],
                     stdout=out, stderr=err, creationflags=cf, close_fds=True)
    for i in range(90):
        time.sleep(2)
        try:
            if api("/health", timeout=3).get("loaded"):
                return (i + 1) * 2
        except Exception:
            pass
    return -1


def stream_bench(content, max_tokens):
    payload = {"model": "qwen4",
               "messages": [{"role": "user", "content": content}],
               "max_tokens": max_tokens, "stream": True, "temperature": 0.0,
               "stream_options": {"include_usage": True}}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    first = None
    usage = None
    with urllib.request.urlopen(req, timeout=1200) as resp:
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
            if ch and ch[0].get("delta", {}).get("content") and first is None:
                first = time.time() - t0
    total = time.time() - t0
    ct = usage["completion_tokens"] if usage else 0
    pp = usage["prompt_tokens"] if usage else 0
    dec = ct / (total - first) if first and total > first else 0.0
    pps = pp / first if first else 0.0
    return {"pp": pp, "ct": ct, "ttft": round(first or 0, 2),
            "decode": round(dec, 1), "prefill_tok_s": round(pps, 0)}


def main():
    log("stop any running engine")
    stop_server()
    log("starting engine")
    if start_server() < 0:
        log("START FAILED, see serve-ladder.err.log")
        return
    log("warmup")
    stream_bench("\u4f60\u597d\uff0c\u8bf7\u7b80\u8981\u4ecb\u7ecd\u6295\u673a\u89e3\u7801\u3002", WARMUP_TOKENS)

    probe = stream_bench(PARA * 100 + "\n\n\u56de\u590d\u4e00\u4e2a\u5b57\uff1a\u597d\u3002", 10)
    per_para = probe["pp"] / 100.0
    log(f"calibration: probe_pp={probe['pp']} -> {per_para:.1f} tokens/para")

    results = {"config": FLAGS, "tokens_per_para": round(per_para, 2), "ladder": []}
    for tgt in TARGETS:
        n = max(1, round(tgt / per_para))
        content = PARA * n + QUESTION
        runs = []
        for i in range(RUNS_PER_RUNG):
            tag = "cold" if i == 0 else "warm"
            log(f"--- rung {tgt}: run {i+1} ({tag}, paras={n}) ---")
            try:
                r = stream_bench(content, MAX_TOKENS_OUT)
                r["cache"] = tag
            except Exception as ex:
                log(f"RUN FAILED: {ex}")
                r = {"cache": tag, "error": str(ex)[:200]}
            runs.append(r)
            log(f"    pp={r.get('pp')} ttft={r.get('ttft')}s decode={r.get('decode')} "
                f"prefill={r.get('prefill_tok_s')}")
        ok = [r for r in runs if "decode" in r]
        entry = {"target": tgt, "paras": n, "runs": runs}
        if ok:
            entry["decode_med"] = round(statistics.median([r["decode"] for r in ok]), 1)
            entry["ttft_med"] = round(statistics.median([r["ttft"] for r in ok]), 2)
        results["ladder"].append(entry)
        json.dump(results, open(RESULTS, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)   # incremental, crash-safe

    stop_server()
    log("LADDER DONE")
    for e in results["ladder"]:
        if "decode_med" in e:
            log(f"  ~{e['target'] // 1000}K: decode_med={e['decode_med']} ttft_med={e['ttft_med']}")


if __name__ == "__main__":
    main()
