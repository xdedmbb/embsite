# embsite 图解（配 ARCHITECTURE.md v0.6）

**用途**：把 v0.4 里最难用文字说清的四件事画出来 —— addressing 要写多长、表结构、关联与查询、FTS5 索引、`safety.mode` 边界。

**画法约定**：本文用"开右边框"的框线（中文是双宽字符，闭右边框在不同字体下必然错位）。所有图在等宽字体下都能对齐。

---

## 图 1 · addressing 到底要写多长

### 1.1 为什么逐点写法会爆

一个语义数据点 = 6~8 行 YAML：

```yaml
- name: vfd.freq
  route: [plc.eth0, plc.rs485_1]
  plc_mirror: "%MW120"
  target: { slave: 5, func: 0x03, addr: 0x0100, codec: u16, endian: big }
  scale: 0.01
  unit: Hz
  access: read
```

| 寄存器数量 | 逐点写法的行数 |
|---|---|
| 20 个 | 约 140 行 |
| 80 个 | 约 560 行 |
| 150 个 | 约 1050 行 |

**问题不是"行数多"，而是"重复"** —— 同样的 `route`、`codec`、`endian` 被抄了 80 遍。

### 1.2 三种省力手段

#### 手段① 默认值继承：把重复的提上去一次

```yaml
addressing_defaults:
  route:  [plc.eth0, plc.rs485_1]     # ← 只写一次，下面全部继承
  codec:  u16
  endian: big
  access: read
```

#### 手段② 块映射：连续寄存器 = 一条规则 + 若干命名

```yaml
addressing:
  - block: vfd                        # ← 16 个寄存器共用这一条规则
    base: { slave: 5, func: 0x03, addr: 0x0100 }
    layout: u16[16]
    scale: 0.01
    fields:                           # ← 只给"测试要用"的点起名
      - { offset: 0, name: vfd.freq,       unit: Hz }
      - { offset: 1, name: vfd.current,    unit: A,  scale: 0.1 }
      - { offset: 2, name: vfd.dc_bus,     unit: V,  scale: 0.1 }
      - { offset: 7, name: vfd.fault_code, scale: 1 }
      # 没命名的点照样能读：vfd[3]
```

#### 手段③ 扫表生成骨架：让 agent 干苦力

```
  embsite data scan --slave 5 --range 0x0100:0x0140 --out addressing/vfd.yaml
        │
        ├─ 扫出所有可读寄存器，生成带 offset 的骨架 yaml
        └─ 人只需要给 10~20 个重要点补名字
```

### 1.3 工作量对比（以 80 个寄存器为例）

```
  逐点全量手写      ████████████████████████████████████   ~480 行
  块映射+defaults   ██                                      ~25 行
  扫表+人工补名     ▌                                      人写 ~10 行
```

### 1.4 一条原则

> **addressing 不是设备手册的数据库，而是"测试用到的那部分语义子集"。**

80 个寄存器里真正需要语义名的通常只有 10~20 个，其余用 `embsite data read --addr %MWxxx --raw` 裸读兜底。不要为了"完整"而穷举 —— 穷举的代价是三个月后没人愿意改它。

---

## 图 1B · 从代码生成 addressing（agent 能读代码）

### 1B.1 四个来源，可信度不一样

```
  代码里的寄存器定义             能给出：地址 + 名字
  #define REG_VFD_FREQ 0x0100     ── 地址最准
  enum / const struct[]           缺：量纲、单位、范围
        │
        ├──────────────┐
        ▼              ▼
  ┌───────────┐  ┌──────────────────────────────────────
  │ 编译产物   │  │ 设备手册 / CSV / Excel
  │ DWARF     │  │   能给出：量纲、单位、范围、精度
  │ 符号表     │  │   ── 量纲最准，地址常错位
  └───────────┘  └──────────────────────────────────────
        │
        ▼
  ┌──────────────────────────────────────────────────────
  │ 上机扫描  embsite data scan
  │   能给出：存在性、当前值    ── 能验证，不能命名
  └──────────────────────────────────────────────────────

  倍福特例：.tmc（TwinCAT 符号导出）自带符号名+类型+偏移 → 最干净的一手来源
  台达特例：ISPSoft 导出 tag CSV → --format csv 直接导入
```

