#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开仓库隐私体检：扫描可直接识别个人/企业的信息。

只读、不修改任何文件。报告写到工作区根（不进公开仓库）。
用法：python scripts/audit_privacy.py
"""
import glob
import json
import os
import re
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKSPACE = os.path.dirname(ROOT)
OUT = os.path.join(WORKSPACE, "_privacy_report.json")

PATTERNS = {
    "手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "身份证": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "邮箱": re.compile(r"[\w.\-]+@[\w.\-]+\.[A-Za-z]{2,}"),
    # 19 位数字在本库全部是抖音视频 ID（frontmatter.id / 原片 URL），不是银行卡号
    "疑似卡号": re.compile(r"(?<!\d)\d{16,18}(?!\d)"),
    "公司全称": re.compile(r"[\u4e00-\u9fff]{2,12}(?:有限公司|股份有限公司|集团(?:有限公司)?)"),
    "知名企业": re.compile(
        r"华为|腾讯|阿里巴巴|阿里|字节跳动|京东|美团|小米|百度|网易|滴滴|万科|格力|海尔|比亚迪|"
        r"拼多多|携程|顺丰|富士康|中芯国际|工商银行|招商银行|平安|中国移动|中国电信|国家电网"
    ),
    "具体门牌": re.compile(r"[\u4e00-\u9fff]{2,10}(?:路|街|大道|巷)\d{1,4}号"),
    "姓名标签": re.compile(r"(?:员工姓名|姓名|候选人|当事人|当事人姓名)\s*[：:]\s*[\u4e00-\u9fff]{2,4}"),
}

TARGETS = []
for d in ("articles", "templates", "docs", "index", "data"):
    TARGETS.extend(glob.glob(os.path.join(ROOT, d, "**", "*"), recursive=True))
TARGETS.append(os.path.join(ROOT, "README.md"))

hits = defaultdict(list)
files = 0
for p in TARGETS:
    if os.path.isdir(p) or not p.lower().endswith((".md", ".csv", ".json")):
        continue
    files += 1
    try:
        text = open(p, encoding="utf-8").read()
    except UnicodeDecodeError:
        continue
    rel = os.path.relpath(p, ROOT).replace("\\", "/")
    for line_no, line in enumerate(text.splitlines(), 1):
        for kind, pat in PATTERNS.items():
            for m in pat.finditer(line):
                hits[kind].append({
                    "file": rel,
                    "line": line_no,
                    "value": m.group(0),
                    "context": line[max(0, m.start() - 45): m.end() + 45].strip(),
                })

report = {
    "scanned_files": files,
    "by_kind": {k: len(v) for k, v in sorted(hits.items())},
    "detail": {k: v for k, v in sorted(hits.items())},
}
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)

print("scanned", files, "files")
print("by kind:", report["by_kind"])
print("report:", OUT)
