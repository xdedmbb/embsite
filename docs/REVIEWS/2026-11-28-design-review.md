# embsite 设计评审 · 2026-11-28

| 项 | 内容 |
|---|---|
| 评审对象 | commit `cca78f9`（2026-11-27 23:40）｜6 个文件｜**代码 0 行** |
| 被评审文档 | `docs/ARCHITECTURE.md` 1422 行（v0.6）｜`docs/VISUAL-GUIDE.md` 527 行（标题仍写 v0.4）｜`README.md` 64 行 |
| 评审视角 | **一人开发、业余时间、家里 Windows 电脑为主开发环境、无公司现场硬件** |
| 评审方式 | 设计全文精读 + 与仓库实际状态、本机 DSH 环境比对；**未运行任何代码（无可运行代码）** |
| 判定 | **Conditional-Go**——设计与定位值得做；但按当前路线不建议直接开工（见 §5），按 §6 裁剪后可开工 |
| 版本 | **v2**（2026-11-28）——据作者反馈修订：agent-agnostic 是刚需不是开源野心，上一版误判，见 §1-2、R-19、§7.6 |

---

## 1. 结论

**三句话**

1. **设计质量显著高于实现进度。** 1422 行文档对 0 行代码，v0.6 里已有 22 条变更、两次整节推翻自己，而 `packages/` 目录还不存在。当前最大风险不是"想不清"，是**用继续改设计来替代开工**——因为改文档的反馈回路比写代码短得多。
2. **定位没错——是上一版评审把两件事混在一起了（v2 已修正）。** agent-agnostic 对你不是野心而是**刚需**：你同时用 Claude Code 与 DeepSeek Harness，项目一旦贴合任一生态，另一个立刻失效。所以"可执行文件 + 纯文本技能库 + 进程边界契约"必须在第一天就是硬约束，不能"以后再解耦"。真正可以推迟的只有**面向第三方用户的开源发布**（对陌生人的契约稳定性、英文文档、命名 PK 复核）。上一版把这两件事打包成"40% 错位"，是判断错误；本版拆开处理：前者进 P0 并配验证机制（§7.6、R-29/R-30），后者维持 P2。
3. **技术上存在两个真障碍**，都在文档里被判为"已解决"其实没有：RS485 是总线而 Link 是点对点（R-01）；设备侧没有任何 fake，所以 PLC/addressing 那一半**在你家里无法验证**（R-07）。这两条不先解决，代码写到第二次换机时照样归零。

**风险登记册（按概率×影响排序）**

| 编号 | 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|---|
| K-1 | 文档继续迭代到 v1.x，工具从未跑通一次 | 高 | 致命 | §6.1 唯一验收标准 + 4 周节奏 |
| K-2 | 家机无 PLC/VFD，addressing 半边永远是纸面设计 | 高 | 高 | R-07 设备侧 sim |
| K-3 | 公司现场数据（IP/寄存器映射）随开发流入家机 | 中 | 合规事故 | §8 仓库三分 + `.gitignore` 默认拦截 |
| K-4 | 能力继续住在 DSH 插件里，"搬走"是假象 | 中 | 高 | §6.3 迁移矩阵先行 |
| K-5 | 文档与实现分叉（契约靠人记同步） | 中 | 中 | R-21 契约机检 |
| K-6 | 命名已被占用，发布前被迫改名 | 低 | 中 | 附录 B，可联网机器一次核实 |
| K-7 | 双 harness 支持退化成单 harness（胶水只在 DSH 侧验证过，因为插件掩盖了耦合） | 中 | 高 | 以 Claude Code 作**裸 harness 基准**（无 serial/devicenet 插件兜底），§7.6 一致性测试 |

---

## 2. 评审基准

### 2.1 环境约束（本评审据此判断，如有不符请指出）

| 项 | 假设 | 对结论的影响 |
|---|---|---|
| 人力 | 1 人，业余 6~10 h/周 | M0 必须 ≤4 周见到可用增量 |
| harness | **同时使用 Claude Code 与 DeepSeek Harness**，两者都要能跑同一套命令、同一份 `SKILL.md` | agent-agnostic 是 P0 硬约束（§7.6），不是可选项 |
| 主机 | 家里 Windows，无公司 DLP 干扰 | bootstrap 以 PowerShell 为首选载体 |
| 硬件 | 个人板（Nucleo/STM32、ESP32 等）+ USB-串口/RS485 模块；**无 PLC、无变频器** | 直接构成 R-07 阻塞 |
| 公司素材 | 只允许以脱敏样例进入家机 | §8 |
| 网络 | 可访问公网，但本机直连 pypi.org 失败 | bootstrap 需离线兜底 |

**这不是"周末写个小工具"的量级**：按文档现有 M0 范围（11 张表 + FTS5 + 内容寻址 + replay + topo 派生 + report + CI + 2 skill + 3 playbook）估算 5000~8000 行，业余节奏约 4~6 个月且全程无硬件反馈——这个组合的成功率很低，是本评审给出 Conditional-Go 的主要依据。

### 2.2 现状观察：能力现在住在插件里

本机 DSH profile（`~/.dsh/profiles/desktop/package.json`）装载 13 个 bundle，其中与本项目直接相关 3 个：