### 1B.2 七步管线

```
① extract   从代码抽候选全集   embsite addressing extract --lang c --roots src include
       │
       ▼
② import    从手册/CSV 补量纲   embsite addressing import --format csv --in regs.csv
       │
       ▼
③ gaps      列出覆盖缺口        embsite addressing gaps --site line3 --json
       │                       └─►  {"covered":23,"missing":64,...}  ← agent 的待办
       ▼
④ agent     读代码/手册补 name / scale / unit     ← 这一步是 agent 的活
       │
       ▼
⑤ merge     合并 + 冲突检测      embsite addressing merge _gen_*.yaml -o addressing/vfd.yaml
       │
       ▼
⑥ verify    上机逐个读、比对合理性   embsite addressing verify --site line3 --block vfd
       │
       ▼
⑦ explain   反查来源与验证状态    embsite addressing explain vfd.freq
```

### 1B.3 生成物必须带出处与置信度

```yaml
fields:
  - offset: 0
    name: vfd.freq
    unit: Hz
    scale: 0.01
    source:
      - { kind: code, file: src/vfd_regs.h, line: 42 }
      - { kind: csv,  file: docs/regs.csv,  row: 7 }
    confidence: verified        # exact | inferred | verified
```

```
  exact      代码里明确定义（地址+名字）      → 可读，不可断言
  inferred   量纲从命名/手册推出来的          → 只能探索，不可断言
  verified   上机读过，值落在物理合理区间      → 可断言、可写
                     │
                     ▼
  ★ 门禁：断言引用 confidence != verified 的点 → exit 37 ADDRESSING_UNVERIFIED
```

### 1B.4 为什么门禁是这一节的重点

```
   agent 读代码生成映射  ──►  很容易
   agent 生成一个错 10 倍的 scale  ──►  同样容易
                     │
                     ▼
   没有门禁： 跑出"全部通过" → 三天后你才发现测的是假象
   有门禁：   立刻 exit 37   → 逼你 verify 一次
```

**能力越强，置信度标注越是必需的护栏。**

---

## 图 2 · 数据库表结构

### 2.1 主体：一次 run 写了哪些表

```
┌────────────────────────────────────────────────────────────────
│ sites                                  site.yaml 变动时留一份原文快照
│ id · name · digest · snapshot · created_at
└──────────────────────────┬─────────────────────────────────────
                           │ 1 site : N runs
                           ▼
┌────────────────────────────────────────────────────────────────
│ runs                            一次执行 = 一行，很小，永久保留
│ id · uuid · command · args_json
│ started_at · ended_at · ok · exit_code
│ client · session · safety_mode   ← 审计：谁调的、什么策略下
│ git_commit · host_fingerprint    ← 排代码问题 / 排环境问题
└──┬──────────────────────────────────────────────────────────────
   │
   ├─ events          seq · ts · kind · payload        结构化动作（几十行）
   ├─ streams         channel · artifact · lines · bytes  原始日志的指针（1 行）
   ├─ asserts         name · ok · detail · evidence     判定结果（几行）
   └─ run_artifacts    role · sha256                      工件归属

   指针怎么走：
     streams.artifact_sha256 ─┐
     run_artifacts.sha256 ────┴──► artifacts.sha256
     asserts.evidence ───────────► events.seq  或  (stream_id, offset)

┌────────────────────────────────────────────────────────────────
│ artifacts              按内容寻址：同样内容全库只存一次
│ sha256 (PK) · size · kind · relpath
│   ├ ELF / HEX
│   ├ 原始 RTT / 串口日志（压缩）      ← 几万行的都堆在这里
│   ├ 构建日志
│   └ 导出的报告 / jsonl
└────────────────────────────────────────────────────────────────
```

