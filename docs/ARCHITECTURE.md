# embsite —— 面向 agent 的开源嵌入式技能工具包

**设计方案 v0.6** ｜ 2026-11-27 ｜ 状态：**已定名 embsite，进入 M0 开发**

> 一句话定位：**An agent-agnostic embedded site toolkit with replayable evidence.**
> 让任何能执行 shell 的 agent，通过一张"现场拓扑图"操作整条数据链路（PC ↔ MCU ↔ PLC ↔ 设备），
> 并留下可回放、可归档、可交接的证据。

---

## 变更摘要（v0.1 → v0.6）

| # | 变更 | 原因 |
|---|---|---|
| 1 | **核心抽象 `bench` → `site`（现场）**，形态从"设备清单 + 参数"改为**有向图**（Node / Port / Link） | 工位不是本质；本质是现场物理数据流的走向。设备清单表达不了"PLC 在中间做中转" |
| 2 | **`services`（能力）从设备移到 Link 上** | 能不能读变频器，取决于 `PC→PLC→VFD` 每一跳是否支持中转，而不是变频器自身"会读写" |
| 3 | 新增 **`addressing`（跨跳语义寻址）** | 联调 bug 大多出在 `%MW120` ↔ Modbus 寄存器 ↔ 变频器参数 的地址换算上，必须显式建模 |
| 4 | 新增 **拓扑派生能力**：`topo show --mermaid` / `topo path` / `topo validate` | 让图不只是描述，而是能自检、能出图、能算路由 |
| 5 | **`build` 纳入核心范围**，三级能力降级（full / partial / unsupported），**禁止静默跳过** | 你能用 PlatformIO CLI 自动构建；Keil 等 GUI 工具有降级路径但不是"不管" |
| 6 | **存储改为 SQLite（WAL）+ 内容寻址 artifacts**，jsonl 降为交换/回放格式 | 程序与数据分离；文件树无法查询、无法事务化、无法跨 run 比对 |
| 7 | 新增 **程序 / 声明式配置 / 运行时数据 三分离**原则与路径规范 | 同上，这是本版最重要的架构约束 |
| 8 | 新增 **Obsidian 归档**（报告 + `.canvas` 拓扑图） | 你选 Obsidian；它是纯文件、脱离 agent 与 host |
| 9 | 里程碑重排：M0 = 纯骨架（无硬件可跑、可 CI），M1 = 真实垂直切片 | 原 M0 混了"骨架"和"上板"，拆开后第一步就能在无板机器上验证 |
| 10 | 新增退出码 31/32/33/34（构建失败 / 产物过期 / 构建未验证 / 产物与镜像不一致） | 让"烧录前必须确认镜像来自本次构建"从口头约定变成机器强制 |
| 11 | 电源/继电器自动化：**明确不做**（延后） | 自动上电复位设备普及度低，不值得占用 schema 复杂度 |
| 12 | 存储增加 **`Store` 接口隔离**，SQLite 只是默认实现；明确 PostgreSQL 的切换条件与可迁移 DDL 约束 | 保证"将来能上 PG"与"现在就 5 分钟跑起来"不冲突 |
| 13 | 新增 **§5.6 安全模型**：区分**防呆（硬边界，永开）** 与 **防人（人证，可配置）**，人证用**信息通道隔离**而非逻辑判断 | 双层权限若处理不当会倒挂（prompt 注入可驱动物理设备）或重复拦截（人被训练成无脑绕过） |
| 14 | 新增退出码 **36 OUT_OF_RANGE**（防呆）与 40 SAFETY_REFUSED（防人）分离 | 两者语义不同，混用会让 agent 无法判断"改参数"还是"找人" |
| 15 | **事件流分层：原始日志永不进 `events` 表**，改为 `streams` + artifact + 偏移引用 | 自动化跑批日志指数增长；逐行事件化会让 DB 两天就爆 |
| 16 | **§5.6 安全模型整节重写**：撤销 nonce/`embsite confirm` 方案，改为**单一控制平面**（审批只在 harness） | v0.3 的方案要求人直接敲命令行，违反"人通过 agent 使用工具"的原则，且审批结果回不到 agent 循环 |
| 17 | 新增 **§6.5 关联与查询**：区分机器可推导关联与人工标注关联、五种复盘问法、数据温度三层 | 数据库的意义是查询；复盘价值全在"日志之间" |
| 18 | Schema 新增 `streams` / `annotations` / `relations` / `archives` / `runs.client+session` | 支撑日志分层、人的标注、关联与审计 |
| 19 | 新增 **§5.1.4.2 从代码生成 addressing**：extract / import / gaps / merge / verify / explain 七步管线 + `confidence` 三档 + 断言门禁 | agent 能读代码，这张表就该可生成；但更要能区分"哪一条不可信" |
| 20 | 新增退出码 **37 ADDRESSING_UNVERIFIED** / **38 ADDRESSING_CONFLICT** | 防止用猜错的映射跑出假通过 |
| 21 | 新增 **§6.5.5 FTS5 实测结论**，并修正原"1/3~1/2"的错误估算 | 15 万行实测：窄索引 3.7%、宽索引 contentless+only_failed 7.9%、查询快 373× |
| 22 | **项目定名为 `embsite`**（emb + site），全文替换 | 原候选名在 PyPI 与 GitHub 组织名均被占用；新名在 PyPI / npm / crates.io / GitHub 组织名四处全空闲 |

---

## 0. TL;DR

| 项 | 结论 |
|---|---|
| 定位 | 命令行工具包 + 纯文本方法库；不依赖 DSH、不依赖任何单一 agent 框架 |
| 核心抽象 | **Site（现场）**：`Node`（端点）/ `Port`（端口）/ `Link`（物理链路 + 协议 + services）构成的有向图 |
| 能力挂载 | **挂在 Link 上**。合法操作 = 从 host 出发到目标的可达路径上每跳都支持该 service |
| 跨跳寻址 | `addressing` 声明语义数据点（`vfd.freq`）及其中转链与地址换算，`embsite data read --point vfd.freq` 自动算路由 |
| 构建 | `build` 适配器：platformio / cmake / make / idf / keil / iar / prebuilt，能力三级降级，**不静默跳过** |
| 运行时数据 | **SQLite（WAL）+ 内容寻址 artifact 库**；jsonl 是导出/回放/入 git 的交换格式 |
| 三分离 | 代码(pip) ｜ 声明式配置(git 文本) ｜ 运行时数据(本地 DB + artifacts) |
| 唯一真相 | **事件流**（`events` 表，可导出 jsonl）。**原始日志不进 events**，走 `streams` + 压缩 artifact + 偏移引用 |
| 查询 | SQLite 作本地真相（SQL 聚合/跨 run 比对/FTS5 全文检索）；`annotate`/`link` 沉淀人的结论 |
| 可测性 | `FlavorFake` + `replay` + `selftest`：**无硬件机器与 CI 全绿** |
| 归档 | `embsite report --obsidian` 直接写 vault（Markdown + frontmatter + mermaid），可选 `.canvas` |
| 安全 | **权限只有一个控制平面**（harness 审批）；embsite 只做硬边界（防呆，永开）+ 静态策略（`open`/`guarded`/`readonly`）+ 审计，**不发起任何审批** |
| 主语言 | Python（ADR-1） |

---

## 1. 问题：你真正会失去什么

把"换电脑/离职/不想用 DSH"拆成三层，可移植性完全不同：

```
L1 能力层  会不会做        烧录、复位、RTT、串口交互、PLC 读写、构建
                          依赖：外部工具（st-link_cli / JLink / pio / pyocd …）
L2 方法层  决定做什么       先只读后写、一次只改一个变量、什么算跑通、何时停下来问人
                          依赖：无（纯文本，天然可移植）
L3 契约层  怎么调、怎么判成功  命令行语法、JSON schema、退出码、事件流、证据链
                          依赖：★ 这一层被 harness 劫持了
```

**被绑死的是 L3。** L1 是公开工具，L2 在你脑子里，只有"agent 用什么姿势调用、拿到什么格式的结果、怎么判定成功"被写进了 DSH 的提示词和工具名里。

解绑方式不是"把脚本抄出来"，而是**把 L3 搬到进程边界上**：

> 任何 agent 只要会执行 shell、会读 JSON、会看退出码，就获得完整能力。
> harness 提供给 agent 的全部价值 = `命令行 + --json + 退出码`。

而 v0.2 补上了更关键的一点：**被绑死的不只是"怎么调"，还有"现场长什么样"**。你脑子里的那张"PC 走 SWD 调 MCU、走以太网配 PLC、PLC 再用 RS485 带变频器"的图，一旦只以 prompt 形式存在，就随 harness 一起消失。所以这张图必须成为**一等公民数据**：可校验、可出图、可 diff、可交接。

---

## 2. 设计目标与非目标

### 目标

1. **换电脑 5 分钟恢复**：`git clone` + `pipx install` + `embsite doctor` + `embsite selftest`（无硬件可跑）。
2. **换 agent 零成本**：CLI 不变；skills 是标准 `SKILL.md`。
3. **换探针零成本**：今天 ST-Link 明天 J-Link，只改 site 的一行 `backend`。
4. **现场可交接**：`site.yaml` + `topo show --mermaid` 就是一张能贴进文档的现场图。
5. **方法可沉淀**：把"你怎么干的"写成**不变量**，并尽可能**由机器强制**而非靠提示词记忆。
6. **结论可复现**：任何"跑通了/修好了"背后有一条能回放的事件流。
7. **对他人可用**：别人 clone 下来，没有你的板子也能跑通示例与测试。

### 非目标（明确不做）

- ❌ 不做 IDE / GUI（不可 CI、不可回放）
- ❌ 不接管工具链安装（`doctor` 只诊断 + 给安装命令，不代跑安装器）；
  重工具链（Zephyr SDK / ESP-IDF / Keil…）**只在 `embsite.lock.yaml` 里记路径**，不打包不下载（§5.7）
- ❌ 不做 RTOS 调试器（不与 GDB 抢地盘，需要时 `embsite gdb` 转交）
- ❌ 不把 MCP 当主形态（ADR-3）
- ❌ **不做电源/继电器自动化**（延后；自动上电复位设备普及度低，不值得污染 schema）
- ❌ 不追求"支持所有芯片"，只保证**适配器可扩展**

---

## 3. 解绑点：三层落地的载体

| 层 | 载体 | 换 harness 时 |
|---|---|---|
| L1 能力 | `packages/embsite/`（pip 包） | 不动 |
| L2 方法 | `skills/*/SKILL.md`、`playbooks/*.md` | 不动（纯文本） |
| L3 契约 | 命令行 + `--json` schema + 退出码表 + **site.yaml 图模型**（`docs/CONTRACT.md` 当 API 版本化） | 不动，新 harness 重读一遍即可 |
| — | harness 薄清单：`dsh-plugin.json` / `.claude-plugin/` / `AGENTS.md` / `.cursor/rules` | **只有这几行要重写** |

设计纪律（写进 CONTRIBUTING，CI 里用脚本检查）：

1. `packages/embsite/` **禁止 import 任何 harness SDK**，禁止出现 DSH/Claude/OpenAI 字样。
2. 每个命令**必须**有 `--json`；人类可读输出是二等的。
3. 退出码与 `error.code` 是公开 API，改动需 bump 次版本 + CHANGELOG。
4. skills / sites / suites 里**禁止**硬编码 `COM3`、绝对路径；只能写匹配器与逻辑名。
5. **运行时数据永不写入 git 仓库**（`.gitignore` 默认拦截，`fixtures/` 是唯一例外且需显式导出）。

---

## 4. 总体架构

### 4.1 目录结构

