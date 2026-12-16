# scripts/ · 把同一份数据接到三种检索方式

本目录不改正文、不改目录结构。所有脚本都只读 `data/hr-notes.csv` 与 `articles/`，产出物（向量库、报告）默认落在仓库外或 `.gitignore` 目录里。

## 同一份数据，三种用法

| 用法 | 解决什么 | 在哪 | 依赖 |
|---|---|---|---|
| **结构化查询** | 按模块 / 子类 / 三支柱精确筛 | 飞书多维表格（5934 行 × 7 列，COE / HRBP / SSC 三个视图）；Obsidian Dataview | 飞书账号；Dataview 插件 |
| **全文/关键词** | 找一句话出现在哪篇 | GitHub `index/`、本地 `grep` | 无 |
| **语义检索 / AI 问答** | 「试用期辞退该走什么流程」这类模糊问题 | 本目录的向量库脚本（模型在本机） | Python + numpy + onnxruntime |

前面两种已经建好，打开就能用：

- 飞书多维表格：<https://my.feishu.cn/base/L28IbM0Z2ajssUsO1uWcUk5Vnvh>，视图已按 `三支柱角色 intersects COE / HRBP / SSC` 建好，点视图名即切换，不复制数据。
- Obsidian：`99 体系文档/05 Dataview 角色视图.md`，装 Dataview 插件后三张表自动生成。

## 本机离线版：不联网、不需要 key

这条链路已经完全跑通，模型和索引都在本机，提问时不向任何外部服务发送文本。

```bash
# 1. 建索引（一次性，纯 CPU 约 6 分钟）
python scripts/build_local_index.py

# 2. 命令行里直接问
python scripts/local_qa.py "业务部门要辞退试用期员工，走什么流程"

# 3. 挂到飞书机器人上，让人在飞书里问
python scripts/bot_server.py          # 或双击 start_bot.bat
```

| 文件 | 作用 |
|---|---|
| `build_local_index.py` | CSV → 正文 → 切块 6094 块 → ONNX 向量 → `.models/index/` |
| `local_qa.py` | 检索模块：一句话问题 → 最相关的几块原文 + 出处 |
| `bot_server.py` | 飞书应答服务：收消息 → 检索 → 回消息（长连接，不开端口） |

需要的本机资源（不在仓库里，需自行下载）：

- 模型：`BAAI/bge-small-zh-v1.5` 的 ONNX 版（约 95MB），放到 `.models/bge-small-zh-v1.5/`
- 依赖：`numpy`、`onnxruntime`、`tokenizers`（不需要 torch，也不要 GPU）
- 索引体积：6094 块 × 512 维 ≈ 12MB

机器人在本机跑，**关掉窗口或关机就下线**，这是本方案的边界。要 7×24 在线，把 `bot_server.py` 挂到一台常开的机器上即可，代码不用改。

## 备选路线：接外部 Embedding / LLM（作者未启用）

下面是另一条路：调外部 Embedding API 建 Chroma 库，再用大模型把几段揉成一段话。**当前没有用这条**——本机离线版已经够用，且不产生费用、不向外部发送正文。等真需要「生成式综述」时再走，脚本留着没删。

```bash
# 0. 先装依赖（只在本地装，不需要写进仓库）
pip install chromadb openai

# 1. 空跑：不调 API、不写库，先看切块结果对不对
python scripts/build_vector_index.py --dry-run

# 2. 建索引：把 5934 篇切成块写入本地 ONNX 向量索引
export EMBEDDING_API_KEY='你的 key'
export EMBEDDING_BASE_URL='https://ark.cn-beijing.volces.com/api/v3'
export EMBEDDING_MODEL='你的 embedding 模型 ID'
python scripts/build_vector_index.py

# 3. 问一句
export LLM_API_KEY='你的 key'
export LLM_BASE_URL='https://ark.cn-beijing.volces.com/api/v3'
export LLM_MODEL='你的聊天模型 ID'
python scripts/ask_hr.py --question "业务部门要辞退一个试用期员工，我该走什么流程？"
```

默认配置兼容火山方舟的 OpenAI 兼容接口；换任何兼容接口只改三个环境变量即可。

**没有 API key 也能验证切块**：`--dry-run` 只用标准库，输出篇数、块数、平均块长与三块预览。要完全离线跑，可 `pip install sentence-transformers` 后加 `--local`，Embedding 在本机算，不联网。

## 隐私边界

- 脚本默认只把向量写进**本机** `.chroma/`（已在 `.gitignore`），不回传笔记正文到任何公开仓库。
- 只有 Embedding / LLM 那两步会把文本发给**你自己配置的** API；用公共 API 前请确认服务商的数据条款。
- `scripts/audit_privacy.py` 可复跑隐私体检，报告写到工作区根目录，不进公开仓库。上库前建议先跑一次。

## 文件清单

| 文件 | 作用 |
|---|---|
| `export_pillar_rules.py` | 从 `pillar_layer.py` 导出 39 子类映射规则到 `docs/06-子类映射规则.md` |
| `gen_pillar_chart.py` | 从 CSV 统计三支柱分布，生成 `assets/pillar-distribution.svg` |
| `build_feishu_views.py` | 幂等创建飞书 COE / HRBP / SSC 筛选视图 |
| `audit_privacy.py` | 只读扫描手机号、身份证、邮箱、姓名标签等敏感项 |
| `build_local_index.py` | CSV → 正文 → 切块 6094 块 → 本机 ONNX 向量（已跑通） |
| `local_qa.py` | 检索：一句话问题 → 最相关原文 + 出处（已跑通） |
| `bot_server.py` | 飞书应答服务：收消息 → 检索 → 回消息（已跑通） |
| `build_vector_index.py` | 备选：CSV → 切块 → 外部 Embedding → Chroma（未启用） |
| `ask_hr.py` | 备选：检索 + 大模型生成答案（未启用） |
