# 案例：Basalt 0.8.0 × Qwen4-35B-A3B × RTX 5070 Ti Laptop 12G

日期：2027-01-01 ｜ 单轮实测，全部原始数据在本目录 `data/`

## 背景与动机

参考 [1314521gjy/engine-tuning-kit](https://github.com/1314521gjy/engine-tuning-kit)（内核撕裂者知识库，桌面 4080 自调内核 decode 185→631.9 tok/s 的公开案例）对本机 12G 笔记本做同等方向的优化。该案例的内核迭代需要引擎源码，Basalt 是闭源制品——因此把方法论迁移到**参数面扫参**（见 `skills/closed-engine-param-sweep`）。

先决认知（前一轮实验已证实）：**本机干净环境下引擎真实水平约 190 tok/s**。用户体感的 70-100 tok/s 来自后台程序挤占 RAM → MoE 专家 spill 回磁盘。所以本案例全程在清后台后进行。

## 基线（`实测`）

| 项 | 值 |
|---|---|
| 引擎 | Basalt 0.8.0（闭源） |
| 模型 | Qwen4-35B-A3B（MoE，NVFP4 单包） |
| GPU | RTX 5070 Ti Laptop 12 GB |
| RAM | 31 GB（专家常驻主战场） |
| 基线旗标 | `--max-context 262144 --kv int8 --max-running 1 --kv-resident 20480 --ple-io direct --vision dynamic --resident-budget-gib 7 --ram-reserve-mib 1024` |
| decode | **192.5 tok/s**（med of 3）｜TTFT 3.03s |

## 三轮扫参（`实测`，原始 JSON 见 data/）

### 第一轮：单旋钮（13 臂 × 3 次）

| 臂 | med | 判决 |
|---|---|---|
| kv-k8v4 | **216.9** | ✅ 冠军，进入组合轮 |
| lossy-route | 203.9 | 有损，仅对照 |
| lossy-relaxed | 200.7 | 有损，仅对照 |
| base | 192.5 | 锚点 |
| kv-nvfp4 | 192.0 | 持平，弃 |
| vram256 | 183.8 | 单独为负，但保留进组合轮（显存侧旋钮，与 k8v4 可能正交） |
| spec12 | 181.5 | 负，弃 |
| budget9 | 177.6 | 负，弃 |
| spec16 | 175.0 | 负，弃 |
| dmtp-bf16 | 167.2 | 负，弃 |
| budget10 | 167.0 | 负，弃 |
| adapt192 | 135.6 | 显著负，弃 |
| ple-ram | **79.8** | **灾难（-58%），列禁用项** |

### 第二轮：k8v4 叠加（6 臂 × 3 次）

| 臂 | med |
|---|---|
| k8v4+vram256 | **241.0** |
| k8v4+budgetauto(99) | 239.3 |
| k8v4+spec12+v256 | 215.7 |
| k8v4+spec12 | 214.4 |
| k8v4+spec6 | 213.9 |
| k8v4（复测） | 199.6 |

复测臂 216.9→199.6 用于估计噪声带宽：**臂间 ±10-15%，差值小于此不下结论** → vram256 与 budgetauto 并列，进决赛。

### 第三轮：决赛（3 臂 × 5 次）

| 臂 | med | min | max |
|---|---|---|---|
| **k8v4+vram256+budgetauto** | **311.9** | 296.2 | **352.1** |
| k8v4+budgetauto | 286.0 | 256.3 | 311.5 |
| k8v4+vram256 | 244.9 | 240.0 | 256.9 |

臂内极差 56 tok/s（296→352 递增）：**自适应专家分层是暖机型的**，速度随专家层热身持续爬升。

## 冠军配置（`实测`，已落生产）

```
--kv k8v4                    # 替换 int8：INT8 K（精确注意力分数）+ 旋转 4bit V
--vram-reserve-mib 256       # 显存只留 256MiB 底线，专家缓存拿走其余
--resident-budget-gib 99     # RAM 专家常驻改 auto-fit（自动放满，仍守 ram-reserve）
# 移除 --kv-resident 20480    # 与 k8v4 不兼容
# 其余与基线一致
```

| | decode med | TTFT |
|---|---|---|
| 基线 | 192.5 | 3.03s |
| 冠军 | **311.9（峰值 352.1）** | **1.83s** |
| 提升 | **+62%** | −40% |

启动脚本见 `configs/`。

## 精度性质声明

- `vram-reserve-mib 256`、`resident-budget-gib 99`：纯放置策略，**数学零损**；
- `kv k8v4`：K 侧精确 INT8（注意力分数不受影响），**V 侧旋转 4bit，存在精度变化**——非逐位无损，只能用质量闸门验收。

## 质量闸门（`实测`）

1. **8 题标准答案 A/B**（data/iq_ab.json，可全文复核）：海伦公式 84 ✅｜2^100 位数 31 ✅｜strawberry 的 r 数 3 ✅｜数位和 45 ✅｜真空光速 299,792,458 m/s ✅｜逻辑（甲没参加）✅｜括号平衡代码 ✅｜画蛇添足 ✅——新旧配置全对且推理质量一致；
2. **40K 长文精确召回**：40K 字符填塞 + 引用指定短语，新旧配置都逐字命中 ✅；
3. **生产冒烟**：274 tok / 3.7s（含 TTFT）✅。

## 关键发现（负结果也是知识）

1. **「更多专家常驻」不是单向更好**：budget 7→9→10 单调变慢（192.5→177.6→167.0），但 auto-fit（99）反而最快——固定大预算挤占了其他东西，auto-fit 让引擎自己平衡。
2. **码表进内存是灾难**：`--ple-io ram` 使 decode -58%（79.8），且 TTFT 8.95s。禁用。
3. **KV 压缩反提 decode**：k8v4 单旋钮 +12.7%，与内核路线公开案例的 +25.5%（4080 自调内核）方向一致。
4. **有损档不值**：relaxed/route-tail-skip 只 +4-6%，且默认不开。
5. **速度是暖机型的**：决赛臂内 296→352 爬升，基准测试必须双段暖机，否则系统性低估。
6. **体感掉速 ≠ 引擎变慢**：干净环境基线 192.5；后台吃 RAM → 专家 spill 才是 70-100 tok/s 的来源。auto-fit 配置对此更敏感：想快就清后台。

## 风险与边界

- 本案例数据仅在 **12G 笔记本 + 31GB RAM + Basalt 0.8.0** 口径下成立，换卡/换引擎请按 `skills/` 重新扫一轮，不要直接搬参数；
- 与上游案例（桌面 4080，631.9 tok/s）**不可直接比数字**，可比的是相对提升与方法论；
- 臂间噪声 ±10-15%，所有判决以中位数为准；
- 512K 上下文档未迁移（k8v4 与该档依赖的 kv-resident 不兼容），保持原配置。

## 复现步骤

1. 读 `skills/closed-engine-param-sweep/SKILL.md` 与两份 references；
2. 用 `templates/baseline-record.md` 冻结基线；
3. 改 `tools/param-sweeper/sweep.py` 的 CONFIG 与 ARMS，跑第一轮→第二轮→决赛；
4. 用 `tools/param-sweeper/quality_ab.py` 过质量闸门；
5. 对照 `configs/` 落生产。