```
embsite/
├── pyproject.toml
├── README.md
├── AGENTS.md                     # 通用 agent 入口（Codex/Cursor 系）
├── LICENSE                       # Apache-2.0
├── CONTRIBUTING.md               # 上述 5 条纪律
├── embsite.lock.yaml             # ★ 重工具链的路径与变量（§5.7），只记"在哪"
├── .gitignore                    # ★ 拦截 *.db / runs/ / artifacts/
│
├── packages/embsite/              # ★ 唯一实现层
│   ├── cli.py                    # 参数 → service 转译，无业务逻辑
│   ├── contract/                 # JSON schema、退出码、错误类型、版本
│   ├── site/                     # ★ 现场图模型
│   │   ├── model.py              #   Node / Port / Link / Service
│   │   ├── loader.py             #   yaml → 图，含 schema 校验
│   │   ├── graph.py              #   可达性、路径搜索、service 求交
│   │   ├── validate.py           #   拓扑一致性检查（§5.1.5 清单）
│   │   ├── addressing.py         #   ★ 跨跳语义寻址与换算
│   │   └── render.py             #   mermaid / dot / Obsidian .canvas
│   ├── build/                    # ★ 构建适配器
│   │   ├── base.py               #   Builder 协议 + BuildCapability
│   │   ├── platformio.py, cmake.py, make.py, idf.py
│   │   ├── keil.py, iar.py       #   partial 能力，解析日志
│   │   └── prebuilt.py           #   unsupported 时的降级路径
│   ├── flavor/                   # 烧录范式（≠探针）
│   │   ├── swd/                  #   Cortex-M：stlink | jlink | pyocd | openocd
│   │   └── esp/                  #   esptool（UART / USB-JTAG）
│   ├── transport/                # RTT、串口、ROM-bootloader 等数据通道
│   ├── plc/                      # modbus.py（台达）、ads.py（倍福）
│   ├── store/                    # ★ 运行时数据层
│   │   ├── db.py                 #   SQLite 连接、WAL、迁移
│   │   ├── schema.sql
│   │   ├── events.py             #   事件写入（事务化）
│   │   ├── artifacts.py          #   内容寻址存取
│   │   └── exchange.py           #   jsonl 导入/导出
│   ├── replay/                   # 用事件流驱动 FlavorFake
│   ├── assertx/                  # 断言引擎（只读 events 表）
│   └── report/                   # 报告渲染（md / obsidian / json）
│
├── sites/                        # ★ 声明式：现场拓扑（进 git）
│   ├── _template.yaml
│   ├── nucleo-f411-swdup.yaml    # 单机最小现场
│   └── line3-plc-vfd.yaml        # PC↔PLC↔VFD 三联现场示例
├── suites/                       # 声明式：测试套件
├── skills/                       # 声明式：agent 技能
├── playbooks/                    # 方法论文长文
├── fixtures/                     # 录制的 jsonl（唯一允许进 git 的运行时数据）
│
├── docs/
│   ├── CONTRACT.md               # 命令行 / JSON / 退出码 / site schema = 公开 API
│   ├── ARCHITECTURE.md
│   ├── STORAGE.md                # 三分离 + DB 设计
│   ├── hardware-acceptance.md    # 每周 30 分钟人工验收清单
│   └── ADR/
│
├── .claude-plugin/               # Claude Code 薄清单
├── dsh-plugin.json               # DSH 薄清单
└── .github/workflows/ci.yml      # ★ 无硬件 CI
```

### 4.2 运行时拓扑

```
              agent（任意：DSH / Claude Code / Codex / 裸 shell）
                          │  读 skills/**.md（纯文本）
                          │  进程边界：shell + --json + exit code
                          ▼
              ┌─── embsite CLI ───┐                    ← 唯一实现
        ┌──────────────┼───────────────┬──────────────┐
        ▼              ▼               ▼              ▼
   site/graph     build 适配器     flavor+transport    plc
  （现场图讲解） （pio/cmake/keil） （swd/rtt/uart） （modbus/ads）
        │              │               │              │
        └──────────────┴── events ─────┴──────────────┘
                          │
                          ▼
        ┌─── SQLite(WAL) + artifacts ───┐   ← 唯一真相（运行时数据，不进 git）
                          │
        ┌─────────────────┼─────────────────┐
        ▼                 ▼                 ▼
   replay(无硬件)     report.md        Obsidian vault
```

---

## 5. 核心契约

### 5.1 契约一：Site —— 现场是一张图，不是一张清单

#### 5.1.1 为什么不能是设备清单

真实现场里，"能做什么"由**链路**决定，不由设备决定：

| 现象 | 设备清单能表达吗 | 图能表达吗 |
|---|---|---|
| PC 直连 MCU 的 SWD，能烧录 | ✅ | ✅ |
| PC 走以太网配 PLC，能读写寄存器 | ✅ | ✅ |
| PC 无法直连变频器，只能经 PLC 中转读它的参数 | ❌ | ✅ |
| 现场有第二个 Modbus 主站抢总线（冲突） | ❌ | ✅（`validate` 能查出） |
| 想监听 PLC↔变频器的 RS485 但又不干扰 | ❌ | ✅（`kind: tap`） |
| `%MW120` 到底对应变频器哪个参数、怎么换算 | ❌ | ✅（`addressing`） |

所以 v0.1 里 `services: [flash, reset, rtt]` 写在设备上是不够的——**它是链路的属性**。

#### 5.1.2 三元组：Node / Port / Link

- **Node**：现场的一个端点。`kind` ∈ `host | probe | mcu | plc | device | gateway | tap`。
  `host` 就是跑 agent 的那台 PC，**所有命令的起点**。
- **Port**：Node 上的一个挂接点（`mcu.swd`、`mcu.usart0`、`plc.eth0`、`plc.rs485_1`、`vfd.rs485`）。
  端口上挂**物理参数**（波特率、校验、IP、slave id、终端电阻…）——因为这些是"线"的属性，不是"设备"的属性。
- **Link**：连接两个 Port（host 侧可省略 port）。Link 上挂**协议**、**方向/主从角色**、**services**、以及"这一跳是否需要中转"。
- **Segment（物理段）**：Link 上的一个**纯标注字段** `physical.segment`，声明这条链路接在哪根总线上（`segment: rs485_1`）。
  一根 RS485 上挂多个从站时会有多条 Link 共享同一个 segment，但图仍然是**点对点的边**——
  **总线是校验时的派生视图，不是存储概念**（`validate` 用它查双主站 / 波特率不一致 / 终端电阻）。
  > 为什么不引入 `kind: bus` 的超边：`available(service, from, to)` 的路径代数依赖"一条边连两个端点"，
  > 一旦出现带 `members[]` 的超边，`topo path` / `topo explain` / relay 语义全都要特判。
  > `topo show --mermaid` 可以把同 segment 的链路聚合成一根总线渲染，但那只是**渲染投影**。

**services 的求交规则（核心算法）**

```
available(service, from=host, to=target)
  = ∃ 一条路径 path: from → … → to
    使得 path 上每一条 link 都满足 service ∈ link.services
```

> **例外（实现期补的，见文末 v0.6.1）**：**`host ↔ probe` 之间的链路不需要声明 services**。
> `flash` / `mem` / `rtt` 是**探针**的能力，不是那根 USB 线的能力；要求 USB 线声明
> `[flash, reset]` 等于把物理接插误当成协议能力。
> **豁免只对 probe，不对所有 host 链路**——`host ↔ plc.eth0` 本身就是 Modbus TCP 那一跳，
> `write` 必须在那里声明，否则"能不能写设备"的求交会漏掉一整层。
> 不加这条例外，本节的示例自相矛盾：`usb-dbg` 没写 services，按原文就烧不了 mcu。
> 这是"先写代码"的价值：纸面上看不出的规则冲突，跑一次 `topo path` 就露出来了。

举例：要 `read` 变频器 `vfd`，路径 `host → plc.eth0 → plc.rs485_1 → vfd.rs485`。
- `host↔plc.eth0` 有 `read` ✅
- `plc.rs485_1↔vfd.rs485` 有 `read` ✅
→ 可达（but 语义是"经 PLC 中转"）。而 `plc.rs485_1↔vfd.rs485` 上**没有** `flash`，所以 `flash --to vfd` 直接拒绝并解释原因。

命令失败时不是一句 "cannot reach"，而是：

```
✗ SAFETY_REFUSED / TOPO_UNREACHABLE
  service "write" 无法到达 vfd：
  path host→plc.eth0→plc.rs485_1→vfd.rs485 上，链路 plc-rs485 未声明 write。
  → 若要经 PLC 写变频器，请在 sites/line3.yaml 的 plc-rs485 增加 services: [read, write]
    并在 addressing 中声明对应数据点（写操作需人确认）。
```

#### 5.1.3 service 注册表（收敛词汇，避免每个 site 自造）

| service | 含义 | 典型承载链路 |
|---|---|---|
| `flash` | 擦写目标存储器 | SWD / UART bootloader / esptool |
| `reset` | 硬件或软复位 | SWD / RTS-DTR / 指令 |
| `mem` | 读写目标内存 | SWD |
| `rtt` | RTT 双向通道 | SWD(J-Link/pyOCD) |
| `console` | 单向下行日志 | UART |
| `shell` | 请求-响应式交互 | UART |
| `read` / `write` | PLC/设备的语义读写 | Modbus / ADS |
| `tap` | 被动监听（不发言） | 并联 RS485 / 镜像口 |
| `power` | 上电/断电（预留，本期不实现） | 继电器 / 可编程电源 |

#### 5.1.4 addressing：跨跳语义寻址（联调的核心）

**先给类比**：做 CAN 的时候有 **DBC 文件**——它把"一串原始字节"翻译成 `EngineSpeed = 1500 rpm`，规定起始位、长度、量纲、范围、有无符号。**Modbus / ADS 没有 DBC**，所以联调时这些换算只能靠人手算、靠脑子记、靠注释传。**addressing 就是给现场补一份"Modbus 的 DBC"。**

**为什么叫"跨跳"**：数据从 host 出发到目标要经过若干条 link，**每一跳（hop）有独立的寻址规则**。以"PC 想知道变频器频率"为例——注意 PC 根本连不上变频器：

```
   host ──[跳1 · Modbus TCP]──> PLC ──[跳2 · Modbus RTU]──> 变频器
          unit_id=1                    slave_id=5
          读 %MW120                    读寄存器 0x0100
          得到 1234                    得到 1234
          ↑ PC 只能碰到这一层           ↑ 真正要的东西
                    （PLC 程序里用轮询把变频器值搬到 %MW120）
```

同一个"频率"，在三个位置有三种表达，每一处都可能错：

| 位置 | 表达 | 陷阱 |
|---|---|---|
| 变频器手册 | 参数 `P0.04` = 寄存器 `0x0100`，值 1234，单位 0.01Hz | 手册版本不同，地址会变 |
| PLC 程序 | `%MW120` = 1234 | `%MW` 编号 ↔ Modbus 4x 偏移换算各家不同（40001 还是 40121？差 1 是最经典的坑） |
| PC 侧代码 | 读 40121 | 还可能错：功能码用 03 还是 04、大端还是小端、有符号还是无符号 |

**这四五个魔数现在散落在你脑子里、prompt 里、测试脚本里。** 换个人、换台电脑、或者三个月后你自己，都未必拼得回来——这正是这个仓库要解决的问题。

所以把语义数据点声明成**一等公民**，一条记录 = 一个语义数据点的完整换算链：

```yaml
addressing:
  - name: vfd.freq
    describe: 变频器运行频率
    via: mirror                            # ★ 必填：mirror | proxy | direct（R-03）
    route: [plc.eth0, plc.rs485_1]        # 中转链（可省略，自动求最短路）
    plc_mirror: "%MW120"                  # via=mirror 时读它（pc→plc 一跳）
    mirror_max_age_ms: 500                 # ★ mirror 必填：超过就返回 STALE_MIRROR
    target: { slave: 5, func: 0x03, addr: 0x0100, count: 1, codec: u16 }
    scale: 0.01                            # 原始值 × scale = 工程值
    unit: Hz
    access: read                           # read | write | readwrite
    safe_range: { min: 0, max: 50 }        # ★ 写超范围直接拒绝

  - name: vfd.freq.direct
    describe: 同一数据的 proxy 取法（PLC 透传，不读镜像，无过期问题）
    via: proxy                             # PLC 必须支持代理透传，否则 validate 直接拒绝
    route: [plc.eth0, plc.rs485_1]
    target: { slave: 5, func: 0x03, addr: 0x0100, count: 1, codec: u16 }
    scale: 0.01
    unit: Hz
    access: read
```

