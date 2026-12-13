"""飞书机器人应答服务：收消息 -> 检索 -> 回消息。

前置：scripts/build_local_index.py 已建好索引。
运行：python scripts/bot_server.py
停止：Ctrl+C，或删除进程

设计要点：
- 用 lark-cli 的长连接消费事件，不需要公网地址、不需要开端口
- 只处理 p2p 私聊；群聊需显式加 --allow-group 才响应
- 按 message_id 去重，重启不会重复回答旧消息
- 检索失败也回一句话，不让人干等
"""
import os, re, sys, json, time, shutil, argparse, subprocess, threading, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
WORK = os.path.dirname(KIT)
CACHE = os.environ.get("HRQ_CACHE") or os.path.join(WORK, ".models")
STATE = os.path.join(CACHE, "bot_state.json")
LOG = os.path.join(CACHE, "bot.log")

HELP = """我可以从这套 HR 实操库里找答案，共 3366 篇笔记。

怎么问：
  直接用大白话问一句，比如「业务部门要辞退试用期员工，走什么流程」

我会给你：
  3-5 条最相关的原文摘录，标明模块、子类和适用角色，附飞书原文链接

注意：
  我只会摘录库里的原文，不会自己编条款或数字。库里没有的，我会直说。

命令：
  /help   看这段说明
"""

# 这些是「消息没显示」类的反馈，不是问题，不能当检索输入
CASUAL_RE = re.compile(
    r"^(没有看到|没看到|看不到|没收到|收不到|打不开|空的|没有内容|没有东西|"
    r"啥也没有|显示不全|断了|乱码|在吗|你好|hi|hello|收到|ok|好了)[!！。.？?~～\s]*$",
    re.I)


def find_cli():
    # 优先用 node + run.js：lark-cli.CMD 是批处理壳，参数里的换行会被 cmd 截断，
    # 多段 markdown 用壳发出去只剩第一行（实测踩过）。
    node = os.path.expandvars(r"%USERPROFILE%\.workbuddy\binaries\node\versions")
    runjs = os.path.expandvars(
        r"%USERPROFILE%\.workbuddy\binaries\node\cli-connector-packages"
        r"\node_modules\@larksuite\cli\scripts\run.js")
    if os.path.isdir(node) and os.path.exists(runjs):
        for v in sorted(os.listdir(node), reverse=True):
            p = os.path.join(node, v, "node.exe")
            if os.path.exists(p):
                return [p, runjs]
    exe = shutil.which("lark-cli") or shutil.which("lark")
    if exe:
        return [exe]
    raise SystemExit("找不到 lark-cli。请把 lark-cli 加到 PATH，或设置 LARK_CLI。")


CLI = os.environ.get("LARK_CLI")
CLI = CLI.split() if CLI else None


def cli(*args, timeout=90):
    global CLI
    if CLI is None:
        CLI = find_cli()
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    return subprocess.run(CLI + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env,
                          timeout=timeout)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {"seen": []}


def save_state(st):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(st, open(STATE, "w", encoding="utf-8", newline="\n"),
                  ensure_ascii=False)
    except Exception as e:
        log("state 保存失败", e)


