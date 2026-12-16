#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CSV -> 正文 -> 切块 -> Embedding -> 本地 Chroma 向量库。

默认用 OpenAI 兼容的 Embedding API（火山方舟可直连）；--local 用
sentence-transformers 在本机算，不联网；--dry-run 不调 API、不写库。
用法见 scripts/README.md。
"""
import argparse
import csv
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CSV = os.path.join(ROOT, "data", "hr-notes.csv")
NOTES = os.path.join(ROOT, "articles")
DB = os.path.join(ROOT, ".chroma")
COLLECTION = "hr_practice_kit"

CHUNK = 900
OVERLAP = 120


def fm(text):
    if not text.startswith("---\n"):
        return {}, text
    i = text.find("\n---\n", 4)
    if i < 0:
        return {}, text
    head, body = text[4:i], text[i + 5:]
    d = {}
    for line in head.splitlines():
        m = re.match(r"^(\w+):\s*(.*)$", line)
        if m:
            d[m.group(1)] = m.group(2).strip().strip('"')
    return d, body


def load_notes():
    """按 (module, title) 定位正文文件；CSV 里没有文件名，只能这样配对。"""
    idx = {}
    for p in glob.glob(os.path.join(NOTES, "**", "*.md"), recursive=True):
        try:
            text = open(p, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        meta, body = fm(text)
        if "title" not in meta:
            continue
        key = (meta.get("module", ""), meta["title"])
        idx.setdefault(key, (p, body))
    return idx


def split(text, size=CHUNK, overlap=OVERLAP):
    """优先在段落边界切，最后一段不丢。"""
    paras = [x.strip() for x in re.split(r"\n\s*\n", text) if x.strip()]
    chunks, cur = [], ""
    for para in paras:
        if len(cur) + len(para) + 1 <= size:
            cur = cur + "\n\n" + para if cur else para
            continue
        if cur:
            chunks.append(cur)
            tail = cur[-overlap:]
            cur = tail + "\n\n" + para
        else:
            chunks.append(para[:size])
            cur = para[size - overlap:]
    if cur.strip():
        chunks.append(cur)
    return [c.strip() for c in chunks if c.strip()]


def embedder(args):
    if args.local:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        return lambda texts: model.encode(texts, normalize_embeddings=True).tolist()
    key = os.environ.get("EMBEDDING_API_KEY")
    if not key:
        raise SystemExit("未设置 EMBEDDING_API_KEY；用 --dry-run 可空跑，或加 --local 走本机模型")
    from openai import OpenAI
    client = OpenAI(
        api_key=key,
        base_url=os.environ.get("EMBEDDING_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
    )
    model = os.environ.get("EMBEDDING_MODEL", "")
    if not model:
        raise SystemExit("未设置 EMBEDDING_MODEL（Embedding 模型的接入点 ID）")

    def enc(texts):
        r = client.embeddings.create(model=model, input=texts)
        return [d.embedding for d in sorted(r.data, key=lambda d: d.index)]

    return enc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只统计切块，不调 API、不写库")
    ap.add_argument("--local", action="store_true", help="用 sentence-transformers 本机算向量")
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 篇（调试用）")
    ap.add_argument("--batch", type=int, default=16, help="每次送入 Embedding 的块数")
    args = ap.parse_args()

    idx = load_notes()
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig", newline="")))
    if args.limit:
        rows = rows[:args.limit]

    missed = 0
    units = []
    for r in rows:
        hit = idx.get((r["模块代码"], r["标题"]))
        if not hit:
            missed += 1
            continue
        path, body = hit
        for i, c in enumerate(split(body)):
            units.append({
                "text": c,
                "meta": {
                    "title": r["标题"],
                    "module": r["模块代码"],
                    "module_name": r["模块"],
                    "sub": r["子类"],
                    "pillar": r["三支柱角色"],
                    "source": r["原出处"],
                    "feishu": r["飞书地址"],
                    "path": os.path.relpath(path, ROOT).replace("\\", "/"),
                    "chunk": i,
                },
            })

    print(f"CSV {len(rows)} 行 | 配对到正文 {len(rows) - missed} | 未配对 {missed} | 切块 {len(units)}")
    if units:
        avg = sum(len(u["text"]) for u in units) / len(units)
        print(f"平均块长 {avg:.0f} 字")
        for u in units[:2]:
            print("  ---", u["meta"]["title"], "|", u["meta"]["pillar"])
            print("  ", u["text"][:160].replace("\n", " "))
    if args.dry_run:
        return

    enc = embedder(args)
    import chromadb
    client = chromadb.PersistentClient(path=DB)
    col = client.get_or_create_collection(COLLECTION)

    done = 0
    for s in range(0, len(units), args.batch):
        batch = units[s:s + args.batch]
        vecs = enc([u["text"] for u in batch])
        col.add(
            ids=[f"{u['meta']['path']}#{u['meta']['chunk']}" for u in batch],
            documents=[u["text"] for u in batch],
            metadatas=[u["meta"] for u in batch],
            embeddings=vecs,
        )
        done += len(batch)
        if done % 500 < args.batch:
            print(f"  indexed {done}/{len(units)}")
    print("done:", col.count(), "vectors in", DB)


if __name__ == "__main__":
    main()
