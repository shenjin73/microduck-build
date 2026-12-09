# Microduck 声纹识别完整方案（Radxa Zero 3W 2GB）

日期：2026-09-29  
状态：**设计方案，尚未实施**  
目标硬件：Radxa Zero 3W（RK3566、2GB RAM、Armbian Vendor 6.1）

## 0. 结论

第一版采用：

```text
USB/I2S 麦克风
  → ALSA 16 kHz 单声道采集
  → Silero VAD（sherpa-onnx）
  → 语音质量门控
  → 3D-Speaker CAM++ 中文声纹模型（ONNX）
  → L2 归一化 embedding
  → 与本地主人模板做 cosine similarity
  → owner / other / uncertain
  → Unix Domain Socket 发布给 robotd/brain
```

部署原则：

1. **不用 PyTorch 常驻**，避免 SpeechBrain/pyannote 在 2GB 板上占用过大。
2. 使用 `sherpa-onnx` 的 ARM64 C/C++ API；Python只用于前期验证和离线分析。
3. 第一版走 RK3566 CPU，不使用 NPU；声纹只在收集到有效语音后偶发推理，优先把 NPU 留给摄像头。
4. 声纹只做身份门控，不进入 50 Hz 电机控制回路，不直接触发危险动作。
5. 声纹识别失败、超时或服务退出时，机器人保持原行为；不能阻塞 `robotd`。
6. 声纹属于敏感生物特征，只在本地保存 embedding，默认不保存原始录音。

---

## 1. 范围

### 1.1 第一阶段要实现

回答一个窄问题：

> 当前这一段有效语音是否来自已注册的主人？

输出三态结果：

```text
owner       高置信匹配主人
other       高置信不是主人
uncertain   音质不足或分数处于灰区
```

### 1.2 暂不实现

第一版不做：

- 开放集多人身份数据库；
- 在嘈杂多人同时说话时做 speaker diarization；
- 云端声纹服务；
- 声纹直接授权开门、支付或高风险动作；
- 用声音定位人物；
- 将整个 SpeechBrain/PyTorch 栈部署到板上；
- 第一版就把模型转换为 RKNN；
- 把音频推理塞进 50 Hz `robotd` 控制循环。

### 1.3 后续可选范围

声纹验证通过后，可继续增加：

1. 唤醒词；
2. 固定中文指令；
3. 小型离线 ASR；
4. 双麦/四麦声源方向 DOA；
5. 声音方向与摄像头 person track 的多模态一致性；
6. 随机挑战词和回放攻击检测。

---

## 2. 为什么选择 sherpa-onnx + CAM++

### 2.1 不选完整 SpeechBrain

SpeechBrain 的 ECAPA-TDNN 适合在 Mac/PC 上验证效果，但正式部署依赖 PyTorch。在 2GB Zero 3W 上同时运行机器人控制、媒体服务和视觉任务时，存在：

- Python/PyTorch启动慢；
- RSS和动态库占用较大；
- ARM环境依赖复杂；
- 内存余量不足；
- 容易影响控制回路实时性。

因此可以把 SpeechBrain作为离线对照，但不作为板端生产运行时。

### 2.2 不选 pyannote

pyannote更适合多人会议的说话人分离和 diarization，计算量和系统复杂度明显超过“是不是主人”的需求。

### 2.3 推荐模型

首选 sherpa-onnx 支持的中文16 kHz 3D-Speaker CAM++ 模型，例如其发布列表中的中文 CAM++ speaker-verification 模型。落地时必须：

- 固定准确的模型文件名和下载版本；
- 记录模型来源URL；
- 记录SHA-256；
- 不使用会静默移动的 `latest`；
- 确认模型许可；
- 在本项目数据上评估后才决定最终模型。

备选对照：

- WeSpeaker CAM++/ECAPA ONNX；
- SpeechBrain ECAPA-TDNN（仅开发机基线）；
- 另一款3D-Speaker轻量中文模型。

最终选择依据不是公开榜单，而是 Microduck 麦克风、房间噪声、舵机噪声下的 FAR/FRR 和板端延迟。

