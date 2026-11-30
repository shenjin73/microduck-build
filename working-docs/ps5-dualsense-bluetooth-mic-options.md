# PS5 DualSense 蓝牙麦克风接入调研

> 日期：2026-11-30
> 状态：正式 DualSense 桥接、虚拟手柄、R3 与本地 stop 命令已实机验收；长期稳定性继续验证
> 目标：用 Sony PS5 DualSense 手柄连接鸭子，以手柄内置麦克风替代本体麦克风；最终希望同一只手柄同时承担运动控制、R3 语音触发和收音。

## 当前实施进度

已在 `reference/microduck-replica/software/duck-echo/dualsense_mic.py` 实现第一阶段独立原型：

- `list` 只枚举普通 DualSense `054C:0CE6` 的 hidraw；
- `probe-safe` 读取 feature `0x05` 和输入报告，不发送麦克风启用报告；
- `capture` 显式发送带 CRC 的 `0x32` 启用报告及 500 ms keepalive，筛选音频变体和 `0xD4`，通过 `libopus0` 解码并保存 48 kHz、16 bit、单声道 WAV；
- 不接管 `padd`、不转发手柄输入、不调用 robotd，不修改默认 HAT 采集和现有服务；
- 17 项离线测试覆盖 CRC、报告过滤、只读探测、keepalive、WAV、`padd` 安全拒绝和错误处理，已加入语音 CI 清单。

2026-11-30 实机结果：

- Radxa Zero 3W 为 Linux 6.1.115、BlueZ 5.82，已有 `libopus.so.0`；ARM64 上 17 项测试通过。
- 内核未启用 `CONFIG_HID_PLAYSTATION`，但通用 HID 在正确绑定后可提供 `/dev/hidraw0`。
- 首次配对反复出现 `Paired: yes`、`Bonded: no`，BlueZ 日志为 `Rejected connection from !bonded device`。原因是适配器 pairable 状态自动超时，得到一次性链接密钥；在配对前立即执行 `bluetoothctl pairable on` 后，状态变为 `Bonded: yes` 并出现 hidraw。
- 只读探测收到 2090 个扩展 `0x31` 报告。启用后录音 14.99 秒，1499 帧、0 解码错误，peak 6543、RMS 594。
- 使用鸭子现有 Vosk 模型离线识别该 WAV，得到“站起来、坐下来、往前走、停下来”，随后自由句识别不完整。
- 录音期间发现 `padd` 自动选择了 DualSense，已立即断开手柄。原型因此新增保护：`padd` 已选择 DualSense 或状态无法安全解析时拒绝启用麦克风。

真实 ARM64/Opus 采集和离线识别已经通过。上机命令和安全边界见 `reference/microduck-replica/software/duck-echo/README.md` 的 DualSense 章节。

正式接入验收（2026-11-30）：

- `dualsense_bridge.py` 过滤音频报告并创建 `Microduck DualSense Filtered` 虚拟手柄，普通按钮和摇杆映射到现有 Xbox 兼容事件。
- 实时 socket 录音 12.01 秒，桥接发送 1202 帧、0 溢出；Vosk 识别“站起来、坐下来、往前走、停下来”，最低词置信度约 0.82。
- 独立端到端实例中，R3 开启监听，PS5 麦克风识别 `stop`，原有动作接口返回 `accepted=true`。
- 实机旧版 `padd 0.15.1` 不会按新虚拟节点名称切换，因此 udev 规则隐藏物理 DualSense event 节点，只保留 hidraw。R3 由独立 `r3-voice-bridge.service` 按名称监听虚拟手柄。
- `continuous_audio.py` 增加 `unix:` PCM socket 采集；正式 drop-in 将 `ECHO_CAPTURE` 指向 `/run/dualsense-mic/pcm.sock`。
- 官方受保护的 `duck_echo.py` 已恢复且 root 所有，`voice-guard.py` 返回 0，没有关闭或绕过兼容性保护。
- 正式常驻服务 `dualsense-bridge`、`padd`、`duck-echo`、`microduck-assistant`、`r3-voice-bridge`、`robotd` 全部 active；最后一次“停下来”返回 `accepted=true`、`stopped=true`。

