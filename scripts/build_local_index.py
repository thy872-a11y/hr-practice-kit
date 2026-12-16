"""本机离线建索引：CSV -> 正文 -> 切块 -> ONNX 向量 -> npy。

不调任何外部 API，不需要 key。向量与元数据都落在 .models/index/ 下。
用法:
    python scripts/build_local_index.py            # 全量
    python scripts/build_local_index.py --limit 200  # 只做前 200 块，测速
"""
import os, re, csv, sys, json, time, argparse

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
WORK = os.path.dirname(KIT)
CACHE = os.environ.get("HRQ_CACHE") or os.path.join(WORK, ".models")
MODEL = os.path.join(CACHE, "bge-small-zh-v1.5")
INDEX = os.path.join(CACHE, "index")

CHUNK, OVERLAP = 900, 120
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


def split(text, size=CHUNK, overlap=OVERLAP):
    paras = [x.strip() for x in re.split(r"\n\s*\n", text) if x.strip()]
    chunks, cur = [], ""
    for para in paras:
        if len(cur) + len(para) + 1 <= size:
            cur = cur + "\n\n" + para if cur else para
            continue
        if cur:
            chunks.append(cur)
            cur = cur[-overlap:] + "\n\n" + para
        else:
            chunks.append(para[:size])
            cur = para[size - overlap:]
    if cur.strip():
        chunks.append(cur)
    return [c.strip() for c in chunks if c.strip()]


def load_notes():
    """CSV 每一行 -> 找到对应正文。先精确配对，再同子类内做一次相似度兜底。"""
    rows = list(csv.DictReader(open(os.path.join(KIT, "data", "hr-notes.csv"),
                                    encoding="utf-8-sig")))
    notes_root = os.path.join(KIT, "articles")
    idx = {}
    for dirpath, _, files in os.walk(notes_root):
        for fn in files:
            if not fn.endswith(".md"):
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, notes_root).replace("\\", "/")
            parts = rel.split("/")
            if len(parts) < 3:
                continue
            mod = parts[0].split("-")[0]           # M7-员工关系与离职 -> M7
            sub = parts[1].split("-")[0]
            title = re.sub(r"\.md$", "", fn)
            title = re.sub(r"^(?:[A-Z]{2,}(?:·[A-Z]{2,})?-[A-C0-9]+|[a-z]{2,5}\d{3,4})\s+", "", title)  # 去旧博主代号与新三支柱·编号前缀
            idx.setdefault((mod, title), []).append(p)
    by_sub = {}
    for (m, t), ps in idx.items():
        for p in ps:
            rel = os.path.relpath(p, notes_root).replace("\\", "/").split("/")
            by_sub.setdefault((m, rel[1].split("-")[0]), []).append((t, p))

    import difflib
    out, miss, fuzzy = [], [], []
    for r in rows:
        mod = (r.get("模块代码") or "").strip()
        sub = (r.get("子类") or "").strip().split("-")[0]
        title = (r.get("标题") or "").strip()
        cands = idx.get((mod, title))
        if not cands:                              # 空白差异（如 "STAR 工具" vs "STAR工具"）
            for (m, t), ps in idx.items():
                if m == mod and re.sub(r"\s+", "", t) == re.sub(r"\s+", "", title):
                    cands = ps
                    break
        pick = None
        if cands:
            pick = cands[0]
            for c in cands:
                if os.path.basename(os.path.dirname(c)).startswith(sub):
                    pick = c
                    break
        if not pick:  # 同子类内找最相近的标题，阈值 0.72 且唯一
            pool = by_sub.get((mod, sub), [])
            scored = sorted(
                ((difflib.SequenceMatcher(None, title, t).ratio(), t, p)
                 for t, p in pool), reverse=True)
            if scored and scored[0][0] >= 0.72 and (
                    len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.05):
                pick = scored[0][2]
                fuzzy.append((title, scored[0][1], scored[0][0]))
        if not pick:
            miss.append((mod, title))
            continue
        body = open(pick, encoding="utf-8").read()
        body = re.sub(r"^---\n.*?\n---\n", "", body, count=1, flags=re.S)
        out.append((r, body.strip()))
    return out, miss, fuzzy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=32)
    a = ap.parse_args()

    t0 = time.time()
    notes, miss, fuzzy = load_notes()
    print(f"CSV 配对正文 {len(notes)} 篇 | 未配对 {len(miss)} | 相似度兜底 {len(fuzzy)}")
    for want, got, s in fuzzy:
        print(f"  兜底 {s:.2f}  {want}  ->  {got}")
    if miss[:5]:
        print("  示例未配对:", miss[:3])

    chunks = []
    for r, body in notes:
        for i, c in enumerate(split(body)):
            chunks.append({
                "text": c,
                "title": (r.get("标题") or "").strip(),
                "module": (r.get("模块") or "").strip(),
                "sub": (r.get("子类") or "").strip(),
                "pillar": (r.get("三支柱角色") or "").strip(),
                "feishu": (r.get("飞书地址") or "").strip(),
                "source": (r.get("原出处") or "").strip(),
                "path": "",
                "seq": i,
            })
    if a.limit:
        chunks = chunks[:a.limit]
    print(f"切块 {len(chunks)} | 平均 {sum(len(c['text']) for c in chunks)//max(1,len(chunks))} 字")

    tok = Tokenizer.from_file(os.path.join(MODEL, "tokenizer.json"))
    tok.enable_truncation(max_length=512)
    tok.enable_padding()
    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.intra_op_num_threads = min(8, os.cpu_count() or 4)
    sess = ort.InferenceSession(os.path.join(MODEL, "onnx", "model.onnx"),
                                sess_options=so, providers=["CPUExecutionProvider"])
    names = {i.name for i in sess.get_inputs()}

    vecs = []
    b = a.batch
    t1 = time.time()
    for i in range(0, len(chunks), b):
        batch = chunks[i:i + b]
        enc = tok.encode_batch([x["text"] for x in batch])
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.zeros_like(ids)
        out = sess.run(None, feed)[0][:, 0, :]
        out = out / np.linalg.norm(out, axis=1, keepdims=True)
        vecs.append(out.astype(np.float32))
        done = min(i + b, len(chunks))
        if done % (b * 10) == 0 or done == len(chunks):
            el = time.time() - t1
            print(f"  {done}/{len(chunks)}  {el:.0f}s  {done/max(el,1e-9):.0f} 块/秒", flush=True)

    V = np.vstack(vecs)
    os.makedirs(INDEX, exist_ok=True)
    np.save(os.path.join(INDEX, "vectors.npy"), V)
    with open(os.path.join(INDEX, "chunks.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"完成: {V.shape} 写入 {INDEX} | 总耗时 {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