---

## 3. 硬件方案

### 3.1 第一版麦克风

优先使用一个免驱 USB 麦克风或 USB 声卡：

- Linux ALSA 可直接识别；
- 16 kHz、16-bit、单声道；
- 无需第一版就处理复杂 I2S 驱动；
- 麦克风与扬声器尽量分开安装；
- 机械上增加减振，避免舵机振动直接传入麦克风。

通过后再决定是否换成 I2S 数字麦克风。

### 3.2 麦克风安装位置

建议：

- 离舵机、电源电感和风道尽量远；
- 不装在封闭共振腔内；
- 避免正对扬声器；
- 保留防风棉；
- 安装后重新采集阈值数据，不能沿用裸板测试阈值。

### 3.3 是否需要麦克风阵列

第一版不需要。只有在需要以下能力时升级到2～4麦阵列：

- 声源方向估计；
- 波束成形；
- 远场拾音；
- 判断声音是否来自摄像头中的那个人。

### 3.4 扬声器回声

Microduck viewer已有合成叫声，但真实机器人若增加扬声器，必须避免自己的声音触发VAD或声纹流程。

P0简单策略：

```text
开始播放 → audio_service进入playback_suppressed
播放结束 → 等待300 ms → 恢复识别
```

P1再加入带播放参考信号的 AEC。没有参考信号的普通降噪不能可靠消除自身扬声器回声。

---

## 4. 软件架构

### 4.1 进程边界

```text
┌─────────────────────────────────────────────────────┐
│ audio-agent（独立systemd服务）                       │
│                                                     │
│ ALSA capture                                        │
│   → ring buffer                                     │
│   → VAD                                             │
│   → segmenter                                       │
│   → quality gate                                    │
│   → speaker embedding                               │
│   → verifier                                        │
│   → event publisher                                 │
└───────────────────────┬─────────────────────────────┘
                        │ Unix Domain Socket
                        ▼
┌─────────────────────────────────────────────────────┐
│ robotd / high-level brain                           │
│ 只读取最近身份事件，不加载音频模型、不等待推理        │
└─────────────────────────────────────────────────────┘
```

必须保证：

- `audio-agent`崩溃不影响`robotd`；
- `robotd`没有收到新事件时按“未认证”处理；
- 音频服务不直接访问舵机总线；
- 不允许任何网络请求进入实时控制路径。

### 4.2 建议目录

实现时建议新增独立目录，不直接混进上游reference checkout：

```text
microduck-build/
├── audio/
│   ├── CMakeLists.txt
│   ├── src/
│   │   ├── main.cc
│   │   ├── alsa_capture.cc
│   │   ├── vad.cc
│   │   ├── quality.cc
│   │   ├── embedder.cc
│   │   ├── verifier.cc
│   │   └── event_server.cc
│   ├── include/
│   ├── config/
│   │   └── audio-agent.toml.example
│   ├── systemd/
│   │   └── microduck-audio.service
│   ├── scripts/
│   │   ├── enroll-owner.py
│   │   ├── calibrate-threshold.py
│   │   ├── evaluate-replay.py
│   │   └── board-benchmark.sh
│   └── tests/
├── models/audio/              # gitignore，模型按manifest下载
│   └── manifest.json
├── private/voiceprints/       # gitignore，0700
└── working-docs/
    └── speaker-verification-plan.md
```

### 4.3 IPC输出

建议使用 Unix Domain Socket：

```text
/run/microduck/audio.sock
```

消息使用一行一个JSON：

```json
{
  "version": 1,
  "timestamp_monotonic_ms": 12345678,
  "speech": true,
  "speaker": "owner",
  "decision": "accept",
  "similarity": 0.81,
  "quality": 0.88,
  "speech_ms": 2360,
  "model": "pinned-model-id",
  "template_version": 3
}
```

约定：

- `speaker`只暴露逻辑角色，不暴露真实姓名；
- 事件超过2秒即过期；
- `uncertain`不得当作`owner`；
- socket不可用时默认为未认证；
- 日志不得写原始PCM。

---