| 插件 | 形态 | 提供的能力 | 与 embsite 的关系 |
|---|---|---|---|
| `dsh-serial-tool` | `link:D:/data/dsh-plugins/…` | serial_open/send/read、协议 MD 库（Modbus/Fnet 等） | **必须迁移**，否则换 harness 归零 |
| `dsh-devicenet-tool` | `link:…` | dn_status/set/watch、DeviceNet 从站读写 | **必须迁移或明确不做** |
| `dsh-lcp-guard` | `link:…` | 程序下发/版本校验类 | 公司专属，不建议进家机 |

其余（univer-office、ticktick、cost-meter、better-sidebar、ai-usage、gitcommit、market、bridge）与本项目无关。

**这是本次评审最重要的输入之一**：你现在"在家能用 JLink/RTT/串口"，能力来源是这些插件，不是 embsite。插件不在，能力就不在——既证明项目值得做，也说明**迁移矩阵必须先于架构设计**（§6.3），否则架构做完才发现真正要搬的东西没搬。

---

## 3. 逐维度结论

| 维度 | 结论 | 一句话依据 |
|---|---|---|
| A 目标与定位 | **通过**（v2 修正） | agent-agnostic 是刚需而非野心（§2.1、§7.6）；只有开源**发布**时机可推迟（R-19） |
| B 现场图模型 | **需修改** | 总线建模缺失（R-01）、示例自校验不过（R-02） |
| C addressing 跨跳寻址 | **需修改** | 取数方式二义（R-03）、文件布局二义（R-05） |
| D 契约（CLI/JSON/退出码） | 通过（小修） | 退出码 40 混两种语义（R-11）、响应外壳不统一（R-22） |
| E 存储与证据链 | **需修改** | 主键策略自相矛盾（R-04）；日志分层是本篇最佳设计 |
| F 安全模型 | 通过（需清残留） | ADR-5 仍是已撤销的旧模型（R-06） |
| G 可测试性 | **需修改** | 只有烧录侧 fake，设备侧无 fake（R-07） |
| H 文档工程 | 需修改 | 决策/契约/测算三类混装（R-20）；交叉引用陈旧（R-23） |
| I 命名 / 许可 / 开源时机 | 通过（时机需调） | Apache-2.0 合适；第三方**发布**可推迟，但双 harness 支持不推迟（R-19） |
| J 环境层 L0（驱动/工具链） | **阻塞** | 完全空白，而这正是"重搭环境"的主体（R-08） |
| K 多 harness 契约（Claude Code + DSH） | 通过（需补验证） | 设计方向正确；耦合点只有 3 处，但缺一致性测试（R-29、R-30、§7.6） |

值得明确保留的三处（评审意见不是只有问题）：

1. **原始日志不进 `events` 表**（`ARCHITECTURE.md:624-656`）——量级问题由架构解决而非数据库解决，且断言用 `(stream, offset)` 指证据。这条是全文地基。
2. **撤销 nonce、单一控制平面**（`ARCHITECTURE.md:714-747`）——撤销得对，"审批结果必须回到 agent 循环里"是这版文档最重要的一句。
3. **用实测推翻自己的估算**（`ARCHITECTURE.md:993-1030`，1/3~1/2 → 111%）——这是文档可信度的唯一来源，建议把这个习惯固化成纪律：**未测过的数字不得与实测数字采用相同排版**（写成 `TODO(measure)`）。

---

## 4. 问题清单

### 4.1 阻塞·模型类（写第一行代码前必须定，约 0.5 天）

| 编号 | 位置 | 问题 | 建议 | 验收 |
|---|---|---|---|---|
| **R-01** | `ARCHITECTURE.md:463` | `TOPO_DUAL_MASTER`、波特率一致性、终端电阻三项检查要求"同一物理段"概念，但 Link 是点对点（a,b），模型里没有总线实体，**这三项检查在现有 schema 下写不出来** | 引入 `kind: bus` 的 Link（带 `members[]` + `role`），或最小改动：`links[].physical.segment: rs485_1` | `validate` 能对"同一 segment 两个 master"报 `TOPO_DUAL_MASTER` |
| **R-02** | `:482-507`, `:550-552` | 示例 `line3` 自身校验不过：`mcu` 声明了 `rs485` 端口（`:495`），`pls.start` 的 route 也引用 `[mcu.rs485, plc.rs485_1]`（`:550`），但 `links` 里**没有这条链路** | 补 link；同时 `validate` 清单需增加 `TOPO_ORPHAN_PORT`（现在只有 `ORPHAN_NODE`） | 10 份坏 yaml 里含"孤儿端口"一份 |
| **R-03** | `:311-312`, `:323` | `plc_mirror`（读 PLC 镜像，1 跳，可能过期）与 `route/target`（要求 PLC 代理透传，多数 PLC 不支持）**同时存在**，成功示例输出的却是 relay 路径。二义会实现成两个分支，最终表现为"有时候读到旧值"的玄学 bug | 显式 `via: mirror \| proxy \| direct`；`mirror` 必须配 `mirror_max_age_ms`，超龄返回 `STALE` 且**不得参与断言** | `validate` 对缺 `via` 的点报错；`data read` 输出 `via` 与 `age_ms` |
| **R-04** | `:900` vs `:1371` | `:900` 声明"主键用 UUID，不用 AUTOINCREMENT"，DDL 却是 `id INTEGER PRIMARY KEY` + 另设 `uuid` 列。两条都写着，实现者只能猜 | 二选一并写死：若以"将来可迁 PG"为准 → `uuid TEXT PRIMARY KEY`；若以查询性能为准 → 承认 rowid 并删除可移植性承诺 | DDL 与 §6.2.1 正文一致 |
| **R-05** | `:541` vs `:361`, `:399` | addressing 一处内联在 `site.yaml`，一处又输出到独立文件 `addressing/vfd.yaml` | 定为独立文件 + site 内 `include`（换站点复用同一设备映射表是真实需求） | loader 支持 include；两份示例 yaml 结构一致 |
| **R-06** | `:1202`, `:558` | ADR-5 与示例里的 `require_confirm:` 仍是已被 §5.6.0 撤销的 nonce 方案；`§5.6.4`（`:795-808`）明确"人不碰 CLI、用 `--execute` + `--reason`" | ADR-5 改写并标 `Superseded`；删除示例里的 `require_confirm` | 全文搜 `confirm`/`nonce` 只剩追述性说明 |

