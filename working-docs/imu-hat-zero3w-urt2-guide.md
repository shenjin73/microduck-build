# 社区版 IMU、HAT、ZERO 3W 与 URT-2 连接及验证说明

> 整理自当前硬件确认与装配讨论。适用对象：`microduck-community-kit` 的 `imu_to_dxl`、
> `elec_RPI_Robot_HAT`、Radxa ZERO 3W、飞特 HD-1910，以及 FE-URT-2 调试板。

## 1. 当前结论

1. 手头的 IMU 是 `microduck-community-kit` 社区版 `imu_to_dxl`：
   - MCU：**GD32F303CCT6**；
   - IMU：**LSM6DSV16X**；
   - 板上标注：`imu2dxl 0.2`，日期 `2026/9/27`；
   - 总线：飞特单线半双工 TTL，**1 Mbps**；
   - 默认节点 ID：**200**；
   - 社区固件默认提供 **FT6 兼容人格**，可用于当前 R17/control.43 飞特方案。
2. 卖家已明确表示该 IMU **已经预烧录**，因此正常情况下不需要再次烧录。
3. 不得把 `reference/microduck-kissqy/hardware/IMU-FIRMWARE.md` 中的 STM32 `.bin`
   烧入这块板：该文档针对 **STM32G031F8P6**，而当前板使用 **GD32F303CCT6**，二进制与首次烧录流程不兼容。
4. FE-URT-2 是可用于飞特总线的 **USB 转单线半双工 TTL 适配器**，可以让电脑绕过 HAT/ZERO 直接测试 IMU；但它不是完成整机装配的必需品。
5. 当前 URT-2 不在手头，因此先走正常整机链路；URT-2 到手后再用于独立台架验证和故障排查。

## 2. 正常整机通信链路

HAT 不是 USB 外设，不能直接连接电脑。正常拓扑是：

```text
电脑
  │ Wi-Fi / 局域网 / SSH / Microduck Console
  ▼
Radxa ZERO 3W
  │ GPIO UART（Linux 设备 /dev/ttyS2）
  ▼
HAT
  │ J13/J14：电源 + GND + 单线 DATA
  ▼
imu_to_dxl（ID 200）+ 15×HD-1910
```

分工如下：

- 电脑：通过网络操作 ZERO 或运行 Microduck Console；
- ZERO 3W：运行 Linux、`robotd` 和上层控制软件；
- HAT：负责供电、UART 到单线半双工总线的接口；
- IMU：独立运行 GD32 固件，通过舵机总线上报姿态；
- 舵机与 IMU：共享同一条 1 Mbps 总线。

## 3. HAT 与 IMU 接线

### 3.1 HAT J13/J14

HAT 的 J13、J14 是并联的 TTL 舵机总线接口：

| HAT 针号 | 信号 |
|---:|---|
| 1 | GND |
| 2 | +BATT / VCC |
| 3 | DATA |

### 3.2 IMU CN2

根据实物照片、PCB 和生产网表交叉确认：当 **IMU 元件面朝上、CN2 位于右侧** 时：

| 照片中的位置 | CN2 针号 | 信号 |
|---|---:|---|
| 上 | 3 | GND |
| 中 | 2 | +BATT |
| 下 | 1 | DATA |

已有标注图：`working-docs/board-photos/imu2dxl-cn2-annotated.jpg`。

### 3.3 转接规则

按信号连接：

```text
HAT GND   → IMU GND
HAT +BATT → IMU +BATT
HAT DATA  → IMU DATA
```

按针号表示：

```text
HAT 1 → IMU 3
HAT 2 → IMU 2
HAT 3 → IMU 1
```

即：**两根外线交叉，中间电源线直通**。不要仅按线色或插头朝向判断。

## 4. 当前推荐的装配与首次验证顺序

### 4.1 断电装配

- [ ] ZERO 3W 完全断电；
- [ ] 按 Pin 1 方向安装 HAT 的 2×20 排母；
- [ ] 使用铜柱固定，检查焊点和金属件没有相碰；
- [ ] 将 IMU CN2 接到 HAT J13 或 J14；
- [ ] 首次只连接 IMU，暂不连接 15 颗舵机。

