# embsite

> **An agent-agnostic embedded site toolkit with replayable evidence.**

> 把烧录、RTT、串口、PLC 读写、构建、日志检索这一套半自动化能力，从任何单一 AI harness 里解绑出来，
> 做成「可执行文件 + 纯文本技能库」。任何能跑 shell、能读 JSON、能看退出码的 agent 都能用；
> 没有硬件也能在 CI 里验证。

**状态：设计定稿 v0.6；M0 骨架已落地（core 零依赖：site 图 / validate / 退出码 / selftest）。**

- 设计全文 → [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- 图解（表结构 / 关联查询 / FTS5 / safety.mode / addressing） → [`docs/VISUAL-GUIDE.md`](docs/VISUAL-GUIDE.md)
- 设计评审（含 R-01~R-31 问题清单） → [`docs/REVIEWS/2026-11-28-design-review.md`](docs/REVIEWS/2026-11-28-design-review.md)

## 现在就能跑（零依赖）

只装 Python ≥3.11，**不需要任何 pip 包**：

```bash
git clone <repo> && cd embsite
export PYTHONPATH=packages          # 或 pipx install -e .

python -m embsite selftest                    # 无硬件自检
python -m embsite site validate fixtures/good/line3.yaml
python -m embsite site validate fixtures/bad/dual_master.yaml   # → exit 35 + TOPO_DUAL_MASTER
python -m embsite topo path --site fixtures/good/line3.yaml --to mcu --service flash
python -m embsite doctor --json
```

已实现的命令：`doctor` / `selftest` / `site validate|show` / `topo path` / `tool list|env`。
`flash` / `rtt` / `data` 等尚未实现。

### 重工具链怎么处理

Zephyr SDK、ESP-IDF、Keil 这类**重工具链不进本项目**：不打包、不下载、不安装。
只在 `embsite.lock.yaml` 里记「它在哪」，然后由 embsite 解析成绝对路径与环境变量：

```yaml
toolchains:
  zephyr-4.4:
    platform: linux
    provides: [west]
    venv: ~/zephyrproject/.venv            # 不需要 source activate
    env:
      ZEPHYR_SDK_INSTALL_DIR: ~/zephyr-sdk-1.0.1
```

```bash
python -m embsite doctor        # 五种状态：declared / on-path / other-platform / stale / missing
python -m embsite tool env west # 打印 path + env + 调用前缀，供 agent 非交互调用
```

关键点：`west` 装在 venv 里、`ZEPHYR_SDK_INSTALL_DIR` 挂在 `~/.bashrc` 的交互式守卫之后时，
**agent 的调用默认看不到它们**。lock 把它变成明确的声明，不需要改你的 shell 配置。

`.yaml` 站点由内置的**严格子集解析器**读取（拒绝锚点、块标量等构造，不猜）；
需要完整 YAML 语法时再 `pip install PyYAML`，程序会自动优先使用它。


---

## 三个核心概念

| 概念 | 一句话 |
|---|---|
| **Site（现场）** | `Node` / `Port` / `Link` 构成的有向图。**能力（services）挂在链路上，不在设备上** —— 能不能读变频器，取决于 `PC→PLC→VFD` 每一跳是否支持中转 |
| **Trace（事件流）** | 事件是骨骼，artifact 是血肉。**原始日志永不进 `events` 表**，走 `streams` + 压缩 artifact + 偏移引用 |
| **Store（数据）** | SQLite 本地真相 + contentless FTS5 + jsonl 交换格式。**结论层（runs/asserts/annotations/relations）永久保留** |

## 命令面预览

```bash
embsite flash   --site line3 --node mcu --image build/app.elf --verify --reset
embsite topo    show --site line3 --mermaid
embsite topo    explain --site line3 --point vfd.freq
embsite build   --site line3 --node mcu
embsite data    read --site line3 --point vfd.freq --json
embsite search  "0xDEADBEEF" --kind stream
embsite runs    related <run_id>
embsite report  <run_id> --obsidian
embsite selftest                      # 无硬件自检
```

## 支持范围

STM32 / Cortex-M（ST-Link、pyOCD、OpenOCD、J-Link） · ESP32（esptool）·
PLC（台达 Modbus RTU/TCP、倍福 TwinCAT ADS）· 构建（PlatformIO、CMake、Make、ESP-IDF、Keil/IAR）·
归档（Obsidian）

`embedded` `SWD` `JTAG` `RTT` `ST-Link` `J-Link` `STM32` `ESP32` `Modbus` `TwinCAT` `ADS` `PLC`
`hardware-in-the-loop` `HIL` `firmware` `flashing` `oscilloscope-free debugging` `AI agent` `skill`

## 命名说明

`embsite` = **emb**edded + **site**。PyPI、npm、crates.io、GitHub 组织名四处均空闲。

曾考虑并否决：

| 名称 | 否决原因 |
|---|---|
| `embkit` | PyPI 包（Embedding Kit，OHSU，仍在活跃发布）与 GitHub 组织名均被占用，且该组织定位几乎相同 |
| `benchkit` / `probekit` / `siteforge` / `siteprobe` | PyPI 已被占用 |
| `hilkit` | PyPI 空闲，但 Dojo Five 有同名同领域商业产品 HIL Kit |
| `embbench` | 与 Embench（嵌入式权威基准套件）易混 |
| `siterig` | GitHub 组织名 + `siterig.io` 均已被英国一家托管公司占用 |
| `sitekit` | Google Site Kit 品牌冲突 |

## 协议

Apache-2.0