### 4.2 阻塞·家里能验证（否则回家第一天就卡住，约 1 天）

| 编号 | 位置 | 问题 | 建议 | 验收 |
|---|---|---|---|---|
| **R-07** | `:1152` | `FlavorFake` 只覆盖烧录侧（`backend: fake` 重放设备响应）。**设备侧（PLC/VFD）没有任何 fake**，你家里没有 PLC/变频器 ⇒ addressing 那一半永远无法在家里验证，只能"看起来对" | 新增设备侧 sim：① Modbus **TCP** 假从站（标准库 socket 即可实现，无需第三方依赖，模拟 VFD slave 5 / 0x0100=1234）；② Windows 虚拟串口对（com0com）上跑 RTU 假从站。命令形如 `embsite sim modbus --profile vfd_m --listen tcp:15020` | 无硬件、无 PLC 时，`data read --point vfd.freq` 走完整链路返回 12.34 Hz；`safe_range` 越界用例可复现 |
| **R-08** | `:99` | L0 环境层（驱动、工具链、pip 包、PATH）被写成非目标"doctor 只诊断不代跑安装"。而**"重搭环境"的痛 70% 在 L0**——回家第一天要装的是驱动和工具链，不是 SQLite schema | 不接管安装，但把安装固化成可执行清单：`bench.lock`（工具名+版本+获取方式+校验）→ `doctor` 比对 → `doctor --plan` 直接打印 `winget/pipx/pio` 命令 | 家机执行 `doctor --plan` 输出的命令可复制粘贴执行；`doctor --json` 逐项 `ok/missing` |
| **R-09** | 全文 | 核心与适配器未分层：ADR-1 选 Python 的理由（pyocd/pylink/pyserial）属于**适配器**，不是核心。结果是"跑 `site validate` 也得先装一堆 pip 包" | `core` 只用标准库（site 图 / DB / 事件 / 退出码 / replay / report / sim）；`adapters` 按需安装，缺失 → `exit 30` + 给安装命令 | 只装 Python（无 pip 包）即可运行 `embsite selftest --replay` 与 `report` |

### 4.3 阻塞·交付节奏（半天决策）

| 编号 | 位置 | 问题 | 建议 |
|---|---|---|---|
| **R-10** | `:1161-1174` | M0 的 11 条验收是 feature list，不是"换机可用"的证据；且量级与业余时间不匹配。它回答的是"我实现了什么"，不是"我回家能不能干活" | 换成 §6.1 的唯一验收标准 + 4 周节奏；把 `addressing`/FTS5/ocean/canvas 全部移出 M0 |

### 4.4 需修改（P1）

