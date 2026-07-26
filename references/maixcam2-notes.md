# MaixCAM2 专属差异与坑(相对 MaixCAM Pro)

API 写法两代通用(见 `maixpy-api-core.md`),本文件只记录 MaixCAM2 特有事项。
产品 2026 年初上市,第三方实测极少——性能结论没实测过的一律标"待实测"。

## 硬件画像

- 爱芯 AX630C:双核 A53 1.2GHz + NPU **3.2T INT8 / 12.8T INT4**,支持 Transformer。
- 内存 1GB/4GB LPDDR4(对比 Pro 的 256MB 是质变);板载 32GB eMMC 可免 TF 卡启动。
- 屏 2.4 寸 640x480 触摸(与 Pro 相同分辨率);摄像头 OS04D10(2K)/SC850SL(4K@60)/OS04A10(HDR),
  MaixPy 自动识别传感器,换模组不改代码。全系 M12 手动对焦。
- 板载 IMU LSM6DSOWTR(I2C1 地址 0x6B,勿冲突);PMOD 引出 20 IO,**A2 引脚被防呆堵住**。
- MaixPy 支持始于 v4.12.1(2025-09-30),尽量用最新镜像。

## 引脚差异速查(生成代码按 sys.device_id() 分支)

| 功能 | MaixCAM/Pro | MaixCAM2 |
|---|---|---|
| UART 通信 | UART1: A19/A18 → /dev/ttyS1 | **UART4: A21/A22 → /dev/ttyS4**(或 UART2: B0/B1 → ttyS2) |
| I2C | 软件 I2C5(A15/A27) | **I2C6(A1=SCL, A0=SDA)**、I2C7 |
| SPI | SPI4(A24/A23/A25/A22) | SPI2 默认(B21/B19/B18/B20) |
| PWM | PWM4~9 与 WiFi 有占用矛盾 | 默认 4 个可用;PWM6 与照明 LED(B25)二选一 |
| 状态灯/照明灯 | A14 / B3(Pro) | A6 / B25 |
| ADC | 可用 | **MaixPy 不支持**(文档明确 ❌) |
| GPIO 命名 | A14 等 | GPIO0_A2→A2,GPIO1_A25→B25,GPIO3_A2→C2 |

## AI 性能包络(选型依据)

| 数据 | 值 | 性质 |
|---|---|---|
| YOLO11n 640x640 | ~113fps | 官方标称,**纯模型**,非端到端 |
| YOLO11s 640x640 | ~62fps | 同上 |
| MixFormerV2 全流程(摄像头→跟踪→显示,640x480) | 33fps | 官方文档,可作端到端参考 |
| 默认 YOLO 输入 | 640x480(Pro 是 320x224) | 官方 |

端到端帧率(camera→detect→uart→display)官方未给,**必须上板实测后才能写进方案**。

MaixCAM2 独占:YOLO World(免训练开放词汇检测,英文 prompt,应急神器)、
Depth-Anything-V2 单目深度、本地 LLM/VLM。不支持:nn.NanoTrack(用 MixFormerV2 替代)、ADC。

## 模型格式差异(部署链详见 yolo-deployment.md)

- MaixCAM2 = `.mud` + **两个 .axmodel**(`model_npu`=NPU2 全算力 / `model_vnpu`=NPU1 给 AI-ISP 留算力);
  工具链 Pulsar2(Docker),`pulsar2 build --target_hardware AX620E`。
- MaixCAM/Pro 的 .cvimodel 与 MaixCAM2 的 .axmodel **互不通用**;.mud 内字段也不同。
- ONNX 输出节点:MaixCAM2 必须用 Concat 组节点方案(dfl+Sigmoid 方案在 MaixCAM2 量化失败,官方实测)。

## 已知坑(官方 FAQ/Release Notes)

1. **首次开机必须联网 + 设置→安装运行库**,否则应用闪退(官方强调"这一步很重要!!!")。
2. 镜像三种:`.axp`(AXDL 救砖)/`.img`(eMMC)/`_sd.img`(仅 TF 启动版)——
   **带 eMMC 的板子不要烧 _sd.img**;烧错型号镜像可能烧屏。
3. 烧录后电脑弹"需要格式化磁盘"**千万别格式化**。
4. MaixVision 连上后设备黑屏是正常现象(释放硬件资源)。
5. 终端 root/**sipeed**(与 Pro 不同)。
6. USB 虚拟网卡 NCM+RNDIS 双驱动,设备 IP=电脑虚拟网卡 IP 末位改 1。
7. 社区 issue:`read_raw()` 返回空 buffer(#204 open)、IMU 读数问题(#188 open)——
   RAW 出图与机载 IMU 应用先做最小验证。
8. 内存:`free` 显示远小于物理内存是正常的(CMM 区给摄像头/NPU);
   调整 `/boot/configs` 的 `maix_memory_cmm`。

## 电赛使用建议

- 把 MaixCAM2 当"YOLO 专用板":复杂语义识别(2025H 型动物巡查)、需要 640 输入的场景。
- 传统视觉小车题用 Pro 即可,没必要为 find_blobs 换新板引入新坑。
- 赛前必须完成:固件升级到最新 → 安装运行库 → UART4 与 MSPM0 联通 → 目标模型端到端帧率实测。