### 4.2 万用表检查

- [ ] HAT GND 与 IMU CN2 GND 蜂鸣导通；
- [ ] HAT DATA 与 IMU CN2 DATA 蜂鸣导通；
- [ ] HAT +BATT 与 IMU CN2 +BATT 导通；
- [ ] +BATT 与 GND 之间没有低阻短路；
- [ ] 再次确认中间线是电源，外侧 DATA/GND 没有接反。

### 4.3 供电原则

- **USB-C 与电池不要同时供电**，避免 Radxa 5V 路径倒灌；
- 若使用可调电源首次上电，可先设 **6～8V、限流 100～200mA**；
- 上电后立即观察 IMU/HAT/ZERO 是否异常发热；
- 准备可快速拔除的电源插头或开关。

### 4.4 ZERO 端检查

电脑通过网络 SSH 到 ZERO：

```bash
ssh microduck@<ZERO_IP>
```

确认串口存在：

```bash
ls -l /dev/ttyS2
```

确认串口登录服务没有占用该端口：

```bash
systemctl status serial-getty@ttyS2
```

如系统仍启用了串口登录控制台，应按当前系统配置禁用或 mask，避免控制台字符进入舵机总线。

### 4.5 Microduck Console 前置条件（已纠正）

使用 Console 本身**不需要 `DUCK_TOKEN`**。Console V167 的最低前置条件是：

#### 电脑端

- [ ] 完整解压 `Microduck-Console-R17-V167.zip`；
- [ ] 安装 Python 3.10 或更高版本；
- [ ] 安装 OpenSSH，`ssh -V` 可正常执行；
- [ ] 电脑与 ZERO 位于同一局域网；
- [ ] 知道 ZERO 的 IP、SSH 用户名和密码，或已配置 SSH 密钥；
- [ ] 浏览器可以访问 Console 本地页面 `http://127.0.0.1:8090`。

#### ZERO 端

- [ ] ZERO 正常启动并联网；
- [ ] SSH 可登录，当前用户具有 `sudo` 权限；
- [ ] `/dev/ttyS2` 存在；
- [ ] `serial-getty@ttyS2` 未占用总线；
- [ ] 没有其他测试程序与 `robotd` 同时打开 `/dev/ttyS2`；
- [ ] 已安装 control.43，或者准备通过 Console 的“系统维护 → 随包固件”从本地安装。

Console V167 随包提供 control.43，因此通过 Console 安装随包固件不需要访问 GitHub 私有仓库。
`DUCK_TOKEN` 只是开发板 provisioning 脚本使用的 GitHub Personal Access Token 环境变量：
只有脚本需要读取**私有**仓库或私有 Release 时才需要；公开仓库下可不设置。它不是 Console 密码、
ZERO SSH 密码或 IMU 密钥。Console 代码里的 `control_token` 是启动时自动生成的本地接口保护值，
与 `DUCK_TOKEN` 无关，用户无需填写。

当前 ZERO 账户如果仍是 bring-up 记录中的 `radxa`，Console SSH 地址填写：

```text
radxa@<ZERO_IP>
```

Console 启动方式：

```bash
# macOS / Linux
bash start.command

# 或直接运行
python3 console.py --dashboard --feetech --open
```

Windows 使用完整解压目录中的 `start.cmd`。

### 4.6 IMU 功能检查

优先使用已经安装的 R17 V167/control.43 与 Microduck Console：

- [ ] 总线能够识别 ID 200；
- [ ] 波特率为 1 Mbps；
- [ ] IMU 报告已就绪，没有持续通信错误；
- [ ] 缓慢转动或倾斜 IMU，姿态和角速度随实物变化；
- [ ] 静止后数据仍持续刷新，没有 stale；
- [ ] 检查正常后再逐步接入舵机和启用控制。

如果需要用社区工具直接打开 `/dev/ttyS2`，必须先让 `robotd` 释放串口：

```bash
sudo systemctl stop robotd
# 使用测试工具，端口指定 /dev/ttyS2、波特率 1000000
sudo systemctl start robotd
```

不要让测试工具与 `robotd` 同时打开总线。

## 5. URT-2 到手后的独立测试方案

### 5.1 用途与拓扑