| 编号 | 位置 | 问题 | 建议 |
|---|---|---|---|
| R-11 | `:708` | 退出码 40 混两种语义：`readonly`（这台机器不允许写 → 停机上报）与 `guarded` 缺令牌（**应当回去找 harness 审批**）。agent 的正确动作相反 | 拆 40/41，或加 `error.mode: readonly\|guarded_missing_token` |
| R-12 | `:1388-1391` | `asserts` 主键 `(run_id, name)`：轮询/重试同一断言会直接主键冲突 | 加 `seq` 或明确"同名 upsert，以最后一次为准并保留历史事件" |
| R-13 | `:957` | `stats failure-rate --assert smoke.led --since 90d` 依赖断言名是跨 run 的稳定命名空间，但文档未规定命名规则 | 强制 `--assert-name` 或固定 `<suite>.<step>`；写进 CONTRACT |
| R-14 | `:598-599` | 证据链比对的是 ELF **文件** sha，实际写入的是 ELF→bin/扇区字节 | 同时记 `image_sha`（文件）与 `payload_sha`（实际写入字节，`--verify` 回读对齐后者） |
| R-15 | `:1412`, `:1415` | 默认 contentless FTS5 **不支持 UPDATE/DELETE**（`contentless_delete=1` 需 SQLite ≥3.43），而 `db prune` 恰恰要删热层索引行 | 明确 `contentless_delete=1` 版本要求，或改为普通 fts5 表 / 提供"重建索引"路径 |
| R-16 | `:778-791` | `guarded` 的令牌是环境变量，任何进程都能设 `EMBSITE_ALLOW_WRITE=1` | 文档里直说它是**减速带不是安全边界**（现在的措辞容易被读成权限系统） |
| R-17 | `:559`, `:753` | `max_flash_per_run: 3` 对 agent 循环无效（100 run × 3 次 = 300 次烧录） | 加 `max_flash_per_hour/day` + 冷却；这是唯一能拦住空转打硬件的东西 |
| R-18 | `:1170` | M0 验收要求用 `kill -9` 验证 `ended_at IS NULL`——Windows 没有 SIGKILL | 改为 `Stop-Process -Force`，或限定 Linux CI 执行 |
| R-19 | `:94`, `:47-60` | （v2 收窄）目标 7 的**机制**——fixtures / replay / 无硬件可跑——是 P0 必需，而且正是"两个 harness 都能验证"的基础；只有**面向第三方**的部分（英文文档、对外契约稳定性、命名 PK 复核）可推迟 | 机制保留并进 P0；第三方发布推迟到"第二次换机成功 + Claude Code 侧连跑两周"之后。命名 PK 结论保留，不再投入时间 |
| R-20 | `:11-36`, `:1421-1422` | 变更摘要与"v0.5/v0.6 相对修正"属于 git 历史与 ADR 的职责，住在设计文档里会让每次修订都要动全文，这是文档能长到 1422 行的结构性原因 | 拆：`CONTRACT.md`（契约，400 行内）+ `ARCHITECTURE.md`（架构，300 行内）+ `ADR/NNNN-*.md`（一条决策一文件，含 Alternatives/Supersedes）+ `NOTES/*.md`（实测，带日期，过期即删）+ `NEXT.md`（本周切片，50 行） |
| R-21 | `:120` | "退出码是公开 API，改动要 bump 版本"是纪律，不是机制；三个月后必分叉 | 契约段落由代码生成，CI 里 `embsite contract --markdown \| diff -` 比对 |
| R-22 | `:672-674` vs `:799-802` | 成功响应有 `run_id`/`command`，dry-run 响应没有；`error`/`trace` 外壳不一致 | 统一响应外壳：`{ok, command, run_id, dry_run?, result, error, trace}` |
| R-23 | `:1030`；`VISUAL-GUIDE.md:1` | `:1030` 引"§4.2 曾写 1/3~1/2"，但本文 §4.2 是运行时拓扑，无此估算；VISUAL-GUIDE 标题仍写"配 v0.4"，正文已含 v0.6 的图 1B（`:86`） | 修正引用；标题去版本号 |
| R-24 | 全项目（实测） | Windows 控制台按 ANSI(936) 解码 UTF-8 文本会**吞换行**：`Get-Content docs/ARCHITECTURE.md` 只读出 1118 行（实际 1422 行）、中文全乱码 | CLI 必须显式 UTF-8 输出（`sys.stdout.reconfigure(encoding='utf-8')`）、明确 `--json` 的 `ensure_ascii` 与 BOM 策略；`bootstrap.ps1` 里 `chcp 65001` + `-Encoding UTF8` |
| R-29 | `:778-791`（guarded）、`:1073-1082`（薄清单） | `guarded` 靠 harness 注入环境变量令牌，这是**全项目唯一真正的 harness 耦合点**。两边注入手法不同（Claude Code 的 `settings.json` 静态 `env` / hook；DSH 的审批后注入）。若只按 DSH 写，换到 Claude Code 会静默退化成 `open`，而"静默退化"正是这个项目要消灭的失败模式 | 注入方式**不进 embsite**；写两份 ≤10 行的适配说明（`deploy/harness/{claude-code,dsh}.md`），embsite 只验 `EMBSITE_ALLOW_WRITE` 存在；`doctor` 打印检测到的 `client` 与当前 `safety.mode` |
| R-30 | `:1073-1082` | skills 在两边落盘位置不同，手工复制必然漂移；且 `SKILL.md` 若用了某生态特有字段，另一侧会解析失败或被忽略 | `embsite skills export --for claude-code\|dsh\|codex`；`SKILL.md` frontmatter 只用最小公共子集（`name`/`description` + 正文），**禁止**塞生态扩展字段（如 `allowed-tools`），需要时放薄适配层 |

### 4.5 P2（可有可无，别现在做）

| 编号 | 内容 |
|---|---|
| R-25 | SQLite 并发未写：WAL 单写者 + `busy_timeout`；agent 与人同时跑时的行为要定 |
| R-26 | README 状态"设计定稿，M0 开发中"与 0 行代码实际不符（建议 `M0 [0/11]` 或直接删掉状态行） |
| R-27 | `power` service 已预留但明确不实现，建议注释掉而不是留着 |
| R-28 | 命名四处空闲未核实（附录 B） |

---

### 4.6 R-31 · 工具链解析依赖 shell 初始化（2026-12-02 补充）

| 编号 | 位置 | 问题 | 建议 | 验收 |
|---|---|---|---|---|
| **R-31** | `:99`（doctor 定位）、`:1165`（M0 验收）、venv 类环境 | 工具链装在**虚拟环境**里，且环境变量挂在**交互式** shell 配置中。agent 一律非交互调用 ⇒ 工具全部不可见；而 `doctor` 只有"有/无"两态，会把这种情况误报成"未安装"并给出**错误的安装指引** | `bench.lock` 增 `toolchains:` 段（**唯一允许绝对路径的地方**）；site 只写逻辑名；适配器禁止依赖 shell 初始化文件，改为显式注入 env；`doctor` 三态；工具链身份进事件与指纹 | 非交互、不 source 任何脚本的前提下 `embsite build` 成功；`doctor` 对"已声明但不在 PATH"报 declared 而非 missing |