效果：

```bash
embsite data read  --site line3 --point vfd.freq --json
# → via:"mirror"  path:["host","plc.eth0"]  raw:1234  value:12.34  unit:"Hz"
#   age_ms:38  latency_ms:12
#   镜像超过 mirror_max_age_ms → exit 39 STALE_MIRROR，且该值不得作为断言证据
embsite data write --site line3 --point vfd.freq --value 25.0 --dry-run   # 默认 dry-run
embsite data watch --site line3 --point vfd.freq --interval 200ms         # 轮询进事件流
```

`addressing` 带来的三个直接收益：

1. **断言可写语义**：`assert: vfd.freq in [24.5, 25.5]`，不再写 `%MW120 == 2500`。
2. **写操作有物理边界**：`safe_range` 由 CLI 校验，agent 越不过去。
3. **换设备只改映射**：变频器换成另一个品牌，只改 `addressing`，测试套件不动。

#### 5.1.4.1 几十上百个寄存器怎么写得动（长度控制）

一次一个点地写 YAML，在真实产品上（几十~上百个 Modbus 寄存器）会膨胀到不可维护。三个手段 + 一条原则：

**① 块映射**：连续寄存器用一条规则 + 若干字段名，而不是 N 条独立记录。
**② 默认值继承**：`route` / `codec` / `access` 只写一次，点级只写差异。

```yaml
addressing_defaults:
  route:  [plc.eth0, plc.rs485_1]
  codec:  u16
  endian: big
  access: read

addressing:
  - block: vfd                          # 一整块 16 个寄存器 = 1 条规则
    base: { slave: 5, func: 0x03, addr: 0x0100 }
    layout: u16[16]
    scale: 0.01
    fields:                             # 只给"测试要用"的点起名
      - { offset: 0, name: vfd.freq,       unit: Hz }
      - { offset: 1, name: vfd.current,    unit: A,  scale: 0.1 }
      - { offset: 2, name: vfd.dc_bus,     unit: V,  scale: 0.1 }
      - { offset: 7, name: vfd.fault_code, scale: 1 }
      # 未命名的点仍可读：vfd[3]
```

**③ 扫表生成**：`embsite data scan --slave 5 --range 0x0100:0x0140 --out addressing/vfd.yaml`
（生成物是**独立文件**，由 `site.yaml` 的 `include` 引用，见 R-05；换站点可复用同一份设备映射表）
先扫出所有可读寄存器生成骨架，人只补名字——这正是让 agent 替你干的部分。

**工作量对比（以 80 个寄存器为例）**

| 写法 | 约行数 |
|---|---|
| 逐点全量手写（80 × 6 行） | ~480 |
| 块映射 + defaults + 只命名测试用点 | ~25 |
| 扫表生成骨架 + 人工补名 | 人写 ~10 |

**一条原则**：**addressing 不是设备手册的数据库，而是"测试用到的那部分语义子集"。** 80 个寄存器里真正需要语义名的通常只有 10~20 个，其余用裸读 `--addr` 兜底。不要为了"完整"而穷举。

#### 5.1.4.2 从代码生成 addressing（agent 能读代码，就让它写这张表）

**前提**：agent 能读固件源码、能读 PLC 工程导出、能读设备手册。所以这张表不该手抄，应该**可生成、可校验、可追溯**。

**但先看清一个陷阱**：代码里通常只有「地址 + 名字」，**没有量纲、单位、范围**——而量纲恰恰是联调最容易错的地方。所以能力设计的重点不是"能生成"，而是**"能区分哪一条生成结果可信"**。

**四个来源，可信度不同**

| 来源 | 能给出 | 可信度 |
|---|---|---|
| 代码（`#define` / `enum` / `const struct[]` / 从站 handler 表） | 地址、名字、聚合方式 | **地址最准**，量纲常缺 |
| 编译产物（DWARF / 符号表） | 变量名 ↔ 地址 | 准，但可能被优化掉 |
| 设备手册 / CSV / Excel | 量纲、单位、范围、精度 | **量纲最准**，地址常错位 |
| 上机扫描 | 存在性、当前值 | 能验证，不能命名 |

> 倍福特例：`.tmc`（TwinCAT 符号导出）自带完整符号名 + 类型 + 偏移，是最干净的一手来源。
> 台达特例：ISPSoft 可导出 tag CSV，直接 `--format csv` 导入。

**七步管线**

```
① extract   从代码抽候选全集       embsite addressing extract --lang c --roots src include -o _gen_code.yaml
② import    从手册/CSV 补量纲       embsite addressing import  --format csv --in docs/regs.csv -o _gen_manual.yaml
③ gaps      列出覆盖缺口            embsite addressing gaps --site line3 --json   ← agent 的待办清单
④ agent     读代码/手册补语义名与量纲（这一步是 agent 的活）
⑤ merge     合并 + 冲突检测         embsite addressing merge _gen_*.yaml -o addressing/vfd.yaml
⑥ verify    上机逐个读、比对合理性   embsite addressing verify --site line3 --block vfd
⑦ explain   反查来源与验证状态       embsite addressing explain vfd.freq
```

**生成物必须带出处与置信度**

```yaml
fields:
  - offset: 0
    name: vfd.freq
    unit: Hz
    scale: 0.01
    source:
      - { kind: code, file: src/vfd_regs.h, line: 42 }
      - { kind: csv,  file: docs/regs.csv,  row: 7 }
    confidence: verified          # exact | inferred | verified
```

| confidence | 含义 | 用途 |
|---|---|---|
| `exact` | 代码里明确定义（地址 + 名字） | 可读，**不可断言** |
| `inferred` | 量纲/单位从命名或手册推出的 | **只能探索，不可断言** |
| `verified` | 上机读过，值落在物理合理区间 | 可断言、可写 |

**门禁（本节最关键的一条）**：断言 / 套件只允许引用 `verified` 的点；引用其余 → `exit 37 ADDRESSING_UNVERIFIED`。

> 存在的理由：**agent 读代码生成映射很容易，也很容易生成错的。** 能力越强，置信度标注越是必需的护栏。否则 agent 会拿一个 `scale` 猜错 10 倍的映射跑出"全部通过"，三天后你才发现测的是假象。

**`gaps` 是给 agent 的正式接口**

```json
{"covered": 23, "missing": 64,
 "missing_items": [
   {"addr": "0x0110", "symbol": "REG_VFD_TORQUE", "source": "src/vfd_regs.h:58"},
   {"addr": "0x0111", "symbol": "REG_VFD_VOLT",   "source": "src/vfd_regs.h:59"}
 ]}
```

agent 消费这个列表 → 读对应代码/手册 → 补 `{ name, scale, unit }` → `merge`。**这才是"agent 读代码生成 addressing"的闭环**，而不是一篇让它自由发挥的提示词。

**C 代码里具体识别什么**（可落地清单）

- `#define REG_VFD_FREQ 0x0100`
- `enum reg_vfd { REG_VFD_FREQ = 0x0100, ... }`
- `static const reg_map_t vfd_regs[] = { {0x0100, "freq", 0.01f, "Hz"}, ... }`
- 从站实现里的 `function_code → handler` 表
- 结构体成员 + `offsetof` 推导出的连续块布局

#### 5.1.5 拓扑派生能力

```bash
embsite topo validate --site line3          # 静态自检，见下表
embsite topo show     --site line3 --mermaid   # 贴 Obsidian / GitHub 原生渲染
embsite topo show     --site line3 --canvas    # 生成 Obsidian .canvas 画布文件
embsite topo path --site line3 --from host --to vfd --service read
embsite topo explain --site line3 --point vfd.freq   # 逐跳地址换算展开
```

`topo validate` 的检查清单（这些都是真实会踩的坑）：

| 检查 | 报错 |
|---|---|
| 孤立节点（无任何 link） | `TOPO_ORPHAN_NODE` |
| 孤儿端口（Node 上声明了 Port，但没有任何 Link 接到它） | `TOPO_ORPHAN_PORT` |
| 同一 `physical.segment` 上出现两个 `role: master` | `TOPO_DUAL_MASTER` |
| Link 两端 Port 的波特率/校验不一致 | `TOPO_PARAM_MISMATCH` |
| 同一 RS485 上 slave_id 重复 | `TOPO_DUPLICATE_SLAVE_ID` |
| IP 冲突 / 不在声明子网内 | `TOPO_IP_CONFLICT` |
| 声明了 service 但路径上没人支持 | `TOPO_UNREACHABLE` |
| `addressing.target.addr` 越出功能码范围 | `TOPO_BAD_ADDRESS` |
| `safe_range` 语义错误（min>max） | `TOPO_BAD_RANGE` |
| 探针 SN 与本机 `probe list` 不符 | `PROBE_NOT_FOUND`（运行时） |
| host 节点缺失 | `TOPO_NO_HOST` |

#### 5.1.6 完整示例：`sites/line3-plc-vfd.yaml`

```yaml
site: line3
description: 三号线测试现场 —— PC 经 SWD 调 MCU、经以太网配 PLC、PLC 经 RS485 带变频器

defaults:
  timeout_ms: 5000

nodes:
  host:  { kind: host }
  stl:   { kind: probe, backend: stlink, sn: 0670FF3435345117 }
  mcu:
    kind: mcu
    chip: stm32f411retx
    build:
      backend: platformio
      env: nucleo_f411re
      artifact: .pio/build/nucleo_f411re/firmware.elf
    ports:
      swd:     { role: slave }
      usart0:  { role: slave, baud: 115200 }
      rs485:   { role: master, baud: 19200, parity: even }   # MCU 是这一段的主动方
  plc:
    kind: plc
    driver: modbus-tcp
    ports:
      eth0:    { role: slave, ip: 192.168.1.10, port: 502, unit_id: 1 }
      rs485_1: { role: master, baud: 19200, parity: even, slave_ids: [5, 6] }   # 带 VFD
      rs485_2: { role: slave,  baud: 19200, parity: even, slave_id: 1 }           # 接 MCU
  vfd:
    kind: device
    driver: modbus-rtu
    describe: 台达 VFD-M 变频器
    ports:
      rs485: { role: slave, slave_id: 5 }

links:
  - { id: usb-dbg, a: host,      b: stl }
  - id: swd
    a: stl
    b: mcu.swd
    physical: { transport: swd }
    protocol: { name: cmsis-dap, speed_khz: 4000 }
    services: [flash, reset, mem, rtt]

  - id: vcp
    a: host
    b: mcu.usart0
    physical: { transport: usb, via: stl.vcp }        # 板载 ST-Link 虚拟串口
    match:    { vid: 0x0483, pid: 0x5740 }            # ★ 匹配器，不写 COMx
    protocol: { name: uart }
    services: [console, shell]

  - id: plc-eth
    a: host
    b: plc.eth0
    physical: { transport: ethernet, subnet: 192.168.1.0/24 }
    protocol: { name: modbus-tcp }
    services: [read, write]

  - id: plc-rs485
    a: plc.rs485_1
    b: vfd.rs485
    physical: { transport: rs485, segment: rs485_1, baud: 19200, parity: even, stop: 1, terminator: true }
    protocol: { name: modbus-rtu }
    services: [read]                                   # ★ 只给读；写要走 addressing + 人确认
    relay: { via: plc }                                # PC 不在这一跳上，必须经 PLC 中转

  - id: mcu-rs485                                     # ★ R-02：原示例缺了这条链路
    a: mcu.rs485
    b: plc.rs485_2
    physical: { transport: rs485, segment: rs485_2, baud: 19200, parity: even, stop: 1, terminator: true }
    protocol: { name: modbus-rtu }
    services: [read, write]

addressing:
  - name: vfd.freq
    describe: 变频器运行频率
    via: mirror                            # ★ 必填（R-03）：mirror | proxy | direct
    mirror_max_age_ms: 500
    route: [plc.eth0, plc.rs485_1]
    plc_mirror: "%MW120"
    target: { slave: 5, func: 0x03, addr: 0x0100, count: 1, codec: u16 }
    scale: 0.01
    unit: Hz
    access: read
  - name: pls.start
    describe: MCU 请求启动（MCU 经 RS485 写 PLC 位）
    via: direct                            # ★ 点对点 RTU，无中转
    route: [mcu.rs485, plc.rs485_2]
    target: { slave: 1, func: 0x06, addr: 0x0020, count: 1, codec: u16 }
    access: write
    safe_range: { min: 0, max: 1 }

safety:
  mode: guarded                            # open | guarded | readonly（§5.6.3）
  guarded_requires: [flash.erase_all, flash.option_bytes, data.write, build.clean]
  max_flash_per_run: 3
  # TODO(R-17): 需要 max_flash_per_hour + 冷却，否则 100 run × 3 次照样打硬件
  forbid_write_when: ["plc.fault"]        # PLC 故障时不接受写
```

