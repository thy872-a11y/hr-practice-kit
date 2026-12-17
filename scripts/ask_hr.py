#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HR 实操问答：Chroma 检索 top-k -> LLM 作答 -> 附原文出处。

先跑 build_vector_index.py 建库。环境变量见 scripts/README.md。
用法：python scripts/ask_hr.py --question "试用期辞退要走什么流程？"
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB = os.path.join(ROOT, ".chroma")
COLLECTION = "hr_practice_kit"


def embedder():
    from openai import OpenAI
    key = os.environ.get("EMBEDDING_API_KEY")
    if not key:
        raise SystemExit("未设置 EMBEDDING_API_KEY")
    client = OpenAI(
        api_key=key,
        base_url=os.environ.get("EMBEDDING_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
    )
    model = os.environ.get("EMBEDDING_MODEL", "")
    if not model:
        raise SystemExit("未设置 EMBEDDING_MODEL")
    return client, model


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", required=True)
    ap.add_argument("--top-k", type=int, default=6)
    args = ap.parse_args()

    ec, emodel = embedder()
    qv = ec.embeddings.create(model=emodel, input=[args.question]).data[0].embedding

    import chromadb
    col = chromadb.PersistentClient(path=DB).get_collection(COLLECTION)
    res = col.query(query_embeddings=[qv], n_results=args.top_k, include=["documents", "metadatas"])
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    if not docs:
        raise SystemExit("向量库为空，请先运行 build_vector_index.py")

    blocks = []
    for i, (d, m) in enumerate(zip(docs, metas), 1):
        blocks.append(
            f"[{i}] {m.get('title')}（{m.get('module')} / {m.get('sub')} / {m.get('pillar')}）\n{d}"
        )
    context = "\n\n".join(blocks)

    lkey = os.environ.get("LLM_API_KEY") or os.environ.get("EMBEDDING_API_KEY")
    if not lkey:
        raise SystemExit("未设置 LLM_API_KEY")
    from openai import OpenAI
    lc = OpenAI(api_key=lkey, base_url=os.environ.get(
        "LLM_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"))
    prompt = (
        "你是 HR实操小助手。只根据下面的资料回答，资料不足就说不够，不要编造条款或数字。"
        "回答先给可执行的步骤，再给风险提示，最后列出用到的资料编号。\n\n"
        f"资料：\n{context}\n\n问题：{args.question}"
    )
    reply = lc.chat.completions.create(
        model=os.environ.get("LLM_MODEL", ""),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    ).choices[0].message.content
    print(reply)
    print("\n--- 引用来源 ---")
    for i, m in enumerate(metas, 1):
        print(f"[{i}] {m.get('title')} | {m.get('feishu')} | {m.get('source')}")


if __name__ == "__main__":
    main()