**风险等级**：概率 **高** / 影响 **高**（"人跑成功、agent 跑挂"是本项目要消灭的头号失败模式，现在它在单机内部复现）

#### 实测证据（WSL2 Ubuntu + Zephyr v4.4.0）

**① 环境是装好的，但锁在交互式 shell 里**

```
~/zephyrproject/.venv/bin/west  → West version: v1.5.0
~/zephyr-sdk-1.0.1              → SDK 1.0.1
~/zephyrproject/zephyr          → 231e3c5c569 (v4.4.0)
```

**② 三种调用方式下的可见性**

```
[bash -c   非交互]       west=MISSING          ← agent 的调用方式
[bash -lc  非交互+登录]   west=MISSING          ← -l 不等于 -i
[bash -ic  强制交互]      west=/home/zhu/zephyrproject/.venv/bin/west
```

根因在 `~/.bashrc` 的结构性位置：

```
第 6-9 行:   case $- in *i*) ;; *) return;; esac      ← 交互式守卫，非交互直接 return
第 132-134:  source ~/zephyrproject/.venv/bin/activate
            export ZEPHYR_SDK_INSTALL_DIR=~/zephyr-sdk-1.0.1
```

`bash -lc` 虽会经 `~/.profile` 打开 `.bashrc`，但守卫在它生效前就 return 了 —— 打开等于白读。

**③ "直接激活 venv"只解决一半**

```
source activate  → west 可用，VIRTUAL_ENV 正确
                 → ZEPHYR_SDK_INSTALL_DIR 仍是 <unset>   ← 它在 .bashrc:134，不在 activate 里
```

`activate` 的本质只是往 `PATH` 前插目录 + 设 `VIRTUAL_ENV`；**Python 本身不读 `VIRTUAL_ENV`**，
真正起作用的是 PATH 顺序。所以这件事可以完全脱离 shell 完成。

**④ 传输层没问题，问题只在环境解析**

```
wsl -e 的 stdout = UTF-8 逐字节；退出码 42 精确穿透；无 CRLF 翻译；无混入诊断
```

§1 的"进程边界"论证跨 VM **仍然成立**，坏的只有工具解析这一层。

#### 建议实现

**a. `bench.lock` 增 `toolchains:` 段**

```yaml
toolchains:
  zephyr-4.4:
    platform: linux
    provides: [west]
    venv: ~/zephyrproject/.venv
    env:
      ZEPHYR_SDK_INSTALL_DIR: ~/zephyr-sdk-1.0.1
      ZEPHYR_BASE: ~/zephyrproject/zephyr
  keil-5:
    platform: win32
    provides: [UV4]
    executable: C:/Keil_v5/UV4/UV4.exe
```

**b. site 只写逻辑名**（守住 §3 纪律 4：sites 里禁止绝对路径）

```yaml
build:
  backend: west
  toolchain: zephyr-4.4
```

**c. 适配器显式注入 env，不经过 shell**（等价于 activate，但不需要 bash，Windows/Linux 同一套逻辑）

```python
env = os.environ.copy()
env["PATH"] = f"{venv}/bin:" + env["PATH"]
env["VIRTUAL_ENV"] = venv
env.update(toolchain_env)
subprocess.run([f"{venv}/bin/west", "build", "-b", board], env=env, cwd=workdir)
```

**d. `doctor` 三态**

| 状态 | 判定 | 输出 |
|---|---|---|
| **on-path** | `shutil.which()` 命中 | `ok: west 1.5.0 @ /path` |
| **declared** | which 未命中，但 lock 里有声明 | `ok(declared): 将通过 bench.lock 显式调用，无需安装` |
| **missing** | 两者皆无 | `missing: 安装命令…` |

第二行就是本机实况。按现有设计会被归成 missing，然后建议重装一个已经装好的东西。

**e. `doctor` 必须用与 agent 相同的方式探测**：非交互、无 shell 初始化。
否则会"doctor 全绿但真跑挂"，比直接报错更坏。

**f. 工具链身份进证据链**

```
build.begin.toolchain = {
  west: "1.5.0", sdk: "1.0.1",
  zephyr_base: "231e3c5c569", zephyr_version: "v4.4.0",
  python: "3.12.3", resolved_from: "bench.lock:zephyr-4.4"
}
```

记 **SDK 版本**而不是 gcc 路径 —— SDK 1.0.1 内含多条工具链，具体用哪条由板子决定，
记路径会让"换板子"假装成"换环境"。

**关联**：R-08（L0 环境层）· R-29（harness 注入，同一类"静默退化"）· R-21（契约机检）·
§3 纪律 4（sites 禁绝对路径 —— `toolchains` 段正是它的配套出口）

#### 实现状态（2026-12-02）：已落地

`embsite.lock.yaml` + `embsite tool list|env` + `doctor` 五态解析已提交（commit `5832849` 之后）。
落地时比本条建议多出两个状态，因为这两种情况给错建议最坑人：