## 1. 结论与推荐路线

方案可行，但不能只完成蓝牙配对后修改 `ECHO_CAPTURE`。DualSense 蓝牙麦克风不是标准蓝牙音频设备，需要用户态程序从 HID 报告中提取并解码 Opus 音频。

推荐分两步实施：

1. **第一阶段：PS5 只提供麦克风，Xbox 继续控制运动。** 先验证 ARM64 编译、HID/Opus 解码、原始录音和语音识别，不让未过滤的 DualSense 输入影响机器人。
2. **第二阶段：PS5 同时取代 Xbox。** 增加 HID 输入过滤和虚拟手柄，`padd` 与 R3 只读取过滤后的设备，验证无假摇杆输入后再开放运动控制。

纯软件方案不稳定时，使用 Raspberry Pi Pico 2 W 将 DualSense 蓝牙音频桥接成标准 USB 麦克风。验收完成前保留本体麦克风配置和 Xbox，确保可以回退。

## 2. 鸭子现有链路与约束

### 2.1 手柄

- 普通 DualSense 按键和摇杆由 Linux `hid-playstation` 驱动支持；该驱动自 Linux 5.12 起进入主线。
- Studio 已能识别 PlayStation 类手柄：`software/studio/studio/pad.py` 中的 `gamepad_evidence()` 和 `pad_kind()` 包含 DualSense/PlayStation 规则。
- `duck-echo` 通过 `/run/padd/mapping-state.json` 跟随 `padd` 的实际 evdev 设备和 R3/Select 映射，见 `software/duck-echo/pad_mapping.py`。
- 因此，若未来使用过滤后的虚拟手柄，应让 `padd` 明确选择虚拟设备，现有 R3 链路可以继续跟随 `padd`，不必再维护第二套按键选择逻辑。

### 2.2 麦克风与语音

- 当前服务默认从 HAT 采集：`ECHO_CAPTURE=plughw:CARD=aic3104,DEV=0`。
- `software/duck-echo/continuous_audio.py:445` 固定通过 `arecord` 读取 **48 kHz、S16_LE、双声道 PCM**。
- 本地 Vosk 命令、DeepSeek ASR/LLM/TTS 路由已经位于同一语音管线中。替换麦克风不应改变命令路由、动作白名单和播放抑制逻辑。
- HAT 扬声器及 `microduck-assistant` 播放链路保持不变，只替换采集源。
- 原型可通过 PipeWire + `pipewire-alsa` 让现有 `arecord` 读取 DualSense；长期建议由桥接程序直接向 `duck-echo` 提供匹配格式的 PCM，避免在 headless Zero 3W 上长期运行完整桌面音频栈。

## 3. DualSense 蓝牙音频协议事实

### 3.1 普通手柄与麦克风是两种能力

蓝牙配对成功只代表 HID 按键、摇杆等功能可用，不代表 `arecord -l` 会出现麦克风。Linux 内核文档中“BT audio is not supported”指内核驱动未实现蓝牙音频，并非手柄硬件不能发送音频。

DualSense 蓝牙麦克风：

- 不使用 A2DP、HFP 或 SCO；
- 音频藏在 Bluetooth Classic HID 的 `0x31` 输入报告中；
- Opus 解码后为 **48 kHz、单声道、每帧 480 samples / 10 ms**；
- LinuxAudio4Dualsense5 以报告开头的 Opus TOC `0xD4` 识别麦克风帧；
- macOS dualsense-bridge 还记录了音频变体在 `buf[1]` 的标志位。鸭子实现时应结合报告长度、标志位和 `0xD4` 验证，不在实机核对前只依赖单字节猜测。

### 3.2 启用麦克风