注意 `links` 里 **`host ↔ vfd` 这条链路根本不存在**——这正是"现场图"的价值：它把你"不能直连变频器、只能经 PLC 转"这件事固化成了数据，agent 不可能误以为能直连。

### 5.2 契约二：Build —— 构建适配器与三级降级

构建必须纳入范围（你的 PlatformIO 场景完全可自动），但**不能强行统一所有工具链**。所以用能力分级，而不是"支持/不支持"二元判断。

```python
class Builder(Protocol):
    name: str
    def capability(self) -> BuildCapability:   # FULL | PARTIAL | UNSUPPORTED
    def build(self, node: Node, *, clean: bool) -> BuildResult: ...
    # BuildResult: artifacts[{path, sha256, kind}], log_path, duration_ms, verified: bool
```

| backend | 调用 | 产物 | 能力 | 备注 |
|---|---|---|---|---|
| `platformio` | `pio run -e <env>` | `.pio/build/<env>/firmware.elf` | FULL | 你的主力场景；`-t clean` 支持 clean |
| `cmake` | `cmake --build <dir> -j` | 由 `artifact:` 指定 | FULL | |
| `make` | `make -C <dir> <target>` | 由 `artifact:` 指定 | FULL | |
| `idf` | `idf.py build` | `build/<proj>.elf` | FULL | 需 `IDF_PATH` 已导出 |
| `keil` | `UV4.exe -b proj.uvprojx -j0 -o build.log` | 由 `artifact:` 指定 | **PARTIAL** | **退出码不可靠**，必须解析日志 `0 Error(s)` 判定 |
| `iar` | `iarbuild.exe proj.ewp -build <cfg>` | 由 `artifact:` 指定 | PARTIAL | 同上，解析输出 |
| `prebuilt` | 不构建 | 由 `artifact:` 指定 | UNSUPPORTED | 降级路径，必须过新鲜度校验 |

**降级策略（关键：绝不静默跳过）**

| 能力 | 行为 |
|---|---|
| FULL | 真实构建 → 事件 `build.end{artifact_sha256}` → 记录耗时/日志 artifact |
| PARTIAL（Keil/IAR） | 尝试构建 + **解析日志判定**；解析不出来 → `exit 33 BUILD_UNVERIFIED`，需人确认（不得默认视为成功） |
| UNSUPPORTED（工具缺失/无 CLI） | 输出 `build.skipped{reason}` 事件，**必须**显式传 `--allow-prebuilt`；同时做**新鲜度校验**：artifact mtime 必须晚于源码树最新 mtime，否则 `exit 32 ARTIFACT_STALE` |

**证据链闭环**（这条把 v0.1 的"不变量"从口头约定升级成机器强制）：

```
build.end.artifact_sha256  ==  image.resolve.sha256  ==  flash.begin.sha256
                              否则 exit 34 ARTIFACT_MISMATCH
```

也就是说：agent 再也不能"改了代码没重烧就宣称通过"——因为 `image.resolve` 的 sha256 会与 build 事件对不上，CLI 直接拒绝烧录。这比在 SKILL.md 里写十遍"记得重新构建"有效得多。

### 5.3 契约三：Flavor 与 Probe 分离

- **Flavor** = 烧录范式（怎么把镜像写进去）：`FlavorSwd`、`FlavorEsp`、`FlavorFake`。
- **Probe** = SWD 探针后端（哪种硬件在写）：`stlink`、`jlink`、`pyocd`、`openocd`。

ESP32 **不是 SWD 设备**（esptool + UART/USB-JTAG，无探针概念），所以它是独立 Flavor，不能做成 stlink 的兄弟。这个区分在 v0.1 里是隐含的，v0.2 明确成两个概念。

探针接口：

```python
class ProbeAdapter(Protocol):
    name: str
    def enumerate(self) -> list[ProbeInfo]: ...
    def attach(self, port: Port) -> None: ...
    def capabilities(self) -> set[str]: ...   # ★ 能力协商，替代 if backend=="jlink" 硬分支
    def flash(...); def reset(...); def read_mem(...); def rtt_attach(...)
```

上层只查 `capabilities()` 决定降级（比如纯 CMSIS-DAP 无 RTT → 提示改用 UART `console`）。

### 5.4 契约四：事件流 —— 唯一真相（以及"日志不要变成行"）

自动化跑批的日志量是指数级的：一次 run 的 RTT / 串口原始输出可能是几万行。**如果每行都变成一条事件，数据库两天就被日志撑爆，而"以后复盘要查"的场景反而更慢。** 所以先确立一条硬规则：

> **事件是骨骼，artifact 是血肉。原始日志字节永远不进 `events` 表。**

三层分离：

| 层 | 内容 | 规模 | 存放 |
|---|---|---|---|
| **流（stream）** | RTT / 串口 / PLC 轮询的**原始字节** | 大（万行/run） | 压缩后作为 artifact，内容寻址 |
| **事件（event）** | 结构化动作与判定 | 小（几十~几百/run） | `events` 表，可索引可查询 |
| **结论（assert / annotation）** | 判定与人的标注 | 极小 | `asserts` / `annotations` 表 |

一次 run 的典型事件（几十条，而非几万条）：

```
run.start / run.end
site.load{site,digest}            build.start / build.end / build.skipped
probe.attach / flavor.detect      image.resolve{sha256}
flash.begin / flash.end           reset{mode}
stream.open{id,ch,artifact}       ★ 一条，替代上万条 rtt.rx
stream.close{id,lines,bytes,sha256}
expect.hit{stream,offset,line}    ★ 只在"匹配命中"时记一条，带字节偏移
data.read / data.write / data.watch
assert{name,ok,evidence[]}        error{code,message}
```

**关键机制：断言与 expect 用"偏移引用"指向流。** 需要看上下文时，按 `(stream_id, offset)` 去 artifact 里取前后 N 行。效果：

- 事件表恒定很小 → 查询永远快；
- 原始日志完整保留、可回放、可全文检索（对 artifact 建索引）；
- 单次 run 的 DB 增量从 ~2MB 降到 ~20KB —— **量级问题被架构解决，而不是被数据库解决**。

规则：

1. **每个 `assert` 必须带 `evidence`**（事件 `seq` 或 `(stream, offset)`）。指不出来的断言不允许存在。
2. **`site.digest`** 在 run 开始时记录。硬件行为变了但配置没变 → 立刻能区分是环境问题还是代码问题。
3. 事件**纯追加**，不 update。修正通过新事件表达。
4. **`runs.ended_at IS NULL` 表示这次 run 被中断** —— 它本身就是有价值的信号，不是缺失数据。

### 5.5 契约五：退出码与 JSON 输出

```bash
embsite flash --site line3 --node mcu --image <elf> --verify --json
```

```json
{"ok": true, "command": "flash", "site": "line3", "run_id": "01J...",
 "result": {"node":"mcu","written_bytes":41234,"sha256":"9f3c...","verified":true,"ms":1245},
 "error": null}
```

失败：

```json
{"ok": false, "command": "flash", "run_id": "01J...",
 "error": {"code":"PROBE_NOT_FOUND","message":"no probe matching sn=0670FF...",
           "hint":"embsite probe list --json 查看可用探针"},
 "trace": {"run_id":"01J...","export":"embsite runs export 01J... --format jsonl"}}
```

**退出码表（公开 API）**

| code | 常量 | 含义 | agent 应做什么 |
|---|---|---|---|
| 0 | OK | 成功 | 继续 |
| 2 | USAGE | 参数错误 | 修命令，不重试 |
| 10 | PROBE_NOT_FOUND | 找不到探针 | 报告人插设备，**禁止循环重试** |
| 11 | TARGET_UNRESPONSIVE | 目标无响应 | 查供电/连线/SWD 速率 |
| 12 | FLASH_WRITE_FAILED | 写入失败 | 查擦除模式、读保护 |
| 13 | VERIFY_MISMATCH | 校验不一致 | **停止**，镜像/地址可疑 |
| 14 | TARGET_LOCKED | 读/写保护 | 需 option bytes 解锁（危险） |
| 20 | ASSERT_FAILED | 断言/超时失败 | 附 run_id 转 triage |
| 21 | CHANNEL_ABSENT | RTT/串口通道未就绪 | 固件可能没初始化 |
| 30 | TOOL_MISSING | 外部工具缺失 | 先 `doctor` |
| **31** | **BUILD_FAILED** | 构建失败 | 读 build log artifact |
| **32** | **ARTIFACT_STALE** | 产物比源码旧 | 重新构建，别烧旧镜像 |
| **33** | **BUILD_UNVERIFIED** | 构建结果无法判定（Keil 日志解析失败） | 附日志找人确认 |
| **34** | **ARTIFACT_MISMATCH** | 待烧镜像 ≠ 本次构建产物 | **停止**，说明代码改了没重烧 |
| 35 | TOPO_UNREACHABLE | 现场图中无此路径/服务 | 用 `topo path` 解释；不要硬试 |
| **36** | **OUT_OF_RANGE** | 超出手册/safe_range 边界（**防呆**） | 改参数。这不是权限问题，不要找人 |
| **37** | **ADDRESSING_UNVERIFIED** | 断言引用了 `confidence != verified` 的映射点 | 先 `addressing verify`，别拿猜的映射跑出假通过 |
| **38** | **ADDRESSING_CONFLICT** | 多来源合并时地址/量纲冲突且无法自动裁决 | 看 `addressing explain`，人工定位 |
| **39** | **STALE_MIRROR** | 镜像值超过 `mirror_max_age_ms`，不能代表目标当前状态 | 改用 `via: proxy`/`direct`，或先刷新镜像；**该值不得参与断言** |
| 40 | SAFETY_REFUSED | 被**部署策略**拒绝（`mode=readonly`，或 `guarded` 下缺 harness 令牌） | 不是"去找人审批"；是这台机器不允许写。如实上报，**不得绕过** |

---

### 5.6 安全模型：权限只有一个控制平面（v0.4 整节重写）

#### 5.6.0 先承认：v0.3 的设计是错的

v0.3 让人在终端敲 `embsite confirm <nonce>`。你的批评成立，三条理由：

