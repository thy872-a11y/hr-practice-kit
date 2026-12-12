#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 pillar_layer.SUB_PILLAR 生成 docs/06-子类映射规则.md。

映射只在 pillar_layer.py 维护一次，这里只负责导出成给人看的表格，避免两处口径漂移。
用法：python scripts/export_pillar_rules.py
"""
import csv
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(ROOT))  # 工作区根：pillar_layer.py 所在处
from pillar_layer import SUB_PILLAR, PILLAR_ROLE  # noqa: E402

CSV = os.path.join(ROOT, "data", "hr-notes.csv")
OUT = os.path.join(ROOT, "docs", "06-子类映射规则.md")

counts = Counter()
with open(CSV, encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        counts[(row["模块代码"], row["子类"])] += 1

lines = [
    "# 子类映射规则（三支柱）",
    "",
    "返回 [项目首页](../README.md) · [模板总表](04-模板总表.md) · [三支柱视图](../index/三支柱视图.md)",
    "",
    "---",
    "",
    "## 规则只有三句",
    "",
    "1. **按子类映射，不逐篇判断。** 全库 3366 篇分在 39 个子类里，`pillar_layer.py` 维护一张 39 行的 `SUB_PILLAR` 表，一篇笔记继承它所在子类的角色组。",
    "2. **一篇可以挂多个角色。** COE 定政策、HRBP 贴业务、SSC 走事务；同一子类同时涉及两种交付，就挂两个。",
    "3. **模块是骨架，三支柱是视图。** 磁盘上每篇只有一个位置，角色标签只出现在 frontmatter、索引视图、CSV 和飞书表里，不搬动文件。",
    "",
    "顶层三个目录不属任何模块，按整目录指定：`99 体系文档`=COE，`L1 场景入口`=HRBP，`L2 专题综述`=COE。",
    "",
    "60 份模板不按子类放，逐份手写角色映射（COE 42 / HRBP 36 / SSC 19，可重叠），见 [按角色选模板](05-按角色选模板.md)。",
    "",
    "## 判断口径",
    "",
    "| 角色 | 交付什么 | 典型内容 |",
    "|---|---|---|",
]
for p, (what, typical) in PILLAR_ROLE.items():
    lines.append(f"| **{p}** | {what} | {typical} |")

lines += [
    "",
    "## 39 个子类的一览表",
    "",
    "篇数与 [飞书多维表格](https://my.feishu.cn/base/L28IbM0Z2ajssUsO1uWcUk5Vnvh) 同源；角色列就是 `pillar` 字段的取值。",
    "",
    "| 模块 | 子类 | 三支柱角色 | 篇数 |",
    "|---|---|---|---:|",
]
by_mod = {}
for (mod_folder, sub), pillars in SUB_PILLAR.items():
    code = mod_folder.split("-", 1)[0]
    by_mod.setdefault(code, []).append((sub, pillars))

for code in sorted(by_mod):
    for sub, pillars in sorted(by_mod[code]):
        n = counts.get((code, sub), 0)
        lines.append(f"| {code} | {sub} | {' · '.join(pillars)} | {n} |")

lines += [
    "",
    "合计：**39 个子类 / 3366 篇**。角色分布按挂载点计时相加会大于 3366——1638 篇同时挂两个角色，明细见 [统计柱状图](../assets/pillar-distribution.svg) 与 [三支柱视图](../index/三支柱视图.md)。",
    "",
    "## 怎么改映射",
    "",
    "改 `pillar_layer.py` 的 `SUB_PILLAR` 表 → 重跑 `pillar_layer.py`（幂等，会重写 frontmatter 与标签）→ 重跑 `gen_pillar_view.py`（重写视图页与 CSV）→ 本页重跑本脚本。改完后 Obsidian、GitHub、飞书表三端同时生效；飞书视图页需单独重推。",
    "",
]

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines))
print("wrote", OUT, "| 子类", len(SUB_PILLAR), "| 篇数合计", sum(counts.values()))