| 状态 | 含义 | embsite 的动作 |
|---|---|---|
| `declared` | 声明了且路径存在 | 可用，优先于 PATH |
| `on-path` | 未声明但 `path_prepend`/PATH 命中 | 可用 |
| `other-platform` | 声明的是别的平台 | **不算缺失**，不给安装命令 |
| `stale` | 声明了但路径/激活脚本已不存在 | 提示**改路径**，明确不重装 |
| `missing` | 既未声明也不在 PATH | 才给 `plan` 安装命令 |

验收结果（WSL 实跑，未 source 任何脚本、未激活 venv）：

```
$ wsl -e bash -c "command -v west"        → MISSING
$ wsl -e python3 -m embsite doctor --lock examples/lock/wsl-zephyr.yaml
  declared  west                /home/zhu/zephyrproject/.venv/bin/west   [zephyr-4.4]
  on-path   arm-zephyr-eabi-gcc /home/zhu/zephyr-sdk-1.0.1/gnu/arm-zephyr-eabi/bin/...  [zephyr-sdk]
```

**R-31 关闭。**

---

## 5. 开工顺序建议

必须按这个顺序，因为后面依赖前面：

```
① 模型定稿（R-01~R-06）              0.5 天，只改文档/示例 yaml
② 迁移矩阵（§6.3）+ bench.lock v0    1 天，扫本机插件与 PATH
③ P0 骨架 4 周（§6.4）               每周一个可演示增量
④ 换机演练（唯一验收）                0.5 天，含失败复现
```

**不要做的事**：在 ① 之前写 loader；在 ② 之前设计 adapter 接口；在 ④ 之前碰 addressing 生成管线与 FTS5。

---

## 6. 范围裁剪

### 6.1 唯一验收标准：换机演练

> 在**一台从没装过任何东西**的 Windows 上：`git clone` → `bootstrap.ps1` → `embsite selftest` 全绿（≤10 分钟）→ 插上板子，`build` / `flash --verify --reset` / `rtt expect "PASS"` 三条命令跑通（≤20 分钟）。

替代现有 11 条 checkbox。**恢复时间预算**：

| 步骤 | 目标 | 现状 | 达成条件 |
|---|---|---|---|
| 装 Python / 工具链 | ≤8 min | 手工 30~120 min | R-08 `bench.lock` + `doctor --plan` |
| bench 配置落地 | ≤1 min | 散落在 prompt/插件里 | `embsite bench import` |
| 技能落到 harness | ≤1 min | 手抄目录 | `embsite skills export` |
| 无硬件自检 | ≤1 min | 不存在 | R-09 标准库 core + fixtures |
| 首块板烧录 | ≤20 min | 靠记忆 | matcher 认设备 + 驱动在 lock 里 |
| **合计** | **≤30 min** | **1~2 天** | |

演练方式（今天就能做）：新开一个 Windows 用户，或清空 `PATH` 与 `%LOCALAPPDATA%\embsite` 后重跑。**演练一次会发现缺的东西和文档里写的完全不是一回事**——那些才是要写进文档的内容。

### 6.2 优先级重排：备份 > 工具 > 分析

| 优先级 | 内容 | 量级 | 理由 |
|---|---|---|---|
| **P0** | site 图（含 R-01 总线）+ matcher + validate（先 4 类）+ flash/reset + rtt/serial expect + SQLite 三表 + 退出码 + **bootstrap + export/import** + `skills export`（两个 harness）+ **双 harness 一致性测试** + `selftest --replay` | ~1600 行 | 直接对应"回家 30 分钟能干活的全部内容" |
| **P1** | platformio 一个适配器 + `report --md` + addressing（只读 + `safe_range`）+ `topo show --mermaid` + 设备侧 sim（R-07） | ~800 行 | 让 addressing 能在家里被验证 |
| **P2 全部推后** | FTS5、`annotate/link/blame`、Obsidian、canvas、PG、`tap`、ADS、addressing 七步生成管线、`stats flaky` | — | 都需要历史数据才产生价值；回家第一周不会有 300 次 run |

### 6.3 迁移矩阵（先做，1 天）

以本机插件清单为第一列，逐项判定"能力 / 便利 / 公司专属"：

| 能力 | 现状载体 | embsite 目标命令 | 家机必需 | 结论 |
|---|---|---|---|---|
| 串口枚举/打开/收发 | `dsh-serial-tool` | `embsite serial …` | 是 | 迁移 |
| 协议帧构造/CRC/字节序 | `dsh-serial-tool` 的协议 MD | `embsite proto resolve` | 是 | 迁移（MD 库本身可复用，属资产） |
| SWD 烧录 / 复位 / RTT | 手工 st-flash / JLink | `embsite flash/reset/rtt` | 是 | 新建 |
| 构建 | 手工 `pio run` | `embsite build` | 是 | 新建（只做 pio） |
| Modbus/DeviceNet 读写 | `dsh-devicenet-tool` | `embsite data read/write` | 是（M3） | 迁移或明说不做 |
| 版本校验/下发检查 | `dsh-lcp-guard` | — | **否** | 公司专属，不进家机 |
| AI 台账 / Office / 待办 | 各插件 | — | 否 | 不迁 |

只有前 5 行需要 embsite 化，其余是环境而非能力。**这份表就是 `bench.lock` 的第一列。**

### 6.4 四周节奏