URT-2 可以绕过 HAT 和 ZERO：

```text
电脑 USB → FE-URT-2 → imu_to_dxl CN2
```

它适合：

- 单独确认 IMU 是否应答；
- 读取 ID 200 的姿态块；
- 调试线束与总线；
- 给飞特舵机逐颗设置 ID；
- 整机故障时区分 ZERO/HAT 问题和 IMU 问题。

仓库已有 URT-2 配合 HD-1910 在 1 Mbps 下完成真实台架测试的记录，见
`docs/actuator-identification.md`。

### 5.2 电气连接

```text
URT-2 DATA → IMU CN2 DATA（照片下针）
URT-2 V+   → IMU CN2 +BATT（照片中针）
URT-2 GND  → IMU CN2 GND（照片上针）
```

URT-2 和 IMU 的连接器尺寸可能不同，需要转接线。按 `DATA/V+/GND` 对接，不要按插头外形硬插。

### 5.3 URT-2 供电风险

- USB 通常负责 CH340 和通信逻辑，IMU/舵机电源应按 URT-2 的外部电源设计接入；
- URT-2 的电源选择开关位置必须以实物丝印为准；
- 不确认开关与 V1 端功能时，不要同时接 USB 和 7.4V 外部电源；
- 错误档位可能把外部电压反灌到电脑 USB；
- 到手后先拍摄正反面和接口丝印，再确定开关档位和接线。

资料目录中的 PDF 是旧版 URT-1 手册，可用于理解 CH340、自动方向控制和半双工原理，但不能据此猜 URT-2 的接口位置。

### 5.4 电脑端参数

- 波特率：`1_000_000`；
- 协议：飞特；
- IMU ID：`200`；
- 控制数据：地址 `56` 起读 `15` 字节。

常见串口名称：

- Windows：`COMx`；
- Linux：`/dev/ttyUSB0` 或 `/dev/ttyACM0`；
- macOS：`/dev/cu.wchusbserial*` 或 `/dev/cu.usbserial*`。

安装依赖：

```bash
python3 -m pip install pyserial
```

使用仓库现有代码做只读检查：

```bash
cd tools/servo-debug

python3 - <<'PY'
import glob
from feetech import FeetechBus

ports = (
    glob.glob('/dev/cu.wchusbserial*')
    + glob.glob('/dev/cu.usbserial*')
    + glob.glob('/dev/ttyUSB*')
    + glob.glob('/dev/ttyACM*')
)
if not ports:
    raise SystemExit('没有找到 URT-2 串口')

port = ports[0]
print('使用串口：', port)
bus = FeetechBus(port, baud=1_000_000)
try:
    print('Ping ID 200：', bus.ping(200))
    print('地址 56 起 15 字节：', bus.read(200, 56, 15))
finally:
    bus.close()
PY
```

预期结果：

- `ping(200)` 返回 `0`；
- 地址 56 起能够返回 15 字节；
- 晃动 IMU 后重复读取，数据随姿态发生变化。

## 6. 固件维护边界

### 已预烧录且工作正常

无需重新烧录，直接完成总线验证。

### 将来需要升级社区固件

应使用 `microduck-community-kit` 自己的 GD32 固件和 `.ipkg` 升级流程：

- 已有社区 bootloader：可通过总线升级 A/B slot；
- 空白板或 bootloader 损坏：使用 J-Link/SWD 和社区工程首次烧录；
- 不使用 STM32CubeProgrammer；
- 不使用 Kissqy STM32 IMU 的 `.bin`。

社区固件资料：

- `reference/microduck-community-kit/firmware/v1/README.md`
- `reference/microduck-community-kit/firmware/v1/docs/upgrade.md`
- `reference/microduck-community-kit/firmware/v1/docs/imu_to_dxl_protocol.md`

## 7. 15 颗舵机的 ID、机械零位与软件标定

15 颗新舵机需要**逐颗编号并检查零位**，但不应不加判断地给每颗都执行内部 `CAL`。
要区分三件事：

1. **唯一 ID**：新舵机通常都是 ID 1，必须一次只接一颗，逐颗改名；
2. **机械零位**：每颗都要确认舵盘与关节角度零点的安装关系；
3. **本机软件标定**：整机装好后，在 Console 关节工作台逐关节核对零位、方向和限位。

