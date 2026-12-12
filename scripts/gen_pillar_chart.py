#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 hr-notes.csv 统计三支柱分布，生成 assets/pillar-distribution.svg。

纯静态 SVG，GitHub/README 直接渲染，不依赖外部图床或 JS。
用法：python scripts/gen_pillar_chart.py
"""
import csv
import os
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CSV = os.path.join(ROOT, "data", "hr-notes.csv")
OUT = os.path.join(ROOT, "assets", "pillar-distribution.svg")

roles = Counter()
single = double = 0
rows = 0
with open(CSV, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        rows += 1
        ps = [p.strip() for p in r["三支柱角色"].split("/") if p.strip()]
        for p in ps:
            roles[p] += 1
        if len(ps) == 1:
            single += 1
        elif len(ps) == 2:
            double += 1

order = ["COE", "HRBP", "SSC"]
color = {"COE": "#0969da", "HRBP": "#8250df", "SSC": "#bf8700"}
mounts = sum(roles.values())
peak = max(roles[p] for p in order)

W, H = 680, 320
base_y = 250
bar_w = 110
gap = 70
start_x = 90
max_bar_h = 170

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="三支柱挂载分布柱状图">',
    f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
    f'<text x="{W/2}" y="34" text-anchor="middle" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="20" font-weight="600" fill="#1f2328">三支柱挂载分布 · {rows} 篇笔记</text>',
    f'<text x="{W/2}" y="57" text-anchor="middle" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="12" fill="#59636e">按子类继承，一篇可多角色；柱高为挂载篇数</text>',
    f'<line x1="60" y1="{base_y}" x2="{W-60}" y2="{base_y}" stroke="#d1d9e0" stroke-width="1"/>',
]

for i, p in enumerate(order):
    v = roles[p]
    h = round(v / peak * max_bar_h)
    x = start_x + i * (bar_w + gap)
    y = base_y - h
    parts += [
        f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" rx="4" fill="{color[p]}"/>',
        f'<text x="{x + bar_w/2}" y="{y - 10}" text-anchor="middle" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="16" font-weight="600" fill="#1f2328">{v}</text>',
        f'<text x="{x + bar_w/2}" y="{y - 30}" text-anchor="middle" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="11" fill="#59636e">{v/mounts*100:.1f}% 挂载</text>',
        f'<text x="{x + bar_w/2}" y="{base_y + 24}" text-anchor="middle" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="14" font-weight="600" fill="#1f2328">{p}</text>',
    ]

parts += [
    f'<line x1="60" y1="{base_y+42}" x2="{W-60}" y2="{base_y+42}" stroke="#d1d9e0" stroke-width="1"/>',
    f'<text x="{W/2}" y="{base_y+68}" text-anchor="middle" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="12" fill="#59636e">挂载点合计 {mounts} · 单角色 {single} 篇 · 双角色 {double} 篇 · 三角色 0 篇</text>',
    "</svg>",
]

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(parts) + "\n")
print("wrote", OUT, "|", dict(roles), "| mounts", mounts, "| single", single, "| double", double)