| 周 | 交付 | 验收（可复制粘贴） |
|---|---|---|
| W1 | 模型定稿 + bench 仓库结构 + loader + `validate` 4 类 + 10 份坏 yaml fixture | `embsite site validate fixtures/bad/dual_master.yaml; echo $?` → `35` |
| W2 | SQLite 三表 + 事件 + 退出码 + `FlavorFake` + 走 fake 的 `flash`/`reset` | `selftest --replay` 绿；`--json` 四类事件齐 |
| W3 | 真板：ST-Link + VCP matcher（vid/pid）、`flash --verify --reset`、`rtt expect` | 家里板子 PASS 一次；拔探针 → `exit 10` |
| W4 | `bench export/import` + `skills export` + `report --md` + **换机演练**（含 Claude Code 侧） | 新用户环境 ≤30 min 烧板成功；**同一份 `SKILL.md` 在 Claude Code 与 DSH 各跑一次同一套命令，产出字段级一致的 jsonl** |

addressing 放第 5 周之后，因为要先有 R-07 的 sim 才能验证。

---

## 7. 针对"家里开发"的具体技术建议

**7.1 core 零依赖**（R-09）
`stdlib-only` 的 core 是"回家第一天能用"的前提：只要有 Python，site 图、DB、事件、replay、report、sim 全部可用；工具链缺失不影响看历史与改拓扑。

**7.2 不接管安装，但固化安装**（R-08）
`bench.lock` 用文本记录"名字 + 版本 + 获取命令 + 校验方式"，`doctor` 比对，`doctor --plan` 打印命令。避免的事：把 `winget install` 硬编码进程序（版本漂移、需要提权、跨机器不可控）。

**7.3 家里没有 PLC 也能验证 addressing**（R-07）
两条路，都不需要公司设备：
- **Modbus TCP 假从站**：标准库 socket 手写 PDU 即可（MBAP 7 字节 + PDU），模拟 VFD `slave 5 / 0x0100 = 1234`。好处是零依赖、跨机器一致。
- **虚拟串口对 + RTU**：com0com 建 `COM20↔COM21`，一端跑 RTU 假从站。注意这是 Windows 唯一需要装驱动的地方，应列入 `bench.lock`。

这条同时解决"addressing 的 `via: proxy` 到底能不能落地"的问题——先让 sim 扮演 PLC 网关。

**7.4 `bench export/import` 是"带走"的实体**
`site.yaml` + addressing + suites + skills + lock + fixtures 打成一个 tar；DB 不进包（jsonl/fixtures 进）。`import` 顺手把 skills 落到 DSH/Claude/Codex 各自目录——因为你换的不只是电脑，还可能是 harness。

**7.5 Windows 文本编码（实测，R-24）**
本次评审实测：PowerShell 按 ANSI(936) 读 UTF-8 文档，1422 行读成 1118 行、中文全乱码（每 4~5 行就有一个 `\n` 被当作 GBK 尾字节吞掉）。这意味着**跨进程文本交换是这类项目最隐蔽的跨机器差异来源**。要求：所有输出显式 UTF-8；`--json` 的 `ensure_ascii` 与 BOM 策略写进 CONTRACT；脚本统一 `chcp 65001`。

**7.6 两个 harness 的最小适配面（v2 新增）**

结论：把"支持两个 harness"降级成 **1 份契约 + 3 个耦合点 + 1 个基准测试**，否则它会变成无底洞。除这 3 处，代码里不允许出现任何 harness 名字（文档 `:118` 已立此规矩，很好，缺的是**验收机制**）。

| # | 耦合点 | Claude Code | DeepSeek Harness | embsite 侧做法 |
|---|---|---|---|---|
| ① | 技能落盘位置 | `.claude/skills/<name>/SKILL.md`（或插件 marketplace） | `~/.dsh` 技能目录 / 插件提供 | `skills export --for X`，只复制不解析 |
| ② | 写操作令牌注入 | `settings.json` 的 `env`，或 hook 包装命令 | 审批通过后由 harness 注入 | 只验 `EMBSITE_ALLOW_WRITE` 存在；注入手法写进 `deploy/harness/*.md`（各 ≤10 行） |
| ③ | 入口清单 | `CLAUDE.md` | `AGENTS.md` / `dsh-plugin.json` | 清单里只写"读 skills/ + 只用 `embsite --json`"，**不放逻辑**，否则就是重新绑定的开始 |

**"不绑定"的可验证定义**（要测试，不要声明）：

> 同一份 `fixtures/` + 同一批 CLI 调用（`site validate` / `flash` / `rtt expect` / `report`），在 **Claude Code** 与 **DSH** 里各跑一遍，必须产出**字段级一致**的 jsonl —— 只允许 `client` / `session` 两个审计字段不同。

**关键选择：把 Claude Code 当"裸基准"，而不是 DSH。** 因为本机 DSH 装了 `dsh-serial-tool`、`dsh-devicenet-tool`，它们会在你已经耦合了生态时仍然"看起来能跑"——耦合被插件掩盖了。Claude Code 侧没有等价内置能力（串口/RTT 只能走 embsite 自己的 CLI），所以**在 Claude Code 里跑通，才算真的解耦**。建议：Claude Code 侧全绿 = P0 验收条件；DSH 侧只作回归。