1. **控制平面变成了两个**：harness 审批一次，embsite 再审批一次。两层未必同时在线、未必一致，出了问题不知道听谁的。
2. **违反了工具的存在前提**：embsite 是给 agent 用的，人通过 agent 访问它。要求人直接敲 embsite 命令，等于要求人绕过 agent —— 那 agent 就成了摆设。
3. **审批结果回不到 agent 的循环里**：人在终端点了确认，agent 只看到一条 `SAFETY_REFUSED`，既不知道是拒了还是通过了，也无法继续编排。**你问的"审批结果会告知给 agent 吗"——在 v0.3 里答案是"不会"，这就是它的致命缺陷。**

#### 5.6.1 正确模型：单向链条，人不碰 CLI

```
        ┌── 人 ──
        │  只跟 agent 对话
        │  "要不要写这个地址？"
        └───────────┬────────────
                    ▼
        ┌── agent ──
        │  读 SKILL.md、理解意图
        │  决定调用哪条命令
        └───────────┬────────────
                    ▼
        ┌── harness ──               ★ 唯一的审批点
        │  决定是否放行这次工具调用
        │  放行时注入能力令牌
        └───────────┬────────────
                    ▼
        ┌── embsite ──
        │  ① 硬边界校验（防呆）
        │  ② 校验部署策略
        │  ③ 写审计事件
        │  ✗ 不发起任何审批
```

**人永远不碰 embsite 的命令行。** 人只在 harness 的审批界面里说"可以"，harness 负责把它变成 embsite 能看到的东西（环境变量令牌）；审批结果自然作为工具调用的结果回到 agent 的循环里。

#### 5.6.2 embsite 只做三件事，且都不是"审批"

| 职责 | 具体 | 是权限吗 |
|---|---|---|
| ① **硬边界** | `safe_range`、`allow_write` 地址段、`max_flash_per_run`。越界 → `exit 36 OUT_OF_RANGE` | ❌ 不是。这是**参数合法性**（防呆），永不关闭 |
| ② **部署策略** | `readonly` 一律拒绝写 → `exit 40`；`guarded` 要求 harness 令牌 → 缺则 `exit 40` | ✅ 是，但是**静态策略**，不弹确认框、不做交互 |
| ③ **审计留痕** | 每次危险操作记：谁调的（`EMBSITE_CLIENT` / `EMBSITE_SESSION`）、什么参数、走哪条路径、`--reason` 原文 | ❌ 不是。这是**事后可查** |

**注意 ② 的性质：它回答"这台机器允许什么"，不是"这次调用要不要批"。** 静态策略不需要人实时在场，因此不会产生第二个控制平面。

#### 5.6.3 三档部署模式（全是静态的，不弹确认框）

```toml
[safety]
mode = "open"      # 默认：只做硬边界；审批完全交给 harness
mode = "guarded"   # 写操作需 harness 注入 EMBSITE_ALLOW_WRITE=1，否则 exit 40
mode = "readonly"  # 一切写操作拒绝；只允许读、烧录、抓日志
```

> **`safety.mode` 管的是什么？只有一件事：对目标板 / PLC / 设备的"写"类操作。**
>
> | 算（受 mode 管） | 不算（与 mode 无关） |
> |---|---|
> | flash 擦写、option bytes、目标内存写 | 读日志、查数据库、`runs list`、`stats` |
> | PLC / 设备寄存器写、`data write --execute` | 写本地文件、写 Obsidian 笔记 |
> | 解除读保护等危险固件操作 | embsite 自己往 SQLite 写事件 |
>
> **它跟文件系统权限、数据库权限完全无关。** 数据库永远由 embsite 自己读写，agent 想读日志就走 `embsite runs ...` 命令。若要让 agent 连日志都不能读，那是 OS 文件权限或 DB 权限的事，不归 `safety.mode` 管。

`guarded` 的令牌由 **harness 在审批通过后注入环境变量**，不是人敲命令行：

```bash
# 人在 harness 审批界面点了"同意"，harness 这样调：
EMBSITE_ALLOW_WRITE=1 EMBSITE_CLIENT=dsh EMBSITE_SESSION=abc123 \
  embsite data write --site line3 --point vfd.freq --value 25 \
         --execute --reason "用户确认调频至 25Hz"
```

- 人只操作 harness 的审批界面，**从不碰 embsite 命令**；
- 审批结果就是这次调用的结果，**天然回到 agent 的循环里**；
- embsite 只验证令牌存在 + 记审计，不判断"批准的是谁"。

若 harness 没有审批机制（裸脚本调用），就退化成 `open`：**物理安全完全依赖 site.yaml 的硬边界**。这是诚实的降级，不是漏洞——它把责任明确划给了部署者。

`readonly` 的价值单独说一句：你可以让 agent 天天读日志、抓 RTT、跑只读回归，而**一个环境变量就锁死所有写操作**，不依赖 harness 是否配置正确。这是"纵深防御"里最省事、最可靠的一层。

#### 5.6.4 dry-run 是给 agent 的 API 语义，不是给人确认

```bash
$ embsite data write --site line3 --point vfd.freq --value 25 --json
{"ok":true,"dry_run":true,
 "plan":"将通过 plc.eth0 → plc.rs485_1 写 vfd.freq = 25.0 Hz (raw 2500)",
 "needs":["--execute"]}
```

- 默认 dry-run，agent 拿到完整**执行计划**（走哪条链路、原始值、换算、目标寄存器）。
- agent 把计划**呈现给人**（在对话里），人同意后 agent 加 `--execute`。
- **"人同意"发生在对话里，不发生在 embsite 里。** 这才是"人通过 agent 使用工具"。

残余风险必须说清：**embsite 无法阻止 agent 不呈现计划就直接 `--execute`。** 这不是设计缺陷，而是权限边界的正确位置——那是 harness 与 SKILL.md 的职责。embsite 能做的是**让跳过呈现留下痕迹**：`--execute` 强制要求 `--reason`，审计事件存原文，事后可追查。

#### 5.6.5 一句话

> **embsite 不做第二层权限系统。** 它只保证三件事：
> ① 参数永远在物理安全范围内（防呆，永开）；
> ② 静态策略（`open` / `guarded` / `readonly`）可被部署者一键锁定；
> ③ 每一次物理操作都留下可追的审计记录。
> **"要不要做"始终由 harness 与人决定；"怎么做才不超出物理边界"由 embsite 保证。**

---

### 5.7 契约六：重工具链只声明，不集成

**原则**：embsite 永远不打包、不下载、不安装别人家的工具链。

| 类别 | 例子 | 归属 |
|---|---|---|
| **重工具链** | Zephyr SDK / west / ESP-IDF、Keil、IAR、STM32Cube、PlatformIO、各家的 arm-gcc | **只在 lock 里记路径与环境变量**；装不装、怎么装、什么版本，是使用者的事 |
| **协议实现** | Modbus PDU / CRC / 字节序、SWD 命令序列、RTU 帧 | **embsite 自己实现** —— 轻、且是核心价值 |
| **自身依赖** | pyserial / pymodbus / pyocd（仅在对应适配器里） | pip 可选 extra；缺失 → `exit 30` + 给命令 |

理由很直接：Zephyr SDK 解压后 1.5 GB、ESP-IDF 装一次要跑几十个包管理器动作。
把它们塞进本项目的安装流程，等于把"换机 5 分钟恢复"这条第一目标变成谎话。

**`embsite.lock.yaml` 就是"东西在哪"的唯一登记处**（R-08 里叫 `bench.lock`）：
只有 `executable` / `venv` / `activate` / `path_prepend` / `env`，**没有下载源、没有安装器**。

```yaml
toolchains:
  zephyr-4.4:
    platform: linux
    provides: [west]
    venv: ~/zephyrproject/.venv            # 自动拼出 <venv>/bin/west，并注入 PATH/VIRTUAL_ENV
    env:
      ZEPHYR_SDK_INSTALL_DIR: ~/zephyr-sdk-1.0.1
  zephyr-sdk:
    platform: linux
    provides: [arm-zephyr-eabi-gcc]
    path_prepend: [~/zephyr-sdk-1.0.1/gnu/arm-zephyr-eabi/bin]   # 35 条工具链里只声明要用的那条
  esp-idf:
    platform: linux
    provides: [idf.py]
    activate: ~/esp/esp-idf/export.sh      # 环境由它自己算出来，embsite 不复制这套逻辑
```

**解析结果分五种状态**（比 R-31 提的三态多两个，因为这两种情况给错建议最坑人）：

| 状态 | 含义 | 该怎么报告 |
|---|---|---|
| `declared` | lock 里有声明，路径真实存在 | 可用；**优先于 PATH** |
| `on-path` | 没声明，但 PATH（含 `path_prepend`）上找到了 | 可用 |
| `other-platform` | 声明的平台不是当前平台 | **不算缺失**，不提示安装 |
| `stale` | 声明了但路径/激活脚本没了 | **改 lock 里的路径，别重装** |
| `missing` | 既没声明也不在 PATH | 这才给安装命令（`doctor` 的 `plan`） |

前四种都算"没问题"。`doctor` 只在出现 `stale`/`missing` 时非零退出。

**为什么这条重要**：`west` 装在 venv 里、`ZEPHYR_SDK_INSTALL_DIR` 又挂在
`~/.bashrc` 的交互式守卫之后 —— agent 的非交互调用**根本看不到它们**（R-31）。
lock + `embsite tool env <tool>` 给出的是自包含的 `path` 与 `env`，
适配器直接 `subprocess(argv_prefix + [path] + args, env=env)`，
**既不 source 你的 shell 配置，也不需要你改 `.bashrc`**。

---

## 6. 存储架构：程序 / 配置 / 数据 三分离

### 6.1 原则

> **代码不进数据目录，数据不进 git 仓库，配置与数据不同源。**

| 类别 | 内容 | 位置 | 是否进 git | 形态 |
|---|---|---|---|---|
| 程序 | Python 包 | pip 环境 | 是（源仓库） | code |
| 声明式配置 | sites / suites / skills / playbooks | 项目内 `embsite/…` 或仓库根 | **是** | 文本（可 diff/review） |
| 运行时数据 | 事件流、断言、工件、构建日志 | 本地数据目录 | **否** | SQLite + 内容寻址文件 |
| 交换/固化 | 录制回放素材、对外归档 | `fixtures/`、Obsidian vault | 选择性 | jsonl / Markdown |

路径规范：

```
$EMBSITE_DATA        默认 %LOCALAPPDATA%\embsite     (Windows)
                    ~/.local/share/embsite           (Linux, XDG)
                    ~/Library/Application Support/embsite (macOS)
  ├── embsite.db                 SQLite（WAL）
  └── artifacts/ab/abcdef…     内容寻址，sha256 前两位分桶

$EMBSITE_CONFIG      默认 %APPDATA%\embsite\config.toml 或 ~/.config/embsite/config.toml
                    用户级：默认 vault 路径、默认 site、日志级别、颜色

<project>/embsite/   项目级：sites/ suites/ skills/（可入 git，也可仅本地）
```

优先级：**CLI 参数 > 环境变量 > 项目级 > 用户级**。

### 6.2 为什么是 SQLite，而不是纯文件、也不是数据库服务器

这是你提的问题，我给出明确权衡：

| 方案 | 优点 | 致命问题 |
|---|---|---|
| **纯文件（每 run 一目录 + jsonl）** | 简单、可 grep、天然进 git | ❌ 无法查询聚合（"过去 30 天 smoke.led 失败率"要把几千文件全读进内存）<br>❌ 无法跨 run diff<br>❌ 文件数爆炸（一年上万目录）<br>❌ **无事务**：进程被 Ctrl-C 或板子崩掉，留下半个 trace |
| **Postgres / MySQL 服务器** | 查询强、并发好 | ❌ 需要 daemon / docker，`pipx install` 后不能立刻用<br>❌ CI 要起服务<br>❌ 违反"换电脑 5 分钟恢复"的第一目标<br>❌ 个人工具用不上并发 |
| **SQLite（选定）** | 单文件零运维、SQL 查询、索引、**真事务**、CI 直接用、可备份可搬 | 二进制（不可 git diff）→ 用 **jsonl 导出** 解决 |