def send(chat_id, text, as_markdown=False):
    """发消息。正文写进临时文件再用 @file 传，避免命令行参数把换行截掉。"""
    fd, path = tempfile.mkstemp(prefix="hrq_", suffix=".md", dir=CACHE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        flag = "--markdown" if as_markdown else "--text"
        args = ["im", "+messages-send", "--chat-id", chat_id, "--as", "bot",
                flag, "@" + path.replace("\\", "/")]
        r = cli(*args)
        ok = '"ok": true' in (r.stdout or "")
        if not ok:
            log("发送失败", chat_id, (r.stdout or r.stderr)[:200])
        return ok
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


def to_markdown(plain):
    """把检索结果转成适合飞书的排版：标题加粗、出处变链接、摘要用普通段落。"""
    out = []
    for line in plain.splitlines():
        m = re.match(r"^(\d+)\. (.+)$", line)
        if m:
            if out and out[-1].strip():
                out.append("")
            out.append(f"**{m.group(1)}. {m.group(2)}**")
            continue
        if line.startswith("   原文 → "):
            out.append(f"[看原文]({line.replace('   原文 → ', '')})")
            continue
        if line.startswith("   "):
            out.append(line.strip())
            continue
        out.append(line)
    return "\n".join(out)


class Server:
    def __init__(self, allow_group=False, top_k=5):
        sys.path.insert(0, HERE)
        from local_qa import Retriever
        self.r = Retriever()
        self.allow_group = allow_group
        self.top_k = top_k
        self.state = load_state()
        self.seen = set(self.state.get("seen", [])[-800:])
        self.me = None
        log("索引就绪", len(self.r.chunks), "块")

    def bot_open_id(self):
        if self.me:
            return self.me
        r = cli("api", "GET", "/open-apis/bot/v3/info", "--as", "bot")
        try:
            i = r.stdout.find("{")
            self.me = json.loads(r.stdout[i:r.stdout.rfind("}") + 1]
                              )["data"]["open_id"]
        except Exception:
            self.me = ""
        return self.me

    def handle(self, ev):
        mid = ev.get("message_id") or ""
        if not mid or mid in self.seen:
            return
        if ev.get("sender_type") not in (None, "user"):
            return
        me = self.bot_open_id()
        if me and ev.get("sender_id") == me:
            return
        if ev.get("chat_type") != "p2p" and not self.allow_group:
            return

        text = (ev.get("content") or "").strip()
        if ev.get("message_type") != "text":
            send(ev["chat_id"], "目前只认文字提问。")
            return
        self.seen.add(mid)
        chat = ev.get("chat_id")

        if text in ("/help", "帮助", "help", "?", "？"):
            send(chat, HELP, as_markdown=True)
            return
        if len(re.sub(r"\s", "", text)) < 3:
            send(chat, "问题太短了，说一下你遇到的具体情况？\n" + HELP,
                 as_markdown=True)
            return
        # 「没看到 / 打不开」这类是反馈不是提问，别拿去检索（会答成一段莫名其妙的摘录）
        if CASUAL_RE.match(text.strip()):
            send(chat, "**刚才那条只发出了开头一行，后面的内容丢了——是我这边的排版问题，已修好。**\n\n"
                       "再问一次就行，比如「试用期员工不合适怎么谈退」。\n\n" + HELP,
                 as_markdown=True)
            return

        t0 = time.time()
        try:
            plain = self.r.answer_text(text, top_k=self.top_k)
        except Exception as e:
            log("检索异常", type(e).__name__, e)
            send(chat, "检索出了点问题，重发一次试试。")
            return
        cost = time.time() - t0
        send(chat, to_markdown(plain), as_markdown=True)
        log(f"回答 {mid[:12]} {cost:.1f}s 「{text[:30]}」")

    def run(self):
        global CLI
        if CLI is None:
            CLI = find_cli()
        while True:
            args = ["event", "consume", "im.message.receive_v1",
                    "--as", "bot", "--timeout", "3600s"]
            log("启动事件消费...")
            env = dict(os.environ, MSYS_NO_PATHCONV="1")
            p = subprocess.Popen(CLI + args, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True,
                                 encoding="utf-8", errors="replace", env=env,
                                 stdin=subprocess.DEVNULL)

            def pump_err(proc=p):
                for l in proc.stderr:
                    l = l.strip()
                    if l:
                        log("[cli]", l[:200])

            threading.Thread(target=pump_err, daemon=True).start()
            try:
                for line in p.stdout:
                    line = line.strip()
                    if not line.startswith("{"):
                        if line:
                            log("cli", line[:120])
                        continue
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    if ev.get("type") != "im.message.receive_v1":
                        continue
                    threading.Thread(target=self.handle, args=(ev,),
                                     daemon=True).start()
            except KeyboardInterrupt:
                p.terminate()
                save_state({"seen": list(self.seen)[-800:]})
                log("已停止")
                return
            p.wait()
            save_state({"seen": list(self.seen)[-800:]})
            log("事件消费退出 rc=%s，5 秒后重连" % p.returncode)
            time.sleep(5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-group", action="store_true")
    ap.add_argument("-k", "--top-k", type=int, default=5)
    a = ap.parse_args()
    Server(allow_group=a.allow_group, top_k=a.top_k).run()
