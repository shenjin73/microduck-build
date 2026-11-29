# PS5 DualSense 蓝牙麦克风接入调研

> 日期：2026-11-30
> 状态：调研归档，尚未在鸭子上验证

## 1. 目标

使用 Sony PS5 DualSense 手柄的内置麦克风，通过蓝牙把语音传给鸭子，再接入现有本地命令或 DeepSeek ASR/LLM/TTS。

蓝牙手柄配对成功只代表按键、摇杆等 HID 输入可用，不代表内置麦克风自动出现在 ALSA 中。DualSense 蓝牙音频使用独立的 HID/Opus 协议，需要专门实现或桥接硬件。

## 2. 可参考项目

### 2.1 LinuxAudio4Dualsense5：优先做纯软件原型

项目：<https://github.com/GeorgLegato/LinuxAudio4Dualsense5>

已实现：

- 蓝牙连接 DualSense；
- 从 HID `0x31` 报告中提取 `0xD4` 麦克风音频；
- 解码 Opus、48 kHz、单声道、10 ms 帧；
- 通过 PipeWire 暴露 `DualSense BT Mic`；
- 不依赖新内核，旧内核也可使用用户态实现。

对鸭子的限制：

- 预编译包为 x86_64，Radxa ARM64 需要从源码构建；
- 当前鸭子以 ALSA 为主，需确认 PipeWire、libopus 和 hidraw 权限；
- 开启麦克风双工后，音频与手柄输入共用报告，项目明确警告可能出现摇杆幻影输入；
- 验证期间必须固定 Xbox 为运动控制手柄，不能让 `padd` 或 R3 桥接自动接管 DualSense 输入。

可选接入方式：

1. 用 PipeWire 暴露 DualSense 录音源，再接入现有语音管线；
2. 只复用 HID/Opus 解码部分，直接输出 PCM 给 duck-echo，避免完整 PipeWire 依赖。

### 2.2 DS5Dongle-OLED-Edition：稳定的硬件桥接备选

项目：<https://github.com/MarcelineVPQ/DS5Dongle-OLED-Edition>

链路：

```text
PS5 手柄 → 蓝牙 Opus → Raspberry Pi Pico 2 W → USB 标准麦克风 → 鸭子
```

优点：

- 不依赖鸭子的特殊蓝牙音频驱动；
- 主机看到标准 USB 录音设备；
- 支持丢帧隐藏、音量控制和诊断；
- 比用户态协议原型更容易稳定运行。

限制：

- 需要额外 Pico 2 W、USB 接口和供电；
- OLED 不是必需件；
- 仍需避免主机把手柄桥接设备误用作运动控制输入。

### 2.3 vds：功能完整但侵入性较大

项目：<https://github.com/hurryman2212/vds>

支持虚拟 USB DualSense 和蓝牙麦克风，但需要：

- 自定义 `vds_hcd.ko` 内核模块；
- DKMS、匹配的内核头文件、C++20 和用户态 `vdsd`；
- 当前还需要禁用 BlueZ input 插件，可能影响其他蓝牙手柄、键盘和鼠标。

鸭子依赖蓝牙手柄，不优先采用该方案。

### 2.4 macOS dualsense-bridge：协议参考

项目：<https://github.com/tomarai85/dualsense-bridge>

证明主机可以直接解码 DualSense 蓝牙麦克风，不需要 Pico。但其输出使用 CoreAudio，不能直接在 Linux 上运行；可参考 HID/Opus 解码和启用协议，Linux PCM 输出需要另行实现。

## 3. 推荐验证顺序

1. 以 LinuxAudio4Dualsense5 为主要参考，在鸭子 ARM64 环境建立独立原型。
2. 只启用 DualSense 麦克风，不启用手柄扬声器。
3. 验证原始 PCM 的采样率、声道、音量、连续性和延迟。
4. 验证期间固定 Xbox 为运动手柄，防止 DualSense 幻影输入触发运动。
5. 原始录音稳定后再接 DeepSeek ASR 和本地命令路由。
6. 软件方案不稳定时，改用 Pico 2 W 硬件桥接。
7. 在 DualSense 方案验收前，保留 HAT 板载麦克风作为主链路。

## 4. 验收关注点

- 蓝牙断开、休眠和重连；
- 手柄电量消耗；
- 麦克风持续收音时的手柄幻影输入；
- ARM64 CPU 和内存开销；
- 语音延迟及丢帧；
- 与 Xbox padd、R3 桥接、robotd 控制环的共存；
- 项目许可证及源码分发义务。