关键论点是**事务性**：嵌入式跑批随时可能因为板子挂死、探针掉线、你要 Ctrl-C 而中断。文件方案留下半个 trace，正是"证据不可信"的根源。SQLite 的 `BEGIN…COMMIT` 保证"要么这条事件在，要么不在"，而 `runs.ended_at IS NULL` 精确表示"这次 run 被中断了"——这本身就是一个有价值的信号。

> 结论：**DB 是本地真相，jsonl 是交换格式。**
> 需要进 git 的、需要给别人复现的、需要长期归档的，一律导出成 jsonl / Markdown；DB 本身永远不进仓库。

#### 6.2.1 为什么不是 PostgreSQL（以及什么时候应该换）

PostgreSQL 在 AI 时代确实在涨，但涨的是**服务器端共享数据 + 向量检索**（pgvector）。embsite 的约束集不一样，逐项对比：

| 维度 | PostgreSQL | SQLite | 对本项目的权重 |
|---|---|---|---|
| 安装前提 | 装服务/容器、建库建角色、管端口与开机自启 | 无（进程内嵌） | ★★★ 决定"clone 下来能不能立刻跑" |
| CI 成本 | service container + healthcheck + 迁移 | `pytest` 直接跑 | ★★★ |
| 故障模式 | 服务没起来 → 整条工具链不可用 | db 文件坏了 → 从 jsonl 重建 | ★★★ |
| 备份/搬移 | dump / restore | **就是一个文件**，可丢 U 盘 / OneDrive / 直接带走 | ★★★ 直接对应"离职带走" |
| 并发形态 | 多客户端、行锁、MVCC | 单写者（一次 run 只有一个 embsite 进程） | ★ 用不上 |
| 数据量级 | TB 级 | 单人 1~2 万 run、百万事件、几百 MB | ★ 杀鸡用牛刀 |
| AI 相关性 | pgvector 承载 embedding 检索 | 不涉及向量检索 | ★ 理由不成立 |

**但这不是"永远不用 PG"。** 明确什么条件下该切：

- **多人共享**同一套跑批结果、要看全局失败趋势 → 上 PG（或任何中心库）
- 作为**公司级 HIL 数据湖**长期沉淀 → PG + 对象存储
- 需要**跨机器并发写**同一个库 → PG

设计上做两件事，让将来切换是"加一个适配器"而不是"重写"：

**① `Store` 接口隔离**——业务层只调 Repository 方法，**SQL 字符串不出现在业务代码里**：

```python
class Store(Protocol):
    def begin_run(self, site, command, args) -> RunHandle: ...
    def append_event(self, run_id, seq, kind, payload) -> None: ...
    def finish_run(self, run_id, ok, exit_code) -> None: ...
    def list_runs(self, *, site=None, failed=None, since=None) -> list[Run]: ...
    def export_jsonl(self, run_id) -> Iterator[str]: ...
```

`store/sqlite.py` 是默认实现；将来 `store/postgres.py` 实现同一接口即可，CLI 与 skills 零改动。

**② 主键与对外标识分离**：主键用 **`INTEGER PRIMARY KEY`（rowid）**，`id` 只在本库内做外键与索引；对外引用另用 **`uuid TEXT NOT NULL UNIQUE`**（jsonl 交换、Obsidian 链接、跨库引用）。
> **明确放弃「DDL 层面可直接迁 PG」的承诺。** 理由：单人本地工具，rowid 在索引与 join 上的收益是实打实的；而 §6.2.1 已写明「多人才切 PG」，届时迁移路径是 **`Store` 接口 + jsonl 重建**，不是把 DDL 平移过去。
> 时间存 **ISO-8601 带时区文本**；JSON 字段结构固定；除 FTS5 与 `PRAGMA` 外不使用 SQLite 私有语法。

> 结论：**默认 SQLite 保证"5 分钟跑起来"，Store 接口保证"将来能上 PG"。** 这两件事不冲突——真正会毁掉可迁移性的不是选了 SQLite，而是让 SQL 方言散落在业务代码里。

### 6.3 Schema（要点，完整 DDL 见附录 D）

```sql
meta(key, value)                                          -- schema_version, embsite_version
sites(id, name, digest, snapshot, created_at)             -- snapshot = yaml 原文（时点证据）
runs(id, uuid, site_id, command, args_json, started_at, ended_at, ok, exit_code,
     embsite_version, host_fingerprint, git_commit,
     client, session, safety_mode)                        -- ★ 审计：谁调的
streams(id, run_id, channel, artifact_sha256, lines, bytes, opened_at)  -- ★ 原始日志 → artifact
events(run_id, seq, ts, kind, payload)                    -- ★ 只存结构化事件（小）
asserts(run_id, name, ok, detail, evidence)               -- evidence: seq 数组 或 [stream,offset]
artifacts(sha256 PK, size, kind, relpath, created_at)     -- 内容寻址
run_artifacts(run_id, sha256, role)                       -- flashed_image|build_log|report|stream
annotations(id, run_id, kind, namespace, value, author, created_at)  -- ★ 人的标注
relations(a_run, b_run, kind, author, created_at)         -- ★ run 之间的关联
archives(run_id PK, path, sha256, events_count, created_at) -- ★ 冷层指针
events_fts                                                -- FTS5 全文索引（见 §6.5）
```

五个设计要点：

1. **`sites.snapshot` 存 yaml 原文**。半年后你改了 site，仍能用当时的现场图解释当时的行为——这是"证据"的必要条件。
   **一旦支持 `include`（R-05），这条必须升级**：`snapshot` 要存**所有被 include 的文件原文**（一个 `{路径: 原文}` 的 map），`digest` 按**解析后的配置图**计算，而不是按主文件字节算。
   否则 snapshot 只存主文件就丢了 addressing，证据链比改之前更弱。
2. **`artifacts` 内容寻址**。同一个 ELF 烧 50 次只存一份；trace / 日志导出也去重。
3. **`runs.client` / `session` / `safety_mode`**。事后可查"这条记录是谁、在什么策略下调的"。
4. **`streams` 把原始日志挡在 `events` 之外**（§5.4）。事件表恒定小，是"查询永远快"的前提。
5. **`annotations` / `relations` 与推导性关联分开**（§6.5）。人给的结论必须落库，机器能算的不落库。

### 6.4 交换格式：jsonl

- **首行 header**：`{"format":"embsite-trace","v":1,"site":"line3","site_digest":"…","run_uuid":"…"}`
- 之后每行一个事件，`seq` 严格递增，时间戳带时区。
- 用途：① `fixtures/` 进 git；② `--replay` 输入；③ 跨机器搬运；④ 长期归档。

即：**DB 坏了不重要，只要导出过 jsonl 就能重建**；反过来，jsonl 是唯一需要长期保真的资产。

### 6.5 关联与查询：复盘的真正入口

**先直接回答"日志与日志之间需要关联吗"——关联不是"需要"，而是复盘的全部价值所在。** 单条日志只是事实；"这次和上次是同一个原因"才是结论。结论只能长在关联上。

#### 6.5.1 两类关联必须分开建模

| 类型 | 例子 | 谁产生 | 怎么存 |
|---|---|---|---|
| **机器可推导** | 同 commit / 同 artifact / 同 site 时序相邻 / 同断言失败 / 同一错误码 | SQL 现算 | **不落库**，查询时算 |
| **只有人能给的** | "这次和 #1234 是同一个根因" / "这个 flaky 是探针接触不良" | 人 / agent 判断 | `relations` + `annotations` |

**机器能算的不要冗余存储**（会不一致）；**人给的必须显式存储**（推导不出来）。这条划清了 schema 的边界。

#### 6.5.2 五种真实复盘问法，对应五条命令

| 你想问 | 命令 | 背后 |
|---|---|---|
| 这现场最近为什么老失败？ | `embsite runs list --site line3 --failed --since 7d` | runs 索引 |
| 某断言什么时候开始坏的？ | `embsite stats failure-rate --assert smoke.led --since 90d --by day` | asserts 聚合 |
| 上次那个报错在哪次 run？ | `embsite search "0xDEADBEEF" --kind stream` | **FTS5 全文检索** |
| 是不是从某个改动开始的？ | `embsite blame --assert smoke.led` | 按 commit 时序二分 |
| 同一个产物是不是时好时坏？ | `embsite stats flaky --artifact sha256:9f3c` | 同 artifact 多次 run 比对 |

**`embsite blame` 不是猜，是用历史回答**：在过去 N 次 run 里找出"最后一次全绿 → 第一次持续失败"的分界，列出这期间变动的 commit / site 变更 / 探针。**用你自己的历史做 bisect**，比人肉回忆准得多。

**`embsite stats flaky` 是回答"数据库不只是存储"最直接的例证**：同一个 ELF 烧 50 次，成功 47 次、失败 3 次 → 是硬件或环境不稳定，不是代码问题。**这个判断用文件树根本做不出来**——它需要按 artifact 分组、按时间排序、比较结果分布。

#### 6.5.3 关联的显式入口

```bash
embsite runs related <run_id>          # 自动列：同 commit / 同 artifact / 同 site / 同断言失败
embsite annotate <run_id> --tag root-cause:rs485-noise --note "PLC 侧未加终端电阻"
embsite link <run_a> <run_b> --kind same_root_cause
embsite search "rs485" --scope annotations   # 检索历史结论，而不是检索日志行
```

**`annotate` / `link` 是知识生长的入口。** 每次人工复盘的结论写回去，下次 `runs related` 就能把它带出来。一年后这个库的价值不来自日志，**来自这些标注**。

#### 6.5.4 数据温度：指数增长下如何保持查询快

| 温度 | 内容 | 保留 | 存放 |
|---|---|---|---|
| **热** | `events` / `asserts` / `streams` 元数据 | 默认 90 天 | SQLite |
| **温** | 原始流 artifact（压缩） | 1 年 | `artifacts/`，内容寻址 |
| **冷** | run 摘要 + 人的标注 + Obsidian 报告 | **永久** | DB 结论层 + vault |

`embsite db prune` **只清热层 events，结论层（runs / asserts / annotations / relations）永不删除**。于是：

- 查历史 → 永远快（结论层小）；
- 要看细节 → 按 `run_id` 从温层取；
- 已归档的 → `embsite db rehydrate <run_id>` 拉回热层。

这样"每天记、量级指数增长"与"随时能查"就不冲突了。**哪天真的到了 TB 级，那时才轮到 §6.2.1 的 PostgreSQL。**

### 6.5.5 FTS5 实测结论（本机验证，2026-11-27）

用脚本模拟 **300 次跑批 × 500 行 RTT 日志（15 万行 / 5.9 MB）** 实测：

| 项目 | 实测结果 |
|---|---|
| 窄索引（`events`）体积 | 224 KB = **3.7%** of raw |
| 宽索引 contentful（默认，索引里又存一份原文） | 14.5 MB = **244%** of raw（浪费） |
| 宽索引 **contentless** | 6.6 MB = **111%** of raw |
| 宽索引 contentless + `only_failed` | 0.47 MB = **7.9%** of raw（覆盖 24/300 run） |
| 全库搜 `0xDEADBEEF`：暴力扫文件 | 47.2 ms |
| 全库搜 `0xDEADBEEF`：FTS5 | **0.13 ms（快 373×）** |
| 限定单 run 内搜索 | 0.085 ms |

**关键发现：窄索引与宽索引不是替代关系，是互补关系。**

| 查询 | 窄索引命中 | 宽索引命中 |
|---|---|---|
| `"smoke.led"`（断言名） | 324 | **0** |
| `"timeout"`（事件文本） | 24 | **0** |
| `"0xdeadbeef"`（原始日志字节） | **0** | 96 |

窄索引搜"我标记过的语义"，宽索引搜"原始日志里的任意字节"，**两个都要**。