两个参考实现提供了可交叉验证的协议：

- LinuxAudio4Dualsense5 在持续发送的 `0x36` 音频报告中使用配置掩码 `0xFF` 开启麦克风，`0xFE` 关闭；麦克风音量及静音状态位于状态快照中。
- macOS dualsense-bridge 使用独立 `0x32` 输出报告启用麦克风，包含 `0xFF/0xFE` 掩码和 CRC-32；CRC seed 为 `0xA2`。为避免 macOS HID 写阻塞，它使用独立写线程并限制为 500 ms keepalive。

鸭子的只读麦克风原型应优先验证独立 `0x32` 启用方式，避免为了收音持续发送扬声器和震动数据；若该方式在 Linux/目标手柄固件上不稳定，再参考 LinuxAudio4Dualsense5 使用静默 `0x36` 流。两种路径都必须先保存日志和原始 PCM，不能把“进程运行”当成“麦克风有声音”。

### 3.3 最大安全风险：假摇杆输入

开启麦克风后，音频报告与普通手柄状态共用 `0x31` 报告 ID。Linux 内核和现有 evdev 链路可能把 Opus 字节误读成摇杆满偏，产生 phantom input，进而导致鸭子自行运动。

因此：

- 不能只屏蔽 Studio 页面或忽略某个按钮；必须在输入进入 `padd` 前过滤。
- 第一阶段固定 Xbox 为运动手柄，不让 `padd` 自动接管 DualSense。
- 第二阶段物理 DualSense 的原始 evdev 不得再直接交给 `padd`。
- 桥接只转发已确认的普通手柄报告，音频报告进入 Opus 解码器；未知或异常报告保守丢弃。
- 桥接退出时虚拟手柄应消失，沿用现有断连保护。实机验证期间仍需保留独立停止手段。

## 4. 可参考方案

### 4.1 LinuxAudio4Dualsense5：纯软件首选参考

项目：<https://github.com/GeorgLegato/LinuxAudio4Dualsense5>

已实现：

- 从 `/dev/hidraw` 读取 `0x31` 报告并筛选 `0xD4` 麦克风帧；
- 使用 libopus 解码 48 kHz 单声道音频；
- 通过 PipeWire 暴露 `DualSense BT Mic`；
- 不依赖新内核，旧内核也可使用用户态实现。

源码情况：

- 核心为 C，构建依赖 `libpipewire-0.3-dev`、`libopus-dev`、`zlib1g-dev`、gcc 和 make；
- 预编译包为 x86_64，Radxa ARM64 必须从源码构建；
- 原项目同时包含扬声器、震动、网页 UI 和音频分析，鸭子应裁成只读麦克风守护进程，而不是整套安装；
- 当前麦克风实现使用约 100 ms 预缓冲和 1 秒环形缓冲区；掉帧时输出静音，不等同于 Pico 方案的 Opus PLC 丢帧隐藏；
- 项目明确警告麦克风双工会污染普通手柄输入；
- 当前支持普通 DualSense `054C:0CE6`，不支持 DualSense Edge `054C:0DF2`，第三方克隆也不适用。

许可证为 AGPL-3.0。若复制或修改其源码，需保留版权、许可证和对应源码提供义务。

### 4.2 macOS dualsense-bridge：协议与按住说话参考

项目：<https://github.com/tomarai85/dualsense-bridge>
协议文档：<https://github.com/tomarai85/dualsense-bridge/blob/main/docs/MIC-RESEARCH.md>

价值：

- 证明主机无需 Pico 即可直接解码 DualSense 蓝牙麦克风；
- 记录独立 `0x32` 启用报告、CRC、独立写线程和 500 ms keepalive；
- 已采用手柄按键触发按住说话，音频只在需要时交给语音识别。

限制：输出使用 CoreAudio，不能直接作为 Linux 服务运行；只复用协议和状态机思路。许可证为 GPL-3.0。

### 4.3 DS5Dongle-OLED-Edition：硬件桥接退路

