# microduck-build

基于 Microduck 的整机复刻与增强项目：使用 **Radxa Zero 3W + 飞特 HD-1910-C001 ×15**，保留鸭子的机械形态和运动能力，并加入本地语音命令、云端对话、整机状态分析和指定舵机排障。

本仓库是整机父仓库，记录机械、电源、装配、训练和验证文档；实际语音与 Replica 增强代码位于独立子仓库 [`shenjin73/microduck-replica`](https://github.com/shenjin73/microduck-replica)，父仓库通过 submodule 固定其版本。

> 当前已经不是“只有选型、尚未通信”的早期状态：整机装配、站立/坐下与头部动作、语音问答和第一版排障 Agent 都有实机验证记录。训练研究仍在继续，仿真结果不等于真机可用。

## 当前功能

### 整机与控制

- 15 颗飞特 HD-1910-C001，1 Mbps 半双工 TTL 总线。
- Radxa Zero 3W 运行控制、Studio、语音和传感器服务。
- 官方 RPI Robot HAT 负责舵机接口、音频和主控 5V 供电。
- NP-F550 2S 电池，标称 7.4V、满电约 8.4V。
- 支持站立、坐下、头部动作、移动、声音和 Studio 中控；具体能力以当前模型和实机状态为准。
- 已接入 IMU、摄像头、VL53L8CX ToF；TOF 可用于前进时的障碍判断。

### 语音与排障 Agent

- 本地 Vosk 识别动作口令，DeepSeek 提供 ASR、对话和 TTS。
- 支持直接询问电压、主板温度、当前音量和当前 Wi-Fi SSID。
- 支持“声音响一点”“音量调到 50%”等运行时音量调节。
- Agent 可读取整机健康、舵机总线、单颗舵机和固定服务状态，回答“现在整机状态怎么样”“哪颗舵机最热”等问题。
- 支持“转动 11 号舵机”：识别具体编号，小角度转动、恢复原位、卸力并交还主程序。其他合法编号同样可用。
- Agent 默认只读；唯一动作工具具有编号一致性、维护接管、限位、回读和 60 秒重复命令去重保护。
- DeepSeek API 调用使用直连；TTS 显式禁用环境代理。

功能边界与实机验收详见 [`working-docs/duck-agent-functional-spec.md`](working-docs/duck-agent-functional-spec.md)。

### 手柄与麦克风

DualSense 桥接已支持将手柄 HID 报告中的 Opus 麦克风音频送入语音链路，同时过滤原始输入并创建虚拟手柄，避免音频字节被误识别为摇杆动作。R3 支持按住说话。实现与实机记录见 [`working-docs/ps5-dualsense-bluetooth-mic-options.md`](working-docs/ps5-dualsense-bluetooth-mic-options.md)。

## 当前状态

| 子系统 | 状态 | 证据与边界 |
|---|---|---|
| 整机装配、供电与总线 | 已实机验证 | 装配和首次上电记录、电源网络核对 |
| 站立、坐下、头部与语音动作 | 已实机验证 | 动作仍受坐姿、扭矩、策略和安全条件限制 |
| DeepSeek 语音问答 | 已实机验证 | 依赖网络；云端超时和播放缓冲仍需持续优化 |
| 排障 Agent 第一版 | 已实现并实机验收 | 白名单状态查询 + 单颗舵机受控测试 |
| DualSense 麦克风与过滤手柄 | 已实机验收 | 长期稳定性继续观察 |
| 训练与新动作研究 | 进行中 | 仿真成功不等于可以安全部署到真机 |
| 从 GitHub 完整恢复整机 | 尚未形成一键流程 | 源码、系统镜像、模型、标定与本机凭据需要分别处理 |

## 获取源码

```bash
git clone --recurse-submodules git@github.com:shenjin73/microduck-build.git
cd microduck-build
git submodule status
```

已有仓库需要同步父仓库选定的子模块版本时：

```bash
git pull --ff-only
git submodule update --init --recursive
```

不要默认执行 `git submodule update --remote`：父仓库的 gitlink 才是整机选定的版本。开发前请阅读 [`docs/repository-layout.md`](docs/repository-layout.md)。

克隆得到的是父仓库和 `microduck-replica` 子模块。`reference/` 下其他上游或社区仓库是本地参考资料，并不都随本仓库自动分发；训练所需的额外 checkout 和模型应按对应文档单独准备。

## 仓库结构

```text
microduck-build/
├── docs/                         决策、电源、台架和仓库管理文档
├── working-docs/                 装配、采购、语音、Agent 与实机记录
├── reference/
│   ├── microduck-replica/        受版本管理的增强版 Replica 子模块
│   └── ...                       其他本地参考仓库，不统一随父仓库发布
├── tools/                        舵机、音频、手柄和维护工具
├── training/                     训练说明、实验总结与已发布的模型文件
├── 3D-print/                     机械与打印工作文件
├── downloads/                    本机镜像和大型下载文件，不作为源码依赖
├── local/                        本机文件与凭据，不上传 GitHub
└── ROADMAP.md                    早期技术路线与判据；不是实时进度表
```

## 文档入口

| 主题 | 文档 |
|---|---|
| Agent 功能、安全边界与验收 | [`working-docs/duck-agent-functional-spec.md`](working-docs/duck-agent-functional-spec.md) |
| 轻量 Agent harness 可行性研究 | [`working-docs/duck-agent-harness-feasibility.md`](working-docs/duck-agent-harness-feasibility.md) |
| 电池、HAT、舵机与针脚连接 | [`docs/power-connection-logic.md`](docs/power-connection-logic.md) |
| 整机装配和首次上电 | [`working-docs/assembly-bringup-2026-10-12.md`](working-docs/assembly-bringup-2026-10-12.md) |
| Radxa Zero 3W 系统启动与排障 | [`working-docs/zero3w-bringup-log.md`](working-docs/zero3w-bringup-log.md) |
| 舵机台架辨识 | [`docs/actuator-identification.md`](docs/actuator-identification.md) |
| 训练操作 | [`training/START-TRAINING.md`](training/START-TRAINING.md) |
| 训练实验与失败记录 | [`training/microduck-training-summary-2026-10-26.md`](training/microduck-training-summary-2026-10-26.md) |
| 硬件选型理由与置信度 | [`docs/decisions.md`](docs/decisions.md) |
| 父仓库与子模块开发流程 | [`docs/repository-layout.md`](docs/repository-layout.md) |
| 原始技术路线 | [`ROADMAP.md`](ROADMAP.md) |

## 测试与实机验证

Agent 和语音核心测试在子模块中运行：

```bash
cd reference/microduck-replica/software/duck-echo
python3 -m unittest \
  test_analyzer_tools test_analyzerd test_assistantd \
  test_deepseek_session test_self_status
```

这些测试覆盖工具白名单、编号识别、否定指令、音量与 Wi-Fi 查询、维护接管、动作恢复和语音路由。当前相关测试通过。

注意：

- 不要把测试进程运行正常当成舵机真实动作成功；动作需要位置、扭矩和交还状态回读。
- 不要把 macOS 上直接运行全部测试的结果当成 Linux/鸭子硬件验收。部分测试需要 Linux、ALSA、systemd 或受控的本机状态。
- 不要在实机上并行运行多个会访问 `/dev/ttyS2` 的调试程序。
- 新模型必须先在仿真和受控环境中验证，不能因训练曲线或单次仿真成功就直接上真机。

## 部署与可恢复性

当前 GitHub 可以恢复**已提交的源码版本**，但不等同于一份完整整机镜像或一键部署包。恢复实际鸭子还涉及：

- 基础系统镜像与 Python/系统依赖；
- `robotd`、`padd` 等控制程序及策略模型；
- 舵机标定、IMU 方向和服务配置；
- systemd 服务安装与启用；
- DeepSeek API Key、Wi-Fi 密码等本机凭据。

凭据和本机敏感配置不得写入公开仓库。`local/` 只用于本机保存，文档和日志中只保留配置位置与方法，不记录密码或 Token。

## 安全须知

- 本项目使用 2S 电池，HAT 的 J13/J14 Pin 2 是 `+BATT`，**不是 5V 风扇接口**。
- 按当前 Zero 3W 装配约束，USB-C 供电与 HAT 电池回供不要同时使用。
- 舵机动作可能夹伤或使整机失去平衡；首次动作应小幅度、有人看护，并保留物理断电手段。
- Agent 的舵机测试仅在策略停止、15 颗舵机全部卸力且总线空闲时允许执行。
- 软件急停和维护状态不能替代物理断电。

详细针序和供电边界以 [`docs/power-connection-logic.md`](docs/power-connection-logic.md) 为准，不要只凭接口外观或线色猜测。

## 修改与提交

- 整机文档、工具和机械内容提交到 `microduck-build`。
- Replica 与语音源码先在 `reference/microduck-replica/` 的子模块仓库提交并推送，再回到父仓库更新 gitlink。
- 不要提交本机凭据、临时音频、测试输出、`.DS_Store` 或无关的大型文件。
- 不要把未验证的实机结果写成“已完成”；明确区分单元测试、真实 API、真实语音和实机动作。

## 参考项目

- [Pollen Robotics Microduck](https://github.com/pollen-robotics/microduck)
- [fanhao375/microduck-replica](https://github.com/fanhao375/microduck-replica)
- [Pollen RPI Robot HAT](https://github.com/pollen-robotics/elec_RPI_Robot_HAT)

各上游和子模块的许可证、硬件版本与适用范围以各自仓库为准。