**诚实的补充**：15 万行时暴力扫描只要 47 ms，你肉眼看不出差别。FTS5 真正兑现价值要到百万行以上（≈3 s 起步）并且频繁查询时。它另一个不易察觉的好处是**直接返回结构化位置**（run_id + 行号）——暴力扫还得自己拼回来源。

**由此确定的默认配置**

```yaml
fts:
  scope: events                 # 窄：永远建，成本 3.7%
  streams:
    enabled: true
    contentless: true           # ★ 不重复存原文：244% → 111%
    only_failed: true           # ★ 只索引失败 run：→ 7.9%
```

> **同时修正本版的错误估计**：本文前一版曾写"宽索引体积约为原始日志的 1/3~1/2"，实测是 **111%**（contentless）。估算错了，按实测改。

---

## 7. 方法层：skills 与 playbooks

### 7.1 写不变量，不写步骤

反例（脆弱）：`1. 运行 st-flash write …`

正例（稳定）：

```markdown
## 不变量
- 镜像 sha256 必须等于本次 build 事件的 artifact_sha256（CLI 会拦，被拦就重新构建）。
- 一次 run 只改一个变量。
- PASS 只认 events 表中 assert.ok == true；自然语言日志不作证据。
- 命中 13/14/32/34/40 → 立即停止上报，禁止重试。
```

### 7.2 skill 清单

| skill | 解决什么 | 里程碑 |
|---|---|---|
| `embed-bringup` | 新现场上电：拓扑校验→探针→下载→最小可跑 | M0 |
| `rtt-test-loop` | 改-建-烧-测-断言闭环 | M1 |
| `site-modeling` | ★ 把口述的现场画成 site.yaml 并 `topo validate` | M0 |
| `hardfault-triage` | CFSR/HFSR/MMFAR/BFAR + 栈回溯决策树 | M2 |
| `serial-interactive` | shell/AT 的 expect 式交互与超时策略 | M2 |
| `probe-switching` | 换探针/换机器的最小变更集 | M2 |
| `plc-mcu-joint-debug` | ★ MCU↔PLC↔设备 双机联调，基于 addressing | M3 |
| `regression-hIL` | 硬件在环回归套件与跑批 | M4 |

`site-modeling` 值得单独说：它让 agent 帮你**把口头描述的现场转成 yaml 并自检**。这是"把知识固化成数据"的入口——比手工写 yaml 重要得多。

### 7.3 playbook 清单

- `bring-up-checklist.md` —— 上电九步，每步的确认方式
- `hardfault-decision-tree.md`
- `evidence-chain.md` —— ★ "有证据的结论"的定义：结论必须挂在事件序号上
- `unsafe-operation-policy.md` —— 危险操作清单：擦全片、option bytes、PLC 写、`build clean`。默认 dry-run，需人给 token
- `topology-modeling-guide.md` —— ★ 怎么把现场画成图（含常见建模错误）

### 7.4 多 harness 加载（薄清单）

| harness | 清单 | 指向 |
|---|---|---|
| DeepSeek Harness | `dsh-plugin.json` | `skills/` + PATH 上的 `embsite` |
| Claude Code | `.claude-plugin/marketplace.json` | 同上 |
| Codex / 通用 | `AGENTS.md` | "先读 skills/，只用 `embsite --json`" |
| Cursor | `.cursor/rules/embsite.mdc` | 同上 |

清单里除了路径不许有逻辑。清单一旦长出分支，就是重新被绑定的开始。

---

## 8. Obsidian 归档（脱离 agent、脱离 host）

Obsidian vault 就是一堆 Markdown 文件，所以"打通"= **往目录里写结构化文件**。这让归档结果不依赖任何 agent、任何 harness、任何服务：

```toml
# config.toml（用户级，因为 vault 路径是"这台机器"的属性）
[obsidian]
vault   = "D:/Obsidian/MyVault"
folder  = "嵌入式/调试记录"
canvas  = true            # 额外生成 .canvas 拓扑画布
templ   = "嵌入式/_模板/调试记录.md"
```

```bash
embsite report <run_id> --obsidian --json
embsite topo show --site line3 --canvas --out "<vault>/嵌入式/现场/line3.canvas"
```

生成的笔记结构：

````markdown
---
date: 2026-11-27
site: line3
run_id: 01JABCD…
ok: false
exit_code: 20
tags: [embsite, 嵌入式/联调, 台达, modbus]
---

# line3 联调失败 — vfd.freq 超范围

## 结论
断言 `joint.freq_tracking` 失败（event #37）。变频器实际 12.34 Hz，PLC 镜像 %MW120 = 1234，
MCU 侧预期 25.00 Hz → 起始频率未下发。证据：events #12 #30 #37。

## 现场图
```mermaid
graph LR
  host --> stl -->|swd| mcu
  host -->|usb-vcp| mcu
  host -->|modbus-tcp| plc -->|modbus-rtu| vfd
```

## 断言结果
| 断言 | 结果 | 证据 |
|---|---|---|
| flash.ok | ✅ | #5 |
| boot.marker | ✅ | #9 |
| joint.freq_tracking | ❌ | #37 |

## 复盘
<!-- 留给 archive-debug-session skill 或人补充叙事 -->
````

两个设计取舍：

1. **embsite 只产出"结构化事实"**（结论、断言表、事件证据、拓扑图），**叙事留给 `archive-debug-session`**。分工清晰：机器保证事实准确，人/技能负责故事。报告里预留 `## 复盘` 空段。
2. **`.canvas` 用 Obsidian Canvas 的 JSON 格式**生成，一条链路一条连线，把现场直接画成可视化画布——比文字描述直观得多，也天然成为交接材料。

---

## 9. 无硬件可测性（生死线）

> 不能在没有板子的机器上验证的东西，不算固定资产。

1. **`FlavorFake`**：`backend: fake` 时从 fixtures 按时序重放设备响应，可在笔记本上完整跑 `build → flash → rtt → assert → report` 全链路。
2. **`record`**：真机上 `--record` 产出 fixture，之后所有改动先跑 fixture 回归，再上板。
3. **CI**：GitHub Actions `ubuntu-latest`，无硬件，跑 `pytest` + `embsite selftest` + `ruff`。**PR 必须无硬件全绿**。
4. **`docs/hardware-acceptance.md`**：每周 30 分钟照单上真机，结果 `embsite report --obsidian` 存档。

---

## 10. 里程碑与验收

### M0 —— 纯骨架（无硬件，全程 CI 可验证）

范围：repo、contract、site 图模型 + validate、DB + 迁移、事件写入、`FlavorFake`、replay、`selftest`、report(md/obsidian)、CI、2 个 skill、3 个 playbook。

- [ ] `pipx install -e .` 后 `embsite doctor --json` 全绿，缺工具时给安装命令
- [ ] `embsite site validate` 能对 10 类拓扑错误逐一报出对应错误码（用 fixtures 里 10 份坏 yaml 做表驱动测试）
- [ ] `embsite topo show --mermaid` / `--canvas` 输出合法
- [ ] `embsite topo path --from host --to vfd --service read` 正确算出中转路径与逐跳换算（`topo explain`）
- [ ] `embsite db migrate` 幂等；`PRAGMA user_version` 正确
- [ ] 事件写入中断（`kill -9` 模拟）后 `runs.ended_at IS NULL`，DB 不损坏
- [ ] `embsite runs export/import` 往返一致（round-trip 测试）
- [ ] `embsite selftest` 在无板无机器的 CI 上全绿
- [ ] `embsite report --obsidian` 写入临时 vault，frontmatter / mermaid / 断言表齐全
- [ ] skills 能被 DSH 与 Claude Code 分别加载

### M1 —— 真实垂直切片（首块真板子）

- [ ] `platformio` 构建 → `build.end.artifact_sha256` 入库
- [ ] 拔掉 ST-Link → `flash` 退出码 **10**；插上 → `flash --verify --reset` 成功，四类事件齐
- [ ] 改代码不重烧直接 `flash` 旧镜像 → 退出码 **34 ARTIFACT_MISMATCH**（证据链生效）
- [ ] `rtt expect "TEST PASS"`：成功一次；超时一次（退出码 **20**，`evidence` 指向 rx 事件）
- [ ] 串口靠 `vid/pid` 匹配自动找到 VCP（换成 `COMx` 也必须靠匹配器）
- [ ] 全程 `--record` 产出 fixture，在**无工具无板**机器上 `--replay` 复现同结论
- [ ] `report --obsidian` 落一篇可读笔记

### M2 / M3 / M4

| 里程碑 | 内容 |
|---|---|
| M2 | pyOCD / J-Link / OpenOCD / esptool + hardfault-triage + serial-interactive + probe-switching |
| M3 | PLC：台达 Modbus RTU/TCP + 倍福 TwinCAT ADS + addressing 双向 + `plc-mcu-joint-debug` |
| M4 | 适配器 SDK、`tap` 被动监听、i18n、PyPI 发布、示例工程、regression-hIL |

---

## 11. ADR（关键决策）

- **ADR-1 主语言 Python**：pyocd / pylink / pyserial / pymodbus / pyads / esptool 全在 Python 生态；Node/Rust 要为每个设备自写协议。代价用 `pipx`/`uv` 隔离解决。
- **ADR-2 核心抽象是 Site 图（Node/Port/Link），不是设备清单也不是命令**：能力的真实约束在链路上；联调的本质是拓扑关系与跨跳寻址。
- **ADR-3 MCP 不是主形态，仅可选 shim**：MCP 绑死"MCP 客户端"宿主，且工具调用不可 shell 组合、不可 CI 回放、不可 grep。核心永远是可执行文件，`embsite mcp serve` 放到 M4 之后。
- **ADR-4 构建纳入范围，但只做适配器 + 能力分级**：不做编译系统封装；FULL/PARTIAL/UNSUPPORTED 三级，禁止静默跳过（§5.2）。
- ~~**ADR-5 危险操作双层拒绝**~~ → **Superseded by §5.6（v0.6）**。
  原方案要求人敲 `embsite confirm <nonce>`，已撤销，理由见 §5.6.0（会造成两个控制平面、且审批结果回不到 agent 循环）。
  现行模型：**审批只在 harness**，embsite 只做 ①硬边界校验（`safe_range`/`max_flash_per_run`，永开）②静态部署策略（`open`/`guarded`/`readonly`）③审计留痕；写操作默认 dry-run，需 `--execute` + `--reason`。
- **ADR-6 运行时数据用 SQLite，不用文件树也不用数据库服务器**（§6.2）；jsonl 为交换格式。
- **ADR-7 拓扑校验前置**：所有命令先 `site.load` + 快速一致性检查，拓扑不合法直接 `exit 35`，不进入硬件阶段——避免"参数错了但硬件在乱动"。
- **ADR-8 归档写 Obsidian 纯文件**：不引入插件依赖、不依赖 API，任何能写文件的进程都能归档。

**反面选项（不采纳）**：每工具一个脚本（N×M 爆炸）｜prompt 写进代码（方法/实现耦合）｜硬编码 `COM3`（换机即废）｜只存 stdout 文本（不可结构化回放）｜自动化 IDE GUI（不可 CI）｜把能力做成一大坨助手函数（不跨 harness）。

---

## 12. 已决策 & 遗留问题

### 已决策（来自你的反馈）

