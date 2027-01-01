# param-sweeper：闭源引擎参数扫参工装

把「停服→按臂参数起服→等健康→暖机→N 次标准测速→增量落盘」全自动化。手动一轮约 15 分钟（起服+测速+记录），工装每臂约 3-5 分钟，且数字口径严格一致。

## 文件

- `sweep.py`：主框架。顶部 CONFIG 区改你的引擎路径/模型路径/基线旗标/臂表；`ARMS` 列表按轮次改。
- `quality_ab.py`：降智 A/B 验收。改 `QUESTIONS` 题表与新旧配置旗标，逐臂起服答题，落 `iq_ab.json`。

## 用法

```bash
# 第一轮：单旋钮（ARMS 里放单偏离臂）
python sweep.py
# 第二/三轮：改 ARMS 为组合臂 / 决赛臂，改 RESULTS 文件名
```

每臂结果**立即**追加写入 JSON（崩溃安全），控制台输出 `ARM <name>: decode_med=... | ranking`。

## 关键设计

1. **增量落盘**：每臂写一次 JSON，中途挂了数据不丢；
2. **双段暖机**：60 + 200 token，给自适应专家分层加热（不暖机会把臂压低 15-20%）；
3. **口径**：`usage.completion_tokens / (total - ttft)`，流式读取；
4. **进程清理**：按进程名 taskkill + 按端口反查残留 python 服务（⚠️ 按进程名杀会带走**同进程名的其他实例**，多实例机器请改按 PID 管理）；
5. **drop 集合**：某些臂需要从基线丢弃互斥旗标（含其值），如 `--kv k8v4` 与 `--kv-resident`。

## 实测战绩

本工装在 Basalt 0.8.0 × Qwen4-35B-A3B × RTX 5070 Ti Laptop 12G 上跑完三轮 22 臂，从 192.5 扫到 311.9 tok/s（+62%）。完整数据见 `../../case-basalt-5070ti-laptop/`。
