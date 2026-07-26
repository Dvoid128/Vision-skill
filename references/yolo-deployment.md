# YOLO 全链路:训练 → 转换 → 部署(三平台)

先问一句:**这题真的需要 YOLO 吗?** 2017-2024 年国赛视觉题全部可用传统视觉满分,
只有 2025H(5类动物,复杂地貌背景,任意旋转)必须上模型。颜色/几何/编码标记
能稳定满足评分时禁止引入 YOLO——它带来训练数据、量化误差、帧率、内存四重风险。

## 路线决策表

| 场景 | 推荐路线 |
|---|---|
| MaixCAM/Pro/2 + 常规检测 + 时间紧 | **MaixHub 在线训练**(浏览器全流程,底层 yolov5s) |
| K230 + 常规检测/分类/分割/OCR + 时间紧 | **嘉楠云训练平台**(kendryte.com/zh/training/start,产出 kmodel 部署包) |
| 已有本地 .pt,只做检测(MaixCAM系) | 自托管图形化转换平台 maix_converter_platform |
| 需要 OBB/pose/seg 或精细控制量化 | 完全离线工具链(下述) |
| MaixCAM2 + 临时要检测常见物体没数据 | **YOLO World**(免训练,英文 prompt,仅 MaixCAM2) |

在线平台是"赛前 4 小时出模型"的路径,赛前必须演练一遍全流程计时。

## 数据纪律(所有路线通用)

- 采集贴近真实部署:同机位/同高度/同光照;设备端采集上传(MaixHub 支持扫码采集)。
- 检测任务每类验证集 ≥5 张(MaixHub 硬性要求,不足训练失败)。
- 任意旋转目标(2025H 动物剪影)做旋转增广;量化校准图 20~200 张必须是真实场景图。
- labels 顺序 = 训练 data.yaml 顺序 = 部署配置顺序,三处完全一致(最高频翻车点)。

## MaixCAM/Pro/2 离线链路(.mud)

环境铁律:`ultralytics==8.3.240`(官方钉死,版本漂移导出节点名变化会与板端后处理对不上);
导出 `dynamic=False, opset=17`,固定输入尺寸。

```bash
# 1) 导出 ONNX(训练 640 没关系,导出时改小提速)
#    MaixCAM/Pro 常用 320x224;MaixCAM2 用 640x480 或 320x240
python export_onnx.py best.pt 320 224        # ultralytics: model.export(format="onnx", imgsz=[H,W], dynamic=False, simplify=True, opset=17)
# YOLOv5 仓库: python export.py --weights best.pt --include onnx --img 224 320  (高在前!)

# 2) 裁剪输出节点(尾部后处理必须裁掉,节点名用 Netron 对照)
#    YOLOv8: /model.22/...; YOLO11: /model.23/...
#    MaixCAM2 必须用 Concat 组方案(方案一);dfl+Sigmoid 方案仅 MaixCAM(MaixCAM2 量化失败)
python -c "import onnx; onnx.utils.extract_model('model.onnx','tmp.onnx',['images'],['/model.22/dfl/conv/Conv_output_0','/model.22/Sigmoid_output_0'])"
onnxsim tmp.onnx export.onnx
```

**MaixCAM/Pro(cv181x, tpu-mlir)**:Docker `sophgo/tpuc_dev` + `pip install tpu_mlir`

```bash
model_transform.py --model_name yolov8n --model_def export.onnx \
  --input_shapes [[1,3,224,320]] --mean "0,0,0" \
  --scale "0.00392156862745098,0.00392156862745098,0.00392156862745098" \
  --keep_aspect_ratio --pixel_format rgb --channel_format nchw \
  --output_names "<与裁剪节点完全一致>" --test_input test.jpg \
  --test_result top.npz --tolerance 0.99,0.99 --mlir yolov8n.mlir
run_calibration.py yolov8n.mlir --dataset ./images --input_num 50 -o cali_table
model_deploy.py --mlir yolov8n.mlir --quantize INT8 --quant_input \
  --calibration_table cali_table --processor cv181x \
  --test_input yolov8n_in_f32.npz --test_reference top.npz \
  --tolerance 0.9,0.6 --model yolov8n_int8.cvimodel
# INT8 精度崩了退 BF16(慢但保精度)
```