| 项 | 结论 |
|---|---|
| 命名 | `embsite`（PyPI 占用待查，冲突再说） |
| License | Apache-2.0 |
| 文档语言 | 中文为主 + 关键文档英文摘要；`skills` 的 `description` 中英双语 |
| 构建 | 纳入范围；PlatformIO 等 FULL 自动构建，Keil 类 PARTIAL 降级但不放弃 |
| 电源/继电器 | 本期不做，schema 预留 `power` service 但不实现 |
| 归档 | 打通 Obsidian（报告 + `.canvas`） |
| 存储 | **SQLite 确认**（选它的核心理由就是 SQL 查询能力）+ Store 接口隔离（将来可换 PG）+ jsonl 交换格式 |
| 关联 | 采用：机器可推导关联不落库、人工标注 `annotate`/`link` 落库（§6.5） |
| 日志分层 | 采用：**原始日志永不进 `events` 表**，走 `streams` + artifact + 偏移引用（§5.4） |
| addressing | **确认加入**（就是一张数据映射表），进 M0 |
| 安全 | **单一控制平面**：审批只在 harness；embsite 只做硬边界（防呆，永开）+ 静态策略（`open`/`guarded`/`readonly`）+ 审计留痕，**不发起审批**（§5.6 已整节重写） |

### 遗留问题（建议实施前确认）

1. **PostgreSQL 何时引入**：当前结论是"默认 SQLite + Store 接口隔离，多人才切 PG"（§6.2.1）。若你希望**从第一天就直连 PG**（比如你已有一台常开的 PG，或计划将来做团队共享 HIL 数据湖），请明确——那 M0 就多一个 `store/postgres.py`，代价是每个使用者多一步建库准备。
2. **项目级配置目录名**：`embsite/`（显眼）vs `.embsite/`（隐藏）vs `embed/`。倾向 `embsite/`，因为它要进 git、要被人看到。
3. **Keil 降级边界**：允许"解析日志判定成功"，还是**一律要求人确认**（更保守，但自动化程度低）？我倾向：日志能解析出 `0 Error(s)` 才判定成功，否则 `exit 33`。
4. ~~**FTS5 全文索引的范围**~~ → **已实测并确定**：窄索引永远建；宽索引用 `contentless + only_failed`，体积 7.9%（见 §6.5.5）。
5. **`safety.mode` 默认值**：我建议默认 `open`（你的机器只有你），但**把 `readonly` 做成一行就能开的开关**，供"只让 agent 看日志"的场景使用。请确认。
6. **`.canvas` 是否 M0 就做**：工作量不大（JSON 生成），但价值在 M3 联调时才明显。

---

## 13. 发布

- `pipx install embsite`；`uv tool install embsite`；仓库克隆后 `python -m embsite` 免安装可用。
- 版本：`0.x` 期间 CLI 可动；`1.0` 后 `docs/CONTRACT.md` 遵循语义化版本。

---

## 附录 A：命令面

```bash
# 环境
embsite doctor [--json]
embsite selftest [--replay fixtures/]

# 现场（图）
embsite site list|show <name>|validate <name> [--json]
embsite site init <name>                         # 交互式生成模板
embsite topo show    --site S [--mermaid|--canvas|--dot] [--out F]
embsite topo path    --site S --from host --to T --service read
embsite topo explain --site S --point vfd.freq   # 逐跳地址换算
embsite probe list [--json]

# 构建
embsite build --site S --node mcu [--clean] [--json]
embsite image resolve --site S --node mcu        # 打印 sha256 / 新鲜度
embsite image inspect <elf>                      # 大小/入口/段信息

# 固件
embsite flash --site S --node mcu --image X [--verify] [--reset]
embsite reset --site S --node mcu [--halt]

# 通道
embsite rtt attach --site S --ch 0 [--out F]
embsite rtt expect --site S --ch 0 --pattern "TEST PASS" --timeout 3000
embsite serial expect --site S --pattern "login:" --timeout 5000

# 数据（PLC / 设备）
embsite data read  --site S --point vfd.freq [--json]
embsite data write --site S --point vfd.freq --value 25.0 [--dry-run 默认]
embsite data watch --site S --point vfd.freq --interval 200ms

# 测试与回放
embsite test run --site S --suite suites/joint.yaml [--record]
embsite test run --replay fixtures/x.jsonl

# ★ 查询与复盘（数据库的全部意义在这里）
embsite runs list --site S [--failed] [--since 7d] [--commit C] [--artifact sha256:X] [--json]
embsite runs show|diff|export|import <run_id>
embsite runs related <run_id>                    # 同 commit / 同 artifact / 同 site / 同断言失败
embsite search "0xDEADBEEF" [--kind stream|event] [--scope annotations]   # FTS5 全文
embsite stats failure-rate --assert smoke.led --since 90d --by day
embsite stats flaky --artifact sha256:X          # 同产物多次 run 结果是否一致
embsite blame --assert smoke.led                 # 用历史做 bisect，不猜
embsite annotate <run_id> --tag root-cause:X --note "..."
embsite link <run_a> <run_b> --kind same_root_cause
embsite db migrate|prune|vacuum|rehydrate <run_id>

# 解读与归档
embsite trace show|diff|stat <run_id> [--json]
embsite report <run_id> [--md] [--obsidian] [--out F]
```

## 附录 B：测试套件（`suites/joint.yaml`）

```yaml
name: joint-freq-tracking
site: line3
timeout_s: 60
steps:
  - build:   { node: mcu }
  - flash:   { node: mcu, verify: true }
  - reset:   { node: mcu, mode: hw }
  - rtt_expect: { ch: 0, pattern: "BOOT v", timeout_ms: 3000 }
  - data_write: { point: vfd.freq, value: 25.0, confirm: true }
  - wait:    { ms: 500 }
  - data_expect: { point: vfd.freq, in: [24.5, 25.5], timeout_ms: 2000 }
  - rtt_expect: { ch: 0, pattern: "TEST PASS", timeout_ms: 5000 }
record: true
```

## 附录 C：SKILL.md 范例（`skills/rtt-test-loop/SKILL.md`）

```markdown
---
name: rtt-test-loop
description: 用 RTT 驱动"改代码→构建→烧录→断言"闭环。当用户要求跑嵌入式测试、看板子输出、
             验证固件行为时使用。Enforces build→flash hash chain.
---

# RTT 测试闭环

## 何时用 / 何时不用
- 用：改动已能编译，需在真板验证。
- 不用：板子不在（改 `embsite test run --replay`）。

## 前置自检（任一失败即停）
1. `embsite doctor --json` → `ok=false`：报缺失项，**停止**。
2. `embsite site validate <site>` → 失败则先修拓扑（用 `site-modeling`）。
3. `embsite topo path --from host --to mcu --service flash` → 无路径则停止。

## 不变量
- 镜像 sha256 必须等于本 run build 事件的 artifact_sha256（CLI 会拦；被拦就重新构建）。
- 一次 run 只改一个变量。
- PASS 只认事件流里 `assert.ok == true`。
- 命中 13/14/32/34/40 → 立即停止并上报，禁止重试。
- 连续 2 次超时 → 转 `hardfault-triage`，不要继续试。

## 流程（含失败分支）
| 步骤 | 失败码 | 动作 |
|---|---|---|
| `embsite build` | 31/33 | 读 build_log artifact；33 找人确认 |
| `embsite flash --verify --reset` | 10/11/12/13/14/34 | 按 §5.5 表分流；13/14/34 停机 |
| `embsite rtt expect` | 20/21 | 20 转 triage；21 检查 RTT 是否初始化 |
| `embsite report --obsidian` | — | 产出笔记并回传路径 |

## 判据与产物
- 成功：`run.end.ok == true` 且 `asserts_fail == 0`。
- 必须交付：`run_id` + 结论一句话（引用事件序号）+ Obsidian 笔记路径。
```

## 附录 D：DB DDL 要点

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA user_version  = 1;

CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sites(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, digest TEXT NOT NULL,
  snapshot TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(name, digest));
CREATE TABLE runs(
  id INTEGER PRIMARY KEY, uuid TEXT NOT NULL UNIQUE,
  site_id INTEGER NOT NULL REFERENCES sites(id),
  command TEXT NOT NULL, args_json TEXT NOT NULL,
  started_at TEXT NOT NULL, ended_at TEXT, ok INTEGER, exit_code INTEGER,
  embsite_version TEXT NOT NULL, host_fingerprint TEXT, git_commit TEXT,
  client TEXT, session TEXT, safety_mode TEXT);          -- ★ 审计
CREATE TABLE streams(                                     -- ★ 原始日志 → artifact
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  channel TEXT NOT NULL, artifact_sha256 TEXT NOT NULL REFERENCES artifacts(sha256),
  lines INTEGER, bytes INTEGER, opened_at TEXT NOT NULL);
CREATE TABLE events(
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL, ts TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
  PRIMARY KEY(run_id, seq));
CREATE INDEX ix_events_kind ON events(kind);
CREATE TABLE asserts(
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  name TEXT NOT NULL, ok INTEGER NOT NULL, detail TEXT, evidence TEXT NOT NULL,
  PRIMARY KEY(run_id, name));
CREATE TABLE artifacts(
  sha256 TEXT PRIMARY KEY, size INTEGER NOT NULL, kind TEXT NOT NULL,
  relpath TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE run_artifacts(
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  sha256 TEXT NOT NULL REFERENCES artifacts(sha256), role TEXT NOT NULL,
  PRIMARY KEY(run_id, sha256, role));
CREATE TABLE annotations(                                 -- ★ 人的标注（永久保留）
  id INTEGER PRIMARY KEY,
  run_id INTEGER REFERENCES runs(id) ON DELETE SET NULL,
  kind TEXT NOT NULL, namespace TEXT, value TEXT NOT NULL,
  author TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE relations(                                   -- ★ run 之间的关联（永久保留）
  a_run INTEGER NOT NULL, b_run INTEGER NOT NULL,
  kind TEXT NOT NULL, author TEXT, created_at TEXT NOT NULL,
  PRIMARY KEY(a_run, b_run, kind));
CREATE TABLE archives(                                    -- ★ 冷层指针
  run_id INTEGER PRIMARY KEY, path TEXT NOT NULL,
  sha256 TEXT NOT NULL, events_count INTEGER, created_at TEXT NOT NULL);
-- 可选全文索引（§6.5.4 遗留问题 4 决定粒度）
-- CREATE VIRTUAL TABLE events_fts USING fts5(text, content='', tokenize='unicode61');
```

> **主键约定（R-04）**：`id INTEGER PRIMARY KEY` 是 rowid，仅库内使用；`uuid` 是唯一对外标识。
> 二者职责不重叠——`id` 可以随 vacuum/重建变化，`uuid` 永不变。

> 注意 `db prune` **不删** `runs` / `asserts` / `annotations` / `relations`；只删热层 `events` 并把 `archives` 指针写好。这是"指数增长仍可查"的实现基础。
> ⚠️ 已知问题：`prune` 删 `events` 后，`asserts.evidence` 里指向 `events.seq` 的引用会悬空。
> 修法是在 `prune` 时把 evidence **冻结**成内联快照（保留 `seq` + payload 摘要 + stream 偏移），待 R-33 处理。

---

**下一步**：定名 `embsite` 已完成，进入 M0。第一刀切 `site` 图模型 + `Store`(SQLite) + `FlavorFake` + `topo validate` + `selftest`，保证在没有板子、没装烧录工具的机器上 CI 全绿。

**v0.5 相对 v0.3 的三处实质性修正**：① 原始日志不再逐行进 `events`（§5.4）；② §5.6 权限模型整节重写，撤销"人敲 CLI 确认"的方案；③ 新增 §6.5 关联与查询，回答"复盘怎么查、日志怎么关联"。
**v0.6 相对 v0.5**：④ 定名 `embsite`；⑤ 新增 §5.1.4.2 从代码生成 addressing；⑥ 新增 §6.5.5 FTS5 实测结论。
**v0.6.1（实现期修订，2026-12-02）**：⑦ §5.1.2 补 `host ↔ probe` 的 service 豁免（否则示例自身烧不了 mcu）；
⑧ R-01~R-06 定稿：`physical.segment`、补 `mcu.rs485` 链路、`addressing.via` 必填 + `mirror_max_age_ms`、
主键定为 rowid + `uuid` 对外标识、addressing 走独立文件 + include、ADR-5 标 Superseded、新增退出码 39 `STALE_MIRROR`。
