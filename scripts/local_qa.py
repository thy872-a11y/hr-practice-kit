"""本机语义检索：问一句话，从 3418 块里挑最相关的几块。

不联网、不需要 key。被 bot_server.py 调用，也可单独当命令行用：
    python scripts/local_qa.py "业务部门要辞退试用期员工，走什么流程"
"""
import os, re, sys, json, argparse

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
WORK = os.path.dirname(KIT)
CACHE = os.environ.get("HRQ_CACHE") or os.path.join(WORK, ".models")
MODEL = os.path.join(CACHE, "bge-small-zh-v1.5")
INDEX = os.path.join(CACHE, "index")
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


def clean_snippet(text):
    """把原文摘要洗成一行纯文本：去掉引用符、标题井号、加粗星号。"""
    lines = []
    for ln in text.splitlines():
        ln = re.sub(r"^[\s>]+", "", ln)
        ln = re.sub(r"^#+\s*", "", ln)
        ln = ln.replace("**", "").replace("`", "")
        ln = ln.strip()
        if ln:
            lines.append(ln)
    s = " ".join(lines)
    return re.sub(r"\s+", " ", s).strip()


class Retriever:
    def __init__(self, cache=None):
        base = cache or CACHE
        self.cache = base
        idx = os.path.join(base, "index")
        vec = os.path.join(idx, "vectors.npy")
        meta = os.path.join(idx, "chunks.jsonl")
        if not (os.path.exists(vec) and os.path.exists(meta)):
            raise SystemExit(f"索引不存在：{idx}，先跑 scripts/build_local_index.py")
        self.V = np.load(vec)
        self.chunks = [json.loads(l) for l in open(meta, encoding="utf-8")]
        assert len(self.chunks) == len(self.V), "向量与块数不一致"

        tok_path = os.path.join(base, "bge-small-zh-v1.5", "tokenizer.json")
        self.tok = Tokenizer.from_file(tok_path)
        self.tok.enable_truncation(max_length=512)
        self.tok.enable_padding()
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.intra_op_num_threads = min(8, os.cpu_count() or 4)
        self.sess = ort.InferenceSession(
            os.path.join(base, "bge-small-zh-v1.5", "onnx", "model.onnx"),
            sess_options=so, providers=["CPUExecutionProvider"])
        self.names = {i.name for i in self.sess.get_inputs()}

    def encode(self, texts):
        enc = self.tok.encode_batch(texts)
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.names:
            feed["token_type_ids"] = np.zeros_like(ids)
        out = self.sess.run(None, feed)[0][:, 0, :]
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    def search(self, question, top_k=6, per_note=2):
        q = self.encode([QUERY_PREFIX + question])[0]
        sims = self.V @ q
        order = np.argsort(-sims)
        picked, seen = [], {}
        for i in order:
            c = self.chunks[int(i)]
            key = (c["module"], c["title"])
            if seen.get(key, 0) >= per_note:
                continue
            seen[key] = seen.get(key, 0) + 1
            picked.append({**c, "score": float(sims[int(i)])})
            if len(picked) >= top_k:
                break
        return picked

    def answer_text(self, question, top_k=6, per_note=2, snippet=150):
        hits = self.search(question, top_k, per_note)
        if not hits:
            return "没有找到相关内容。"
        top = hits[0]["score"]
        if top >= 0.68:
            head = f"找到 {len(hits)} 条相关原文，按相关度排序："
        elif top >= 0.62:
            head = f"库内没有完全对口的篇目，以下 {len(hits)} 条是内容相近的："
        else:
            head = ("库内没有直接讲到这个问题的篇目。以下是相关度最高的几篇，"
                    "仅供参考，不要当答案用：")
        lines = [head, ""]
        for i, h in enumerate(hits, 1):
            body = clean_snippet(h["text"])
            if len(body) > snippet:
                body = body[:snippet] + "…"
            lines.append(f"{i}. {h['title']}")
            tag = " · ".join(x for x in [h["module"], h["sub"], h["pillar"]] if x)
            lines.append(f"   {tag}   相关度 {h['score']:.2f}")
            lines.append(f"   {body}")
            if h.get("feishu"):
                lines.append(f"   原文 → {h['feishu']}")
            lines.append("")
        lines.append("以上为库内原文摘录，未经改写；判断以原文为准。")
        return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="+")
    ap.add_argument("-k", "--top-k", type=int, default=6)
    a = ap.parse_args()
    print(Retriever().answer_text(" ".join(a.question), a.top_k))


if __name__ == "__main__":
    main()