**读法**：`runs` 是树干，四个子表是树枝；**只有 `artifacts` 横向共享** —— 它按内容哈希去重，所以同一个 ELF 烧 50 次、同一段日志被多个 run 引用，都只占一份空间。

### 2.2 关联层与冷层

```
┌────────────────────────────────────────────────────────────────
│ relations                       run ↔ run 的网状关系（不是 1:N）
│ a_run ↔ b_run : same_root_cause / supersedes / ...
│ author · created_at
└────────────────────────────────────────────────────────────────

┌────────────────────────────────────────────────────────────────
│ annotations                     人的结论（tag / note）
│ run_id · kind · namespace · value · author
└────────────────────────────────────────────────────────────────

┌────────────────────────────────────────────────────────────────
│ archives                        冷层指针（events 归档后指向这里）
│ run_id (PK) · path · sha256 · events_count
└────────────────────────────────────────────────────────────────

┌────────────────────────────────────────────────────────────────
│ 删除策略
│   prune 只删热层 events，删之前先写好 archives 指针
│   永不删除：runs · asserts · annotations · relations
└────────────────────────────────────────────────────────────────
```

### 2.3 mermaid 版（Obsidian 里直接渲染）

```mermaid
erDiagram
    sites ||--o{ runs : "site_id"
    runs  ||--o{ events : "run_id"
    runs  ||--o{ streams : "run_id"
    runs  ||--o{ asserts : "run_id"
    runs  ||--o{ run_artifacts : "run_id"
    runs  ||--o{ annotations : "run_id"
    runs  ||--o{ archives : "run_id"
    runs  ||--o{ relations : "a_run"
    artifacts ||--o{ run_artifacts : "sha256"
    artifacts ||--o{ streams : "sha256"

    runs {
        int  id PK
        text uuid
        text command
        text started_at
        text ended_at
        int  ok
        text client
        text session
        text safety_mode
    }
    streams {
        int  id PK
        text channel
        text artifact_sha256
        int  lines
        int  bytes
    }
    events {
        int  seq PK
        text ts
        text kind
        text payload
    }
    asserts {
        text name PK
        int  ok
        text evidence
    }
    artifacts {
        text sha256 PK
        int  size
        text kind
        text relpath
    }
```

---

## 图 3 · 关联与查询机制

### 3.1 写入路径：一次 run 的数据怎么分层落地

```
   硬件原始字节 ──────────────►  artifacts/ab/abcdef….log     压缩，几万行
                                        │ 只写一个指针
                                        ▼
                                     streams                1 行
   动作 / 状态变化 ───────────►  events                       几十行
   判定结果 + 证据 ───────────►  asserts                      几行
   整体元信息 ────────────────►  runs                         1 行

   ──────────────────────────────────────────────────────────────
   热层增量   ≈ 20 KB / run
   对照      逐行事件化 ≈ 2 MB / run          ← 100 倍差距
```

### 3.2 读取路径：复盘时的四条路

```
  ① 趋势 / 失败率    ──► runs + asserts ──────────►  结论层，永远快
      "这现场最近为什么老失败"

  ② 那次到底咋了     ──► events ─► streams ─► artifact
      "把 #42 那次前后 20 行给我"                   按偏移取上下文

  ③ 全文找某个报错   ──► FTS5 索引 ───────────────►  直接命中 run + 行号
      "0xDEADBEEF 在哪出现过"

  ④ 这跟哪次有关系   ──┬─► 自动推导（SQL 现算，不落库）
      "是不是同一个毛病" │     同 commit / 同 artifact / 同 site / 同断言失败
                       └─► 人工标注（落 relations / annotations）
                             上次你自己写下的 root-cause 结论
```

### 3.3 为什么"机器能算的不落库"