## 5. 音频流水线

### 5.1 采集格式

统一格式：

```text
sample rate: 16000 Hz
channels: 1
sample format: signed 16-bit PCM
frame: 20 ms（320 samples）
```

使用单调时钟记录采集时间，身份事件不要使用可跳变的wall clock决定有效期。

### 5.2 环形缓冲

保存最近5～10秒PCM：

- VAD开始时保留约200 ms pre-roll，避免切掉首音节；
- VAD结束后保留约300～500 ms hangover；
- 最短有效语音建议1.5秒；
- 单段目标2～4秒；
- 最长建议8秒，超过则分段。

### 5.3 VAD

采用 sherpa-onnx 的 Silero VAD。VAD只负责“这里有没有人声”，不负责判断是谁。

需要根据真机噪声标定：

- 静止；
- 站立策略运行；
- 行走；
- 舵机高负载；
- 风扇/电源噪声；
- 自身扬声器播放。

VAD参数必须以配置文件保存并版本化。

### 5.4 质量门控

在运行声纹模型前先由普通代码拒绝明显无效片段：

- 有效语音不足；
- 削波严重；
- RMS过低；
- 信噪比过低；
- 大部分是机器人自身播放；
- VAD片段过碎；
- 多人重叠明显（第一版无法可靠处理）。

输出质量分只是本地规则，不要把它和声纹相似度混成一个不可解释分数。

### 5.5 Embedding

每段有效语音生成固定长度embedding：

```python
embedding = model(audio_16k)
embedding = embedding / norm(embedding)
```

注册模板同样L2归一化。所有比较必须使用同一：

- 模型文件；
- 音频预处理；
- 采样率；
- embedding归一化方式；
- 模板聚合方式。

模型或预处理版本变化后，旧模板必须失效并重新注册。

### 5.6 相似度与三态决策

使用 cosine similarity：

```python
similarity = dot(normalized_embedding, owner_template)

if similarity >= accept_threshold:
    decision = "owner"
elif similarity <= reject_threshold:
    decision = "other"
else:
    decision = "uncertain"
```

严禁直接复制网上的0.6、0.7或0.8作为生产阈值。阈值由本机数据决定。

---

## 6. 主人注册流程

### 6.1 注册数据

主人录制：

- 8～12段；
- 每段3～8秒；
- 总有效语音30～60秒；
- 使用不同句子；
- 正面、侧面和稍远距离；
- 安静环境和普通室内噪声；
- 至少分两次会话录制，避免只学到单次麦克风状态。

### 6.2 注册质量检查

每段必须通过：

- VAD有效语音时长；
- 削波检查；
- RMS/SNR检查；
- embedding有限值检查；
- 与其他注册段的一致性检查。

如果某段与其余主人样本相似度异常低，应提示重录，而不是直接纳入平均模板。

### 6.3 模板生成

```python
valid = [l2_normalize(embed(x)) for x in enrollment_segments]
centroid = l2_normalize(mean(valid))
```

建议同时保留：

- 一个centroid模板；
- 3～5个代表性session模板。

验证时可以比较centroid与多个session模板，避免一次感冒或麦克风位置变化导致整体拒绝。但组合规则必须在测试集上固定，不能上线后随意调整。

### 6.4 本地存储

建议：

```text
/var/lib/microduck/voiceprints/owner.bin
/var/lib/microduck/voiceprints/metadata.json
```

权限：

```text
目录 0700
文件 0600
owner: microduck-audio
```

`metadata.json`至少记录：

```json
{
  "schema_version": 1,
  "model_id": "pinned-model-id",
  "model_sha256": "...",
  "preprocess_version": "audio16k-v1",
  "embedding_dim": 192,
  "created_at": "...",
  "template_version": 1
}
```

原始录音默认在模板生成后删除。如果为了评估保留，必须明确告知用户、单独加密，并提供一键删除。

---

## 7. 阈值标定与测试集

### 7.1 数据要求

至少收集：

