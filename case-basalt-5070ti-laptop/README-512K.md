# 512K 档调优（2027-01-01 rev3）

256K 冠军方法论直接复用到 512K 档，核心实验：**k8v4 能否在 512K 顶掉 kv-resident**。

## 背景

512K 原配置 `int8 + --kv-resident 20480 + budget 6` 依赖 KV 驻留（只有 20K token 的 KV 常驻显存，其余在内存倒腾），且曾认为 k8v4 与 kv-resident 不兼容所以 512K 无法受益。实测发现：**把 kv-resident 整个移除后 k8v4 在 512K 正常工作**——兼容性约束只在两者共存时成立。

## 扫参（4 臂，原始数据 data/sweep_512k.json）

| 臂 | 短 prompt (med) | 60K 长上下文 decode |
|---|---|---|
| **k8v4 + budget7 + vram256（选定）** | 244.8 | **237.8** |
| k8v4 + budget99 | 246.2 | 257.7 |
| int8 + kv-resident + budget8 | 160.8 | 157.3 |
| base512（原配置） | 151.8 | **74.0** |

长上下文提升 **+221%**（74.0 → 237.8）。budget99 只快 3-8%，但按 256K rev2 的教训（auto-fit 启动吃满后被后台程序挤爆、触发 RAM guard 杀请求），不选。

## 512K 生产配置（rev3）

```
--max-context 524288
--kv k8v4                  # 替换 int8
--vram-reserve-mib 256     # 新增（替代被移除的 kv-resident）
--resident-budget-gib 7    # 6→7（与 256K 修订版对齐）
# 移除 --kv-resident 20480
# 其余不变
```

注意：k8v4 数据基于无限制包实测；官方包同引擎同旗标面，理论上同配置适用，已同步修改但未单独实测（标 `推算`）。