```
  若把"同 commit 的 run"冗余存成一张表：

     commit A  ──►  run#1, run#2        ← 写入时存了一份
     后来补录 run#0（同属 commit A）
     表里没有 run#0                      ← 数据不一致了

  若查询时现算：

     SELECT * FROM runs WHERE git_commit = 'A'
       → 永远正确，因为唯一真相只在 runs 一处
```

反面：**人给的关联必须落库**，因为机器永远推不出来。

```
  "这次故障和 #1234 是同一个根因"
        │
        └─ 推导？做不到

  relations(a_run=#42, b_run=#1234, kind=same_root_cause, author=human)
```

### 3.4 数据温度：指数增长下保持查询快

```
   热   events / asserts / streams 元数据        90 天    SQLite      小，随时可查
        │
        │  prune（先写好 archives 指针）
        ▼
   温   原始日志 artifact（压缩）                1 年     artifacts/  大，按需取
        │
        ▼
   冷   run 摘要 + 人的标注 + Obsidian 报告      永久     结论层+vault  极小，永远可查

   查询历史 → 只碰热 + 冷（都小）        看细节 → 按 run_id 进温层（大但局部）
```

---

## 图 4 · FTS5 是什么，"范围"是什么

### 4.1 FTS5 = 倒排索引

```
 ① 把日志切成"文档"（一条可搜文本单元）

      原始日志 5 万行
        ├─ 文档#1   BOOT v1.2.3
        ├─ 文档#2   ERR 0xDEADBEEF at 0x0800
        └─ 文档#3   TEST PASS

 ② 分词（unicode61）

      "ERR 0xDEADBEEF at 0x0800"  ──►  err · 0xdeadbeef · 0x0800

 ③ 建倒排表 —— 这一步才是"索引"，占空间的就是它

      ┌──────────────────────────────────────────────
      │ 0xdeadbeef  →  [run#42 文档#2]
      │ pass        →  [run#42 文档#3, run#39 文档#7]
      │ boot        →  [run#42 文档#1, ...]
      └──────────────────────────────────────────────

 ④ 查询（不用扫全表）

      embsite search "0xDEADBEEF"
           └─► 查倒排表 ─► run#42 文档#2
                 └─► 按偏移去 artifact 取那几行上下文
```

| | 没有 FTS5 | 有 FTS5 |
|---|---|---|
| 做法 | 把 5 万行读出来逐行 `grep` | 查倒排表 |
| 一次耗时 | 几十秒 ~ 几分钟 | 几毫秒 |

### 4.2 "范围" = 上面第 ① 步把哪些数据拿来建索引

```
          一个 run 的数据
   ┌────────────────────────────────────────────────────────────
   │ 结构化部分（几十行）
   │   events.payload · expect.hit 命中行 · 错误码 · 断言名
   │      ◄── 窄：默认就把这些建索引   fts.scope = events
   │
   │ 原始部分（几万行）
   │   artifacts 里的 RTT / 串口日志全文
   │      ◄── 宽：可选，把这些也切词建索引   fts.scope = streams
   └────────────────────────────────────────────────────────────
```

| | 窄（`events`） | 宽（`streams`） |
|---|---|---|
| 索引内容 | 结构化事件的 payload + 命中行 | 外加 artifact 里**任意**日志行 |
| 索引体积（实测） | 原始日志的 **3.7%** | contentless **111%** / +only_failed **7.9%** |
| 能搜到什么 | 我标记过的关键行 | 任何出现过的一行 |
| 写入开销 | 几乎无 | 每次落盘都要分词 |

**实测（本机，15 万行 / 5.9 MB）**

| 项目 | 数字 |
|---|---|
| 窄索引 DB | 224 KB（3.7% of raw） |
| 宽索引 contentful | 14.5 MB（244%，索引里又存了一份原文，浪费） |
| 宽索引 contentless | 6.6 MB（111%） |
| contentless + only_failed | 0.47 MB（**7.9%**，覆盖 24/300 run） |
| 全库搜 `0xDEADBEEF`：暴力扫文件 | 47.2 ms |
| 全库搜 `0xDEADBEEF`：FTS5 | **0.13 ms（373×）** |