- 主人：不少于100段测试语音，不能与注册语音重复；
- 非主人：5～10人，每人不少于20段；
- 每类覆盖近场、1米、2米、轻噪声；
- 主人手机录音回放不少于30段；
- 机器人静止、站立、行走三种状态；
- 若使用扬声器，覆盖机器人自己发声的情况。

测试数据必须按“录制会话”拆分训练/标定/最终测试，不能把同一次录音切片后分到两边。

### 7.2 指标

必须报告：

- FAR：非主人被接受为主人的比例；
- FRR：主人被拒绝的比例；
- uncertain rate；
- replay FAR；
- ROC/DET曲线；
- EER仅作模型比较，不直接作为上线阈值；
- 不同距离、噪声和机器人动作状态下的分层结果；
- p50/p95推理延迟和峰值RSS。

### 7.3 第一阶段验收线

这是交互功能而非安全认证，建议事前门槛：

```text
正常室内、0.5～1.5米：FAR <= 1%
正常室内、0.5～1.5米：FRR <= 10%
uncertain有明确重试路径
主人注册样本与测试样本严格分会话
连续运行1小时无内存增长
```

如果做不到，功能只能作为提示，不能作为命令授权条件。

对于回放攻击，不应期待普通声纹模型天然可靠；挑战词功能上线前，回放数据单独报告，不与普通非主人FAR混合。

---

## 8. 与语音命令组合

声纹与语音识别是两个模块：

```text
声纹：谁在说？
ASR：说了什么？
```

推荐调用顺序：

```text
VAD发现语音
  → 声纹判断owner
  → owner才运行命令识别
  → 命令映射到白名单函数
  → 高层brain决定是否可执行
```

### 8.1 第一版命令

优先固定小词表：

```text
过来
停下
坐下
站起来
跟着我
回去
```

固定命令可用关键词识别或小词表ASR，比通用大模型省资源且更容易做拒识。

### 8.2 通用中文ASR

若需要自由句子，优先评估：

1. sherpa-onnx小型中文Zipformer；
2. Vosk small-cn；
3. Whisper tiny/int8仅作对照，不作为2GB板上的首选常驻服务。

ASR模型不能与声纹模型共享阈值或置信度语义。

### 8.3 控制权限

声纹通过也不代表命令一定执行：

```python
allowed = (
    speaker == "owner"
    and speaker_event_is_fresh
    and command in COMMAND_ALLOWLIST
    and robot_state_allows(command)
    and safety_supervisor_allows(command)
)
```

例如机器人正在跌倒恢复、电池过低或舵机过热时，即使主人发出“跑”，也应拒绝。

---

## 9. 回放攻击和安全边界

普通speaker embedding通常无法可靠区分：

- 主人现场说话；
- 手机播放主人录音；
- 高质量语音克隆。

因此：

### 9.1 低风险动作

声纹可用于：

- 跟随主人；
- 播放反馈音；
- 切换普通演示行为；
- 个性化称呼和偏好。

### 9.2 高风险动作

以下动作不能只依赖声纹：

- 解锁门锁；
- 支付；
- 删除数据；
- 修改系统权限；
- 远程控制其他设备；
- 执行可能伤人或损坏硬件的动作。

### 9.3 随机挑战词

需要更高保证时：

```text
机器人随机生成短语
  → 用户现场朗读
  → ASR检查文本一致
  → 声纹检查身份
  → 摄像头确认人物在场
  → 可选声源方向与人物方向一致
```

例如：

```text
“请说：蓝色小鸭七号”
```

挑战词必须随机且短时有效，不能固定成一句可提前录制的话。

---

## 10. 与摄像头融合

最终推荐的主人跟随确认：

```text
camera person track存在
AND speaker verification=owner
AND 音频事件新鲜
AND 可选：DOA方向≈person bearing
```

第一版单麦克风没有可靠DOA，可先做：

- 有且只有一个person track时，将owner身份短时绑定到该track；
- 多个人时不自动绑定，进入uncertain；
- 绑定设置较短TTL，人物丢失后立即失效。

不能因为场景里有主人脸就把任意声音归给主人，也不能因为识别出主人声音就假定摄像头里最近的人是主人。

