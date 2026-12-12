---
feishu: "https://my.feishu.cn/wiki/B5I0wIoHMiOPemkvRUpcnNKNn9t"
title: "Dataview 角色视图"
module: M0
pillar: [COE, HRBP, SSC]
tags:
  - HR实操百科
  - 三支柱/COE
  - 三支柱/HRBP
  - 三支柱/SSC
---

# Dataview 角色视图

三张表直接按 frontmatter 的 `pillar` 字段生成，不复制笔记、不改目录。需要本机安装 Obsidian 的 **Dataview** 插件；不装也能用，静态版见 [04 三支柱视图](04%20三支柱视图.md)。

一篇可以同时出现在两张表里——这是设计如此，不是重复。

## COE（定政策、定体系、定标准）

```dataview
TABLE WITHOUT ID file.link AS 笔记, module AS 模块, sub AS 子类, node AS 主题, date AS 日期
FROM ""
WHERE contains(pillar, "COE")
SORT module ASC, sub ASC, file.name ASC
LIMIT 300
```

## HRBP（贴业务、落动作、解人）

```dataview
TABLE WITHOUT ID file.link AS 笔记, module AS 模块, sub AS 子类, node AS 主题, date AS 日期
FROM ""
WHERE contains(pillar, "HRBP")
SORT module ASC, sub ASC, file.name ASC
LIMIT 300
```

## SSC（交付事务、走流程、保合规）

```dataview
TABLE WITHOUT ID file.link AS 笔记, module AS 模块, sub AS 子类, node AS 主题, date AS 日期
FROM ""
WHERE contains(pillar, "SSC")
SORT module ASC, sub ASC, file.name ASC
LIMIT 300
```

## 按标签走另一条入口

frontmatter 里每篇还有 `#三支柱/COE`、`#三支柱/HRBP`、`#三支柱/SSC` 标签。想按标签查，把上面的 `WHERE` 换成 `FROM #三支柱/COE` 即可，结果一致。

映射规则见 [子类映射规则](06%20子类映射规则.md)（若本地未放置该页，以 GitHub 同名页为准）。