还有一条容易被忽略但很重要：**两边的审批模型都不会允许 embsite 自己弹确认框**（Claude Code 有自己的 permission 规则，DSH 有 approval 策略）。这反过来印证了 `:712` 起"单一控制平面"的结论是对的，也说明 `guarded` 只能是减速带（R-16），不能指望它做权限。

---

## 8. 合规边界（家庭开发尤其重要）

家机是主开发环境，也就是**最容易被公司现场数据污染的地方**。`site.yaml` 里的 IP、`slave_id`、`%MW120`、寄存器映射属于现场资料，不应随开发流入家机。

| 目录 | 内容 | 位置 | 进 git |
|---|---|---|---|
| `embsite/` | 工具本体，无任何现场信息 | 家 + 公司 | 是（将来可开源） |
| `bench-private/` | 公司现场配置（line3 等） | **仅公司** | 否，`.gitignore` 默认拦截 |
| `bench-home/` | 家里板的 site.yaml（Nucleo/ESP32，脱敏） | 家 | 是（私有仓库） |

顺带的好消息：**同一套 CLI 跑两种现场，本身就是最好的架构验收**——公司跑 `line3`（PC↔PLC↔VFD），家里跑 `nucleo`（host↔stl↔mcu）。如果为了跑家里的板子要改代码，说明 site 图抽象没做对，这比任何单元测试都准。

---

## 9. 下一步（时间盒）

| 选项 | 内容 | 时间盒 |
|---|---|---|
| **A（推荐）** | 按 §4.1 逐条改设计：R-01~R-06 定稿 + 10 份坏 yaml 示例；同时产出迁移矩阵、`bench.lock` v0、两份 harness 适配说明（各 ≤10 行） | 2 天 |
| B | 跳过评审直接写 P0 骨架（core 零依赖 + fake），R-01 用最小改动 `segment` 试水 | 1 周 |
| C | 先做零代码资产搬迁：把 line3 拓扑、常用命令、踩过的坑整理成 markdown + site.yaml 草案 | 0.5 天 |
| D | 按 R-20 重排文档结构（400+300+ADR+NOTES） | 1 天 |

顺序建议：**A 的前半天做 R-01~R-06（不动结构也能改），再做 D，再进 B**。理由：模型类问题如果不先定，写 loader 的两天会白花。

---

## 附录 A · 文档缺陷清单（纯事实）

| # | 位置 | 缺陷 |
|---|---|---|
| A1 | `:1202`、`:558` | ADR-5 与示例 `require_confirm` 与 §5.6（`:795-808`）冲突 |
| A2 | `:900` vs `:1371` | UUID 主键 vs `INTEGER PRIMARY KEY` |
| A3 | `:1030` | 引"§4.2 曾写 1/3~1/2"，本文 §4.2 无此内容 |
| A4 | `:11-36`、`:1421-1422` | 变更摘要与版本修正注属 git/ADR |
| A5 | `:361`、`:399` vs `:541` | addressing 布局二义 |
| A6 | `:672-674` vs `:799-802` | 响应外壳不统一 |
| A7 | `:492-507`、`:550-552` | 示例 line3 缺 `mcu.rs485` 链路 |
| A8 | `:1388-1391` | `asserts` 主键与轮询冲突 |
| A9 | `VISUAL-GUIDE.md:1` | 标题"配 v0.4"，正文含 v0.6 内容（`:86`） |
| A10 | `README.md:9` | 状态"M0 开发中"与 0 行代码不符 |

## 附录 B · 本次评审未验证的事项

1. **命名可用性**：PyPI/npm/crates.io/GitHub 四处空闲的说法未核实——本机 `Invoke-WebRequest` 与抓取工具均无法直连 `pypi.org`（网络受限）。请在能联网的机器上复核一次。
2. **本机是否就是"家里的电脑"**：按你的说明记为是，但本机装着公司相关插件（`dsh-lcp-guard`、`dsh-devicenet-tool`），请确认这些是否也要在家机保留（涉及 §8）。
3. **现有插件源码**（`D:/data/dsh-plugins/*`）未审阅，因此"能否抽成独立 CLI"只做了可行性判断、未做工作量评估。
4. **未运行任何代码**，所有行为类结论均来自文档推演。
5. **com0com / 标准库假从站的实测可行性**未验证（§7.3 属设计建议）。
6. **Claude Code 侧的具体机制**（skills 目录约定、`settings.json` 的 `env` / hook 注入写法）未在本机验证，§7.6 仅按公开约定假定，落地前需实测一次。

## 附录 C · 评审方法

- 精读 `README.md`(64) + `docs/ARCHITECTURE.md`(1422) + `docs/VISUAL-GUIDE.md`(527)，共 2013 行；与 `git ls-files`、`git log`、本机 `~/.dsh/profiles/desktop/package.json` 交叉核对。
- 所有行号以文件**实际行号**为准（用 Python 按 UTF-8 定位锚点，避免 PowerShell 按 ANSI 解码造成的行号漂移——见 R-24，本次即被它误导过一次：`Get-Content` 报 1118 行）。
- 本评审未修改任何设计文件；结论均为建议，最终取舍由作者决定。
- **v2 修订依据**：作者指出"同时使用 Claude Code 与 DeepSeek Harness，不想绑定任何生态"——据此撤回 v1 中"agent-agnostic 是可推迟的开源野心"的判断，改为 P0 硬约束，并补齐 §7.6 与 R-29/R-30。
