# embsite

> **An agent-agnostic embedded site toolkit with replayable evidence.**

> 把烧录、RTT、串口、PLC 读写、构建、日志检索这一套半自动化能力，从任何单一 AI harness 里解绑出来，
> 做成「可执行文件 + 纯文本技能库」。任何能跑 shell、能读 JSON、能看退出码的 agent 都能用；
> 没有硬件也能在 CI 里验证。

**状态：设计定稿，M0 开发中。**

- 设计全文 → [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- 图解（表结构 / 关联查询 / FTS5 / safety.mode / addressing） → [`docs/VISUAL-GUIDE.md`](docs/VISUAL-GUIDE.md)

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