项目：<https://github.com/MarcelineVPQ/DS5Dongle-OLED-Edition>

链路：

```text
PS5 手柄 → 蓝牙 HID/Opus → Raspberry Pi Pico 2 W → 标准 USB 麦克风 → 鸭子
```

优点：

- 鸭子看到标准 USB 录音设备，不需要特殊蓝牙音频驱动；
- 支持约 30 ms jitter buffer 和 Opus PLC 丢帧隐藏；
- 提供麦克风诊断、音量控制、 mute 状态和连接诊断；
- 可同时提供标准 DualSense USB 手柄功能。

限制：

- 需要额外 Pico 2 W、USB Host 接口和供电，OLED 不是必需件；
- 持续开启麦克风会明显增加手柄耗电；
- USB 3.0 干扰可能影响 2.4 GHz 蓝牙，布线和接口需要实测；
- 仍需明确 `padd` 选择哪只手柄，避免多手柄误接管。

### 4.4 vds：不推荐用于鸭子

项目：<https://github.com/hurryman2212/vds>

支持虚拟 USB DualSense 和蓝牙麦克风，但需要自定义 `vds_hcd.ko`、DKMS、匹配的内核头文件、C++20 和用户态 `vdsd`，并涉及 BlueZ input 插件调整。鸭子依赖蓝牙手柄且系统以稳定运行为主，不优先采用侵入性方案。

### 4.5 USB-C 有线：低风险的音频基线

DualSense 通过 USB-C 连接时会暴露标准 USB Audio Class 设备。若鸭子有可用的 USB Host/Hub，可先以有线方式验证：

- 手柄麦克风音质是否确实优于本体麦克风；
- 当前 VAD、Vosk 和 DeepSeek ASR 对该音源的识别率；
- 手柄控制与麦克风能否同时工作。

需先检查实际 ALSA 声道和采样参数，不能假定它与 HAT 的双声道布局完全相同。有线结果只能证明音源和语音链路可用，不能代替蓝牙 HID/Opus 验证。

## 5. 推荐架构

### 5.1 第一阶段：安全的麦克风原型

```text
Xbox → 现有 padd / R3 → robotd

DualSense 蓝牙 HID
  → mic-bridge（只处理麦克风）
  → Opus 解码
  → 48 kHz PCM
  → PipeWire/ALSA 适配（原型）或 PCM 接口（长期）
  → duck-echo
  → 本地命令 / DeepSeek 问答

HAT → 只负责扬声器播放
```

此阶段不让 DualSense 控制运动，先独立验证音频。

### 5.2 第二阶段：同一 PS5 同时负责控制和收音

```text
DualSense 蓝牙 HID 0x31
        │
        ▼
dualsense-bridge：统一管理 hidraw、写入和状态
        │
        ├─ 音频报告 → Opus 解码 → PCM → duck-echo
        │
        └─ 普通手柄报告 → 过滤/校验 → uinput 虚拟手柄 → padd / R3
```

采用单个桥接守护进程，避免两个程序分别写 HID、处理重连或争夺状态。物理 DualSense 和虚拟手柄不能同时进入 `padd` 的自动选择范围。

## 6. 按住说话策略

第一版继续由 `duck-echo` 实现“R3 按住收音、松开识别”，不要在每次按键时重新启动手柄蓝牙音频流：

- 音频流保持连接，桥接只在按住期间向语音管线转发 PCM；
- 松开后保留现有端点检测和取消逻辑；
- 避免音频流启动延迟吞掉句首；
- 即使手柄在松开后仍发送音频，桥接也必须继续丢弃音频报告，防止假摇杆输入；
- 后续再验证关闭硬件音频流能否可靠降低耗电，不把软件静音当成硬件已停止采集。

## 7. 实施顺序