**MaixCAM2(AX620E, Pulsar2)**:Docker pulsar2 镜像(HuggingFace AXERA-TECH/Pulsar2)

```bash
pulsar2 build --target_hardware AX620E --input export.onnx --output_dir tmp --config npu.json
# NPU2 配置产出 model_npu;改 npu_mode=NPU1 再跑一次产出 model_vnpu(AI-ISP 预留)
# config 里 output_processors 的 tensor_name 必须与裁剪节点一致,dst_perm [0,2,3,1]
```

.mud 写法(ini,与模型文件同目录,传到 /root/models/):

```ini
; MaixCAM/Pro                        ; MaixCAM2
[basic]                              [basic]
type = cvimodel                      type = axmodel
model = yolov8n_int8.cvimodel        model_npu  = yolo11n_npu.axmodel
                                     model_vnpu = yolo11n_vnpu.axmodel
[extra]                              [extra]
model_type = yolov8                  model_type = yolo11
input_type = rgb                     type = detector
mean = 0, 0, 0                       input_type = rgb
scale = 0.00392156862745098, ...     labels = a, b, c
labels = a, b, c                     input_cache = true
; yolov5 还需 anchors = ...          output_cache = true
                                     input_cache_flush = false
                                     output_cache_inval = true
                                     mean = 0,0,0
                                     scale = 0.00392156862745098, ...
```

板端加载与推理见 `maixpy-api-core.md`(nn.YOLOv5/v8/11/26 按 MaixPy 版本选类;
dual_buff 一帧延迟;先 `nn.NN("xx.mud")` 验证能加载)。

## K230 离线链路(.kmodel)

```bash
pip install nncase==2.9.0 nncase-kpu==2.9.0 onnx onnxruntime onnxsim
# Linux 需 dotnet-sdk-7.0;Windows 的 nncase-kpu 从 GitHub releases 下 whl 离线装
# 官方脚本包:test_yolov5.zip / test_yolov8.zip / test_yolo11.zip
#   wget https://kendryte-download.canaan-creative.com/developer/k230/yolo_files/test_yolov5.zip

python export.py --weight best.pt --imgsz 320 --batch 1 --include onnx
cd test_yolov5/detect
python to_kmodel.py --target k230 --model best.onnx --dataset ../test \
       --input_width 320 --input_height 320 --ptq_option 0
# ptq_option 量化: 0=[uint8,uint8] 1=[uint8,int16] 2=[int16,uint8];精度不行换 1/2
```

- **nncase 版本必须与板端固件 runtime 匹配**(当前文档统一 2.9.0),不匹配加载报错。
- kmodel 拷到 /sdcard/,板端用 libs.YOLO + PipeLine(写法见 `k230-canmv-api.md`)。
- K210 的 kmodel(nncase 0.x/1.x)与 K230(2.x)不通用。

## YOLO World(MaixCAM2 应急)

文本模型把英文 prompt 编成特征 .bin(跑一次),检测模型(N类固定)+ .bin + .txt 三件套;
改目标只换 .bin 不用重转模型。内置 1类/4类模型在 /root/models/。
对特化目标(比赛特制标志物)可靠性不如自训——只作应急,不作主方案。

## 部署失败排查顺序(官方综合)

1. labels 数量/顺序与训练不一致 → 类别错乱。
2. .mud/.kmodel 与模型文件不同目录、路径写错。
3. MaixPy 版本低于模型类要求(v8≥4.3.0, 11≥4.7.0, 26≥4.12.5)/ nncase 版本与固件不匹配。
4. 分辨率/mean/scale/RGB-BGR 四处不一致;H/W 顺序写反。
5. 输出节点三处(裁剪/转换配置/文档)不一致;自己模型节点编号与文档不同(Netron 对照)。
6. 量化校准图与真实场景差异大或数量不足。
7. dual_buff 一帧延迟误当 bug。
8. 分不清模型还是代码问题 → 先跑官方内置模型,通了再换自己的。

## 板端验收(未实测不得声称达标)

记录:纯推理 fps / 端到端 fps(camera→detect→串口→display)/ 内存余量 / 连续运行 10min
无崩溃 / 目标距离-尺寸下的实际召回。写方案时区分"官方标称"与"本队实测"。
