#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quality gate A/B: standard-answer question set, old config vs new config.

Run AFTER a sweep picks a winner, BEFORE deploying it. Writes iq_ab.json.
Reuses sweep.py's server lifecycle (stop/start) via importlib.
"""
import importlib.util
import json
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "sweep", os.path.join(HERE, "sweep.py"))
sweep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sweep)

# (tag, question, expected) — pick 8 questions with verifiable answers
QUESTIONS = [
    ("heron", "三角形三边 13、14、15，用海伦公式求面积。只给最终数字。", "84"),
    ("digits2^100", "2 的 100 次方写成十进制数一共有多少位？给出推理。", "31"),
    ("strawberry", "strawberry 这个单词里有几个字母 r？", "3"),
    ("digitsum", "123456789 各位数字之和是多少？", "45"),
    ("lightspeed", "光在真空中的速度的精确定义值是多少（带单位）？", "299,792,458 m/s"),
    ("logic", "甲乙丙三人，已知：如果甲参加则乙参加；乙没参加；丙参加了。问甲是否参加了？给出推理。", "甲没参加"),
    ("code", "用 Python 写一个函数判断括号串是否平衡，只给代码。", "代码检查"),
    ("idiom", "「画蛇添足」的意思是什么？用一句话解释，再造一个句子。", "多此一举"),
]

OLD_FLAGS = ["--max-context", "262144", "--kv", "int8", "--max-running", "1",
             "--kv-resident", "20480", "--ple-io", "direct", "--vision", "dynamic",
             "--resident-budget-gib", "7", "--ram-reserve-mib", "1024"]
NEW_FLAGS = ["--max-context", "262144", "--kv", "k8v4", "--max-running", "1",
             "--ple-io", "direct", "--vision", "dynamic",
             "--resident-budget-gib", "99", "--vram-reserve-mib", "256",
             "--ram-reserve-mib", "1024"]
RESULTS = os.path.join(HERE, "iq_ab.json")


def ask(port, content, max_tokens=800):
    payload = {"model": "qwen4",
               "messages": [{"role": "user", "content": content}],
               "max_tokens": max_tokens, "temperature": 0.0}
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        obj = json.loads(r.read().decode("utf-8", "replace"))
    return obj["choices"][0]["message"]["content"]


def run_arm_qa(name, flags, drop):
    sweep.stop_server()
    if sweep.start_server(flags, drop) < 0:
        return None
    ask(sweep.PORT, "你好", 30)   # warmup
    out = {}
    for tag, q, expect in QUESTIONS:
        a = ask(sweep.PORT, q)
        out[tag] = {"answer": a[:400], "expect": expect}
        sweep.log(f"[{name}] {tag}: {a[:200]}")
    return out


results = {
    "old-int8": run_arm_qa("old-int8", OLD_FLAGS, set()),
    "new-k8v4": run_arm_qa("new-k8v4", NEW_FLAGS, {"--kv-resident"}),
}
sweep.stop_server()
json.dump(results, open(RESULTS, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
sweep.log("IQ AB DONE — diff old vs new per question before declaring victory")