---

## 11. Radxa Zero 3W部署设计

### 11.1 CPU与线程

建议：

- `robotd`保持最高实时优先级；
- `audio-agent`降低调度优先级；
- ONNX Runtime线程数先设1，测试后最多2；
- 不允许ONNX Runtime自动占满4核；
- 音频采集线程与embedding线程分离；
- embedding队列长度限制为1，旧片段可以丢弃，不能积压。

示意：

```text
capture thread      较高优先级，只采集和写ring buffer
VAD thread          低成本持续运行
embedding worker    普通优先级，单任务队列
robotd              独立进程，控制路径最高优先
```

### 11.2 内存目标

第一阶段预算：

```text
audio-agent RSS目标       <= 350 MB
峰值RSS                  <= 450 MB
模型和runtime启动后可用内存 >= 500 MB
不得发生持续swap-in/swap-out
```

可以启用zram作为故障缓冲，但不能把正常实时运行建立在swap上。

### 11.3 延迟目标

从VAD判定语音段结束开始：

```text
embedding + similarity p50 <= 300 ms（目标）
p95 <= 800 ms（验收上限）
端到端身份结果 p95 <= 1 s
```

如果CPU达不到，先尝试：

- 更小的speaker模型；
- 减少运行时线程和复制；
- C++替换Python；
- 预分配buffer；
- 量化ONNX模型。

只有以上措施仍不够，才进入RKNN评估。

### 11.4 温度目标

连续运行30分钟，覆盖视觉和行走服务：

```text
CPU温度建议 < 85°C
不得达到95°C热降频区
控制回路不得出现新增deadline miss
```

### 11.5 为什么第一版不用NPU

RK3566 NPU优先服务摄像头YOLO。声纹推理只在语音段结束后运行一次，CPU成本是间歇性的。将speaker模型转RKNN可能遇到：

- 算子支持问题；
- 动态长度输入问题；
- 前后处理仍在CPU；
- 模型转换和校准维护成本；
- 与视觉NPU任务争用。

NPU优化必须有CPU基准证明必要后再做。

---

## 12. systemd与故障恢复

服务示例目标：

```ini
[Unit]
Description=Microduck local speaker verification
After=sound.target

[Service]
User=microduck-audio
Group=audio
ExecStart=/usr/local/bin/microduck-audio --config /etc/microduck/audio-agent.toml
Restart=on-failure
RestartSec=2
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/run/microduck /var/lib/microduck/voiceprints
MemoryMax=500M
CPUQuota=150%

[Install]
WantedBy=multi-user.target
```

正式配置需根据板上用户、设备权限和systemd版本调整。

必须验证：

- 拔掉麦克风后服务明确报错并重试；
- 模型缺失时不循环吃满CPU；
- socket断开后客户端自动重连；
- `audio-agent`被kill不会影响`robotd`；
- 模型校验失败时拒绝启动；
- 磁盘满时不会保存PCM或拖死系统。

---

## 13. 配置建议

```toml
[audio]
device = "default"
sample_rate = 16000
channels = 1
frame_ms = 20
pre_roll_ms = 200
hangover_ms = 400
min_speech_ms = 1500
max_segment_ms = 8000

[vad]
model = "/opt/microduck/models/silero_vad.onnx"
threshold = 0.5

[speaker]
model = "/opt/microduck/models/speaker.onnx"
model_sha256 = "REPLACE_ME"
owner_template = "/var/lib/microduck/voiceprints/owner.bin"
accept_threshold = 0.0   # 未标定前禁止启用
reject_threshold = 0.0   # 未标定前禁止启用

[quality]
min_rms_dbfs = -45.0
max_clip_fraction = 0.01
min_quality = 0.6

[runtime]
num_threads = 1
socket = "/run/microduck/audio.sock"
event_ttl_ms = 2000
suppress_after_playback_ms = 300
```

阈值为0表示未配置，服务应拒绝进入认证模式，而不是自行猜默认值。

---

## 14. 分阶段执行计划

## Phase 0：冻结需求与采集硬件

任务：