**互补关系（这是"范围"真正要回答的问题）**

| 查什么 | 窄索引 | 宽索引 |
|---|---|---|
| `"smoke.led"` 断言名 | 324 | **0** |
| `"timeout"` 事件文本 | 24 | **0** |
| `"0xdeadbeef"` 原始日志字节 | **0** | 96 |

**诚实的一句**：15 万行时暴力扫只要 47 ms，你肉眼分不出快慢。FTS5 真正兑现价值要到百万行以上并且频繁查询时；它另一个隐形好处是**直接返回 run_id + 行号**，暴力扫还得自己拼来源。

### 4.4 建议（已按实测确定）

```yaml
# 默认：窄
fts: { scope: events }

# 需要全文检索任意日志时开启
fts:
  scope: events
  streams:
    enabled: true
    contentless: true     # ★ 不重复存原文：244% → 111%
    only_failed: true     # ★ 只索引失败的 run：→ 7.9%
```

`only_failed: true` 是实用折中：**失败才有复盘价值**，成功的 run 没人回头看。索引体积只跟"失败次数"成正比，而不是跟"全部跑批次数"成正比。

---

## 图 5 · `safety.mode` 到底管什么

### 5.1 三层，只有第三层归它管

```
                   你的开发机
 ┌──────────────────────────────────────────────────────────────────
 │ ① 文件读写
 │      读源码 · 写报告 · 写 Obsidian 笔记
 │      └─ 归操作系统权限管，embsite 不管
 │
 │ ② 数据库 / artifact 读写
 │      存事件、存日志、查询
 │      └─ 永远由 embsite 自己读写；agent 通过命令查，不直接碰库
 │
 │ ③ ★ 对物理目标的"写"操作 ★   ← safety.mode 只管这一层
 │      ┌────────────────────────────────────────────────────────
 │      │ flash 擦除 / 写入          option bytes 修改
 │      │ 目标内存写 (mem write)     解除读保护
 │      │ PLC / 设备寄存器写         继电器 / 使能（未来 M4）
 │      └────────────────────────────────────────────────────────
 └──────────────────────────────────────────────────────────────────
```

### 5.2 三档只影响第 ③ 层

```
                      open    guarded    readonly
   ────────────────────────────────────────────────
   ① 文件读写          不管     不管       不管
   ② 数据库读写        不管     不管       不管
   ③ 设备写操作        允许     需令牌     拒绝      ← 只有这一行在变
   ────────────────────────────────────────────────
   读日志 / 查询       允许     允许       允许
   flash 读 / 抓 RTT   允许     允许       允许
```

### 5.3 一句话

> **`safety.mode` 不是"日志权限"，也不是"数据库权限"，而是"能不能让硬件动起来"的开关。**

- 想让 agent 连日志都不能读？那是 OS 文件权限或 DB 权限的事，不归它管。
- 想让它只读日志、绝不碰设备？`mode = readonly` 一行搞定。

---

## 附：图与设计文档的对应关系

| 图 | 对应章节 | 回答的问题 |
|---|---|---|
| 图 1 · addressing 长度 | §5.1.4 / §5.1.4.1 | 几十个寄存器要写多少行 |
| 图 1B · 从代码生成 | §5.1.4.2 | agent 读代码怎么产出这张表、怎么防它生成错的 |
| 图 2 · 表结构 | §6.3 / 附录 D | 数据库长什么样 |
| 图 3 · 关联与查询 | §5.4 / §6.5 | 日志怎么关联、复盘怎么查 |
| 图 4 · FTS5 | §6.5.2 / §6.5.5 | 全文索引怎么工作、范围怎么选（含实测数字） |
| 图 5 · safety.mode | §5.6.3 | 这个开关到底管什么 |
