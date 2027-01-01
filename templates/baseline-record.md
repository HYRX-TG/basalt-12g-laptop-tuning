# 基线冻结记录（baseline-record）

> 任何扫参开始前填完此表。基线臂每天复测一次，漂移 >10% 时先查环境再继续扫。

- 日期：
- 硬件：GPU ____（显存 ____）｜CPU ____｜RAM ____ GB
- 引擎：____ 版本 ____（闭源/开源）
- 模型：____（量化格式 ____）

## 基线旗标（原生产参数，逐条照抄）

```

```

## 基线读数（N=3，口径见 measurement-hygiene）

| run | decode tok/s | TTFT s | completion_tokens |
|---|---|---|---|
| 1 |  |  |  |
| 2 |  |  |  |
| 3 |  |  |  |
| **med** |  |  |  |

## 环境快照

- 后台进程清单（内存 top10）：
- 空闲 RAM / 显存：
- 已知污染源：

## 口径声明

- decode 分母：`usage.completion_tokens / (total - ttft)`
- 输出长度：____ token｜temperature：0｜prompt：固定（贴在附录）
