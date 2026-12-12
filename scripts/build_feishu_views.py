#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在飞书多维表格里建 COE / HRBP / SSC 三个筛选视图（幂等）。

视图只是同一份 3366 行的筛选入口，不复制数据、不动本地目录。
用法：python scripts/build_feishu_views.py
"""
import json
import os
import subprocess
import sys

BASE = "L28IbM0Z2ajssUsO1uWcUk5Vnvh"
TABLE = "tblVzwi370OqVlfE"
NODE = os.path.expandvars(r"%USERPROFILE%\.workbuddy\binaries\node\versions\22.23.4-6\node.exe")
RUNJS = os.path.expandvars(
    r"%USERPROFILE%\.workbuddy\binaries\node\cli-connector-packages\node_modules\@larksuite\cli\scripts\run.js"
)
ENV = dict(os.environ, MSYS_NO_PATHCONV="1")
VIEW_NAMES = {
    "COE": "COE 视图",
    "HRBP": "HRBP 视图",
    "SSC": "SSC 视图",
}


def call(*args):
    p = subprocess.run(
        [NODE, RUNJS, "base", *args, "--base-token", BASE, "--table-id", TABLE,
         "--as", "user", "--format", "json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV,
    )
    txt = p.stdout + p.stderr
    i = txt.find("{")
    if i < 0:
        raise RuntimeError(f"no JSON: {txt[:400]}")
    try:
        return json.loads(txt[i:txt.rfind("}") + 1])
    except json.JSONDecodeError:
        raise RuntimeError(f"bad JSON: {txt[:400]}")


existing = {v["name"]: v["id"] for v in call("+view-list").get("data", {}).get("views", [])}
print("existing views:", existing)

for role, name in VIEW_NAMES.items():
    if name not in existing:
        r = call("+view-create", "--json", json.dumps({"name": name, "type": "grid"}, ensure_ascii=False))
        created = r.get("data", {}).get("views") or r.get("data", {}).get("view") or []
        if isinstance(created, dict):
            created = [created]
        print("created", name, json.dumps(created, ensure_ascii=False)[:220])
        existing[name] = created[0].get("id") if created else name

    view_id = existing[name]
    for op in ("contains", "==", "is"):
        r = call("+view-set-filter", "--view-id", view_id,
                 "--json", json.dumps({
                     "logic": "and",
                     "conditions": [["三支柱角色", op, role]],
                 }, ensure_ascii=False))
        if r.get("code", 0) == 0:
            back = call("+view-get-filter", "--view-id", view_id)
            print(f"{name}: filter {op} ok |", json.dumps(back.get("data"), ensure_ascii=False)[:260])
            break
        print(f"{name}: operator {op} failed:", str(r.get("msg") or r)[:160])
    else:
        print(f"!! {name}: no working operator", file=sys.stderr)

print("final views:", call("+view-list").get("data", {}).get("views", []))