- [ ] 确认第一版只做单主人1:1验证；
- [ ] 确认低风险命令白名单；
- [ ] 选择USB麦克风；
- [ ] 确认真实机器人是否有扬声器及播放链路；
- [ ] 确认音频只本地处理；
- [ ] 建立模型和声纹数据的gitignore规则。

Gate 0：

```text
麦克风能在Zero 3W上由arecord稳定采集16k单声道30分钟，无丢帧和设备重连。
```

## Phase 1：Mac离线PoC

任务：

- [ ] 下载并固定2～3个候选speaker模型；
- [ ] 实现VAD切段；
- [ ] 实现注册模板；
- [ ] 实现cosine打分；
- [ ] 收集主人/非主人/回放测试集；
- [ ] 生成ROC、DET、FAR、FRR报告；
- [ ] 选出一个模型和两个阈值。

Gate 1：

```text
独立测试集上正常室内FAR <= 1%，FRR <= 10%；
如果达不到，停止板端集成，先解决数据/模型问题。
```

## Phase 2：Zero 3W板端基准

任务：

- [ ] 构建或下载匹配系统的aarch64 sherpa-onnx；
- [ ] 运行离线WAV embedding；
- [ ] 测p50/p95延迟；
- [ ] 测RSS；
- [ ] 测1/2/4线程；
- [ ] 与摄像头/NPU服务同时运行；
- [ ] 记录温度、频率、控制周期抖动。

Gate 2：

```text
峰值RSS <= 450 MB；p95 embedding <= 800 ms；
连续30分钟不热降频；robotd控制回路无新增deadline miss。
```

## Phase 3：实时audio-agent

任务：

- [ ] ALSA持续采集；
- [ ] 环形缓冲和VAD；
- [ ] 质量门控；
- [ ] embedding worker；
- [ ] owner/other/uncertain；
- [ ] Unix socket输出；
- [ ] systemd服务；
- [ ] 断线和异常恢复测试。

Gate 3：

```text
连续运行1小时无内存增长；100次语音事件无死锁；
拔麦克风、模型损坏、服务重启均安全降级。
```

## Phase 4：Microduck影子接入

任务：

- [ ] brain读取身份事件但不改变行为；
- [ ] 记录身份判断与实际人工标签；
- [ ] 在静止、站立、走路条件下各测试；
- [ ] 测自身扬声器和舵机噪声；
- [ ] 校准安装后的最终阈值。

Gate 4：

```text
至少一周shadow日志；安装后数据仍满足FAR/FRR门槛；
没有因audio-agent引入控制异常。
```

## Phase 5：低风险命令门控

任务：

- [ ] 加入唤醒词或按钮；
- [ ] owner通过后才运行ASR；
- [ ] 只支持动作白名单；
- [ ] uncertain时请求重说；
- [ ] 所有命令经过机器人状态和安全检查。

Gate 5：

```text
非主人不能触发白名单命令；主人误拒可通过重说恢复；
audio-agent离线时所有需认证命令默认拒绝。
```

## Phase 6：多模态与防回放（可选）

任务：

- [ ] person track绑定；
- [ ] 多人场景拒绝策略；
- [ ] 麦克风阵列DOA；
- [ ] 随机挑战词；
- [ ] ASR挑战词一致性；
- [ ] 回放/语音克隆专项测试。

没有通过此阶段前，声纹不能升级为安全认证。

---

## 15. 测试矩阵

| 场景 | 主人 | 非主人 | 手机回放 | 预期 |
|---|---:|---:|---:|---|
| 安静、0.5m、正面 | ✓ | ✓ | ✓ | 主人高通过，非主人低FAR |
| 安静、1.5m、侧面 | ✓ | ✓ | ✓ | 可用，允许更多uncertain |
| 普通说话背景 | ✓ | ✓ | ✓ | 不得明显增加FAR |
| 舵机站立噪声 | ✓ | ✓ | — | VAD和声纹稳定 |
| 行走噪声 | ✓ | ✓ | — | 允许FRR上升，但不能误接受 |
| 自身扬声器播放 | — | — | — | 被suppress/AEC挡住 |
| 两人重叠说话 | ✓ | ✓ | — | 默认uncertain |
| 麦克风被遮挡 | ✓ | ✓ | — | 质量门控拒绝 |
| 网络断开 | ✓ | ✓ | — | 本地功能不受影响 |
| audio-agent崩溃 | — | — | — | robotd继续，认证默认拒绝 |