### 7.1 关节 ID 分组

| 部位 | ID |
|---|---|
| 右腿 | 10～14 |
| 左腿 | 20～24 |
| 头颈与鸭嘴 | 30～34 |

ID 1 是新舵机的出厂 ID，ID 200 留给 IMU，不属于任何关节。

### 7.2 装配前逐颗初始化

每次总线上只连接一颗新舵机：

- [ ] 确认 ID 1、1 Mbps 可以通信；
- [ ] 关闭扭矩；
- [ ] 写入对应关节的唯一 ID；
- [ ] 回读并确认新 ID、波特率和关键保护参数；
- [ ] 低速转到接近当前位置的安全目标，最终检查 `2048` 位置；
- [ ] 在 `2048` 对应的机械关节角 0°位置安装舵盘；
- [ ] 给舵机贴上 ID 和关节名称标签；
- [ ] 关闭扭矩、断电，换下一颗。

不要把两颗仍为 ID 1 的舵机同时接上总线，否则会同时应答或被一起改名，造成 ID 冲突。

### 7.3 `2048`、机械零点与 HOME 不是同一个概念

HD-1910 的单圈位置范围通常是 `0～4095`：

```text
2048 = 关节角度零点
HOME = 机器人软件针对各个关节定义的回位姿态
```

HOME 姿态中的髋、膝、脚踝和颈部可能带预设角度，因此 HOME 目标不一定是 2048。
不要为了让所有关节在 HOME 时都显示 2048，而重写全部舵机内部零点。

推荐优先采用：

1. 舵机转到 2048；
2. 通过舵盘齿位对齐机械角度零点；
3. 内部位置偏移尽量保持接近 0；
4. 装机后用 Console 保存这台机器自己的小范围标定。

### 7.4 什么时候才执行内部 `CAL`

`CAL(0x0B)` 会把**当前物理位置永久定义为 2048**，并修改 EEPROM 中的位置偏移。
只有同时满足以下条件时才执行：

- 已准确把该关节摆到机械角度零点；
- 明确需要把这个位置定义为 2048；
- 机械舵盘齿位无法完成足够精确的对齐；
- 已确认操作对象的 ID，清楚会改写持久参数；
- 关节无负载、运动范围安全并可随时断电。

如果舵机出厂零位正常，优先通过“转到 2048 + 机械安装 + Console 软件标定”完成对齐，
不要对 15 颗舵机盲目执行 CAL。

### 7.5 整机装好后的 Console 核对

在关节工作台中逐个检查：

- [ ] ID 与实际关节名称一致；
- [ ] 当前零位与机械姿态一致；
- [ ] 编码器和关节方向正确；
- [ ] 最小/最大限位不会造成碰撞；
- [ ] HOME 目标与实际装配一致；
- [ ] 本机标定已保存并在重启后仍有效。

当前飞特适配记录中 15 个关节方向通常为 `-1`，但必须以本机实物验证为准。
Console 随包标定来自另一台机器的装配数据，只可作为参考，不能替代本机逐关节检查。

首次整机 HOME 前，应托起或扶稳机器人、保持低速、一次只验证一个关节；全部零位、方向和限位
确认后才能执行整机 HOME，HOME 正常后才能启用运动策略。

更完整的飞特初始化和校准工具说明：

- `reference/microduck-community-kit/software/hls_servo_debugger/README.md`
- `tools/servo-debug/feetech.py`

## 8. 最终建议

当前最稳妥的路线是：

1. 不重刷卖家已预烧录的 IMU；
2. 断电核对 HAT↔IMU 三根线；
3. 只挂 IMU 完成首次上电；
4. 通过 ZERO `/dev/ttyS2` 和现有 `robotd`/Console 验证 ID 200 与真实姿态；
5. 使用 URT-2 一次只连接一颗新舵机，逐颗设置唯一 ID、检查 2048 和机械零位；
6. 不盲目对 15 颗舵机执行内部 CAL；
7. 整机装好后，在 Console 中逐关节核对并保存本机零位、方向和限位；
8. 全部检查通过后才执行 HOME 和启用运动策略。