1. **实机盘点**：确认内核、`hid-playstation`、BlueZ、hidraw 权限、ARM64 编译器、libopus、PipeWire 和可用 USB 接口。
2. **配对验证**：使用普通 DualSense，Create + PS 配对；检查 evdev、hidraw、按键和摇杆。保留 Xbox 为运动手柄。
3. **可选有线基线**：通过 USB-C 录音，先比较本体与 DualSense 麦克风的音质和识别率。
4. **最小麦克风原型**：提取 HID 读取、启用、CRC 和 Opus 解码，删除扬声器、震动和网页服务；先保存原始 PCM，不接运动命令。
5. **接入 duck-echo**：原型使用 PipeWire/ALSA，稳定后评估直接 PCM 接口；保持现有播放抑制、命令路由和安全取消。
6. **输入过滤桥**：增加普通 HID 报告到 uinput 虚拟手柄的转发，`padd` 和 R3 只读取虚拟设备。
7. **开放运动验证**：先静置确认零假输入，再验证站立、行走和行走中“停下来”。
8. **长期稳定性**：验证休眠、断连、重连、耗电、丢帧和资源占用；不达标时改用 Pico 2 W。

## 8. 验收标准

### 8.1 音频与识别

- 保存并试听原始录音，确认不是静音、恒定直流或严重削波；
- 检查 10 ms 帧的连续性、丢包、延迟、重连后的首段音频；
- 用相同语句、相同环境分别测试本体和 DualSense 麦克风，记录一次识别成功率，而不只凭主观音质判断；
- 本地“停/坐/站”和云端问答均走原有路由，播放回答时不自听。

### 8.2 运动安全

- 麦克风开启、摇杆静置时，原始设备可以出现内核误读，但过滤后的虚拟手柄必须长期保持零假输入；
- 桥接崩溃、蓝牙断开或报告异常时不得产生新运动命令；
- 行走中说“停下来”必须可靠；过滤链未验收前不得用 DualSense 替代 Xbox 做运动测试；
- 本地停止、Select、卸力和现有 deadman 保护不受云端或音频桥影响。

### 8.3 系统资源与维护

- 测量 Zero 3W 上的 CPU、内存和 Opus 解码实时性，不根据桌面 Linux 表现推断 ARM64 实机性能；
- 检查 `robotd` 控制环、`padd`、`duck-echo` 和问答服务无掉拍或资源争抢；
- 测试休眠、手工断连、低电量和反复重连；
- 保留第三方许可证、修改说明和回退配置。

## 9. 当前未验证事项

- 尚未读取目标 DualSense 的固件版本；当前只确认了型号 `054C:0CE6` 和真实 HID/Opus 数据。
- 独立 `0x32` 启用方式和多次短时采集已通过，长时间 keepalive、休眠、断电重连和开机自启尚未验证。
- 过滤后的 uinput 虚拟手柄及 R3 已通过，但“站/坐/走/停”等全部动作、摇杆长测和行走中停止尚未逐项验收。
- 当前麦克风保持开启以增加链路稳定性，耗电较高；按 R3 启停硬件音频流尚未实现。
- 尚无充分证据证明识别不稳定一定来自本体麦克风噪声；需通过相同语句的实时 A/B 测试判断。
- 新 udev 与常驻配置尚未打包进正式软件更新；后续升级是否保留这些 drop-in 和规则需要单独验证。

## 10. 参考资料

- LinuxAudio4Dualsense5：<https://github.com/GeorgLegato/LinuxAudio4Dualsense5>
- macOS dualsense-bridge：<https://github.com/tomarai85/dualsense-bridge>
- DualSense 麦克风协议记录：<https://github.com/tomarai85/dualsense-bridge/blob/main/docs/MIC-RESEARCH.md>
- DS5Dongle-OLED-Edition：<https://github.com/MarcelineVPQ/DS5Dongle-OLED-Edition>
- vds：<https://github.com/hurryman2212/vds>
- Linux `hid-playstation` 源码：<https://github.com/torvalds/linux/blob/master/drivers/hid/hid-playstation.c>