---

## 16. 产出物

每阶段必须保存：

```text
working-docs/audio/
├── model-comparison.md
├── threshold-report.md
├── board-benchmark.md
├── noise-audit.md
├── replay-evaluation.md
└── shadow-run-report.md
```

机器生成数据放：

```text
results/audio/
├── scores.csv
├── roc.csv
├── latency.csv
├── memory.csv
└── thermal.csv
```

私人原始录音不进入项目仓库。

---

## 17. 风险与应对

| 风险 | 严重度 | 应对 |
|---|---|---|
| 手机回放冒充主人 | 高 | 随机挑战词 + ASR + 摄像头；声纹不单独授权高风险动作 |
| 行走/舵机噪声导致拒识 | 高 | 真机采集、质量门控、麦克风减振、分状态标定 |
| 2GB内存不足 | 中 | C++/ONNX、单线程、模型常驻、限制队列、禁用PyTorch |
| 影响50 Hz控制回路 | 高 | 独立进程、低优先级、CPU限制、压力测试、失败降级 |
| 阈值照搬导致误识别 | 高 | 本地测试集标定，双阈值三态输出 |
| 模型升级使模板失效 | 中 | 固定模型SHA，版本变化强制重新注册 |
| 声纹泄露 | 高 | 本地embedding、最小权限、不写日志、可删除/重注册 |
| 多人同时说话 | 中 | 第一版直接uncertain，不做错误归属 |
| 扬声器触发自己 | 中 | playback suppression，后续AEC |
| NPU与视觉争用 | 中 | 第一版CPU推理，不用RKNN |

---

## 18. Go / No-Go标准

满足以下全部条件才可进入低风险命令接入：

- [ ] 独立测试集 FAR ≤ 1%；
- [ ] 独立测试集 FRR ≤ 10%；
- [ ] uncertain有可用的重试流程；
- [ ] Zero 3W峰值RSS ≤ 450 MB；
- [ ] embedding p95 ≤ 800 ms；
- [ ] 连续运行无内存增长；
- [ ] 不影响50 Hz控制；
- [ ] 真机舵机噪声下指标仍通过；
- [ ] 服务失败时认证默认拒绝；
- [ ] 模型和模板都有版本及SHA记录；
- [ ] 声纹数据可一键删除和重新注册。

任一项不满足时：

```text
继续作为实验/提示功能，不进入动作授权路径。
```

---

## 19. 最小可行版本（MVP）

最小交付不是“能打印一个相似度”，而是：

```text
1. Zero 3W从麦克风稳定采音；
2. VAD切出有效语音；
3. 主人可通过CLI注册；
4. 实时输出owner/other/uncertain；
5. 阈值来自独立测试集；
6. 结果经Unix socket提供；
7. robotd只做影子读取；
8. 服务崩溃不影响机器人；
9. 原始录音默认不落盘；
10. 有完整板端性能与误识别报告。
```

这套MVP通过后，再加入唤醒词、命令识别和摄像头融合。

---

## 20. 推荐执行顺序

```text
1. 购买/确认USB麦克风并完成ALSA 30分钟稳定采集
2. Mac上用3D-Speaker CAM++ + sherpa-onnx做离线基线
3. 收集主人、非主人、回放三类独立数据
4. 固定模型、预处理和双阈值
5. Zero 3W跑离线benchmark
6. 实现C++ audio-agent和Unix socket
7. 真机舵机噪声下重新标定
8. 影子运行一周
9. 只接低风险命令白名单
10. 需要更高安全性时再做挑战词和视觉/DOA融合
```

**当前建议停在第1步，先测麦克风和真实噪声。和执行器辨识一样，先拿到真实数据，再决定模型与阈值。**
