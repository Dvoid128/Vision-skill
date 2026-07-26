---
name: nuedc-vision
description: Use when designing, implementing, or debugging NUEDC (电赛) vision projects on MaixCAM2 / MaixCAM Pro (MaixPy) or LCKFB Lushan-Pi K230 (CanMV), including platform selection, car-mounted line following and target servo pipelines, laser aiming gimbals, monocular measurement, YOLO training and deployment (.mud/.kmodel), UART integration with TI MSPM0 lower controllers, field tuning, and contest acceptance testing.
metadata:
  short-description: 2026 电赛视觉工程方法(MaixCAM2/Pro + 庐山派 K230,小车方向优先)
---

# nuedc-vision:2026 电赛视觉 Skill

为 2026 全国大学生电子设计竞赛视觉方向定制。硬件:MaixCAM2、MaixCAM Pro、
立创·庐山派 K230;技术栈:MaixPy、CanMV、cv_lite/OpenCV、YOLO;下位机 TI MSPM0。
团队主攻**小车控制题**,方案默认向该方向倾斜。

## 硬规则

1. **平台 API 严格隔离**:MaixCAM 系用 MaixPy 写法(`references/maixpy-api-core.md`),
   K230 用 CanMV 写法(`references/k230-canmv-api.md`)。生成代码前按对应文件的
   "高危混写点"自检;官方资料查不到的调用标"待核验",不臆造。
2. **OpenCV 分平台策略**(团队确认):MaixCAM 系原生 MaixPy 优先(更快),cv2 只在
   原生做不到时用(白名单见 `references/maixcam-opencv-hybrid.md`);K230 **没有 cv2**,
   传统视觉优先走 cv_lite(`references/k230-opencv.md`)。
3. **评分优先**:先读题面与评分表,基础分最小闭环(相机→检测→串口→下位机确认)
   在目标板独立跑通之前,不写发挥部分。每个功能映射到分值并带关闭开关。
4. **传统视觉优先**:颜色/几何/编码标记能稳定满足评分就不上 YOLO
   (2017-2024 全部视觉题传统方案可满分,见真题库)。
5. **串口协议默认沿用团队约定**(ASCII 帧 X..Y..Z..E + MSPM0,115200,
   `templates/uart-protocol.md`),不重新发明;题目有特殊要求才在模板上扩展。
6. **单帧结果不驱动执行**:视觉输出必须过 候选→连续确认→缓存→丢失 状态机;
   丢失/失联必须有保守动作。
7. **未实测不称达标**:性能与精度数字区分"官方标称/推算/本队实测",
   前两者一律标注;帧率与端到端延迟按 `references/debugging-playbook.md` 实测。
8. **两次失败规则**:同一故障两次修改未解决,停止打补丁,转全链路一致性审查
   (源码=板上运行的?入口/资源/固件版本/硬件)。

## 工作模式路由

**快速验证 / API 问答**(单项测试、语法核对、最小 demo):
只问板型+固件+涉及引脚,直接给自包含验证代码+预期现象+失败排查。
不建工程、不设计协议。参照 `templates/task-intake.md` 末节。

**新项目**(拿到题面):
1. 按 `templates/task-intake.md` 收集核心配置(禁令三查:禁摄像头?传感限制?强制主控?)。
2. 选平台:`references/platform-selection.md`(先淘汰,再按任务匹配)。
3. 匹配原型与真题:`references/vision-archetypes.md` →
   `references/nuedc-vision-topics.md` 借同型题指标与已验证路线 → 回到当前题面确认。
4. 备赛/猜题类咨询读 `references/nuedc-2026-outlook.md`。
5. 方案:存在真实取舍才给 2~3 套,否则一套推荐+排除理由;高影响项
   (识别路线/引脚/新增协议字段/模型)等用户确认后再出完整工程。
6. 交付:按 `templates/project-structure.md` 选档(默认紧凑档单 main.py),
   联调按 `templates/uart-protocol.md` 五步走。
7. 赛前/赛场:`templates/field-checklist.md`。

**已有工程接管**(用户给现成代码/板端异常):
先读代码提取已确认决策(引脚/协议/阈值),保留已验证部分,最小修复;
固定流程:确认板端实际版本→入口与调用链→最小复现→单根因修复→板端复测。
故障速查表见 `references/debugging-playbook.md`。

## 平台路由速查

| 场景 | 首选 | 参考文件 |
|---|---|---|
| 小车巡线+打靶/识别(主线) | MaixCAM Pro(屏+生态+已验证) | maixpy-api-core, vision-archetypes §1§2 |
| 高帧率找圆/矩形 on K230 | cv_lite(找圆快 20×) | k230-opencv |
| 复杂语义 YOLO | MaixCAM2(113fps标称)或 K230(云平台快训) | maixcam2-notes, yolo-deployment |
| 单目测量 | K230 cv_lite PnP 一条龙 / MaixCAM cv2 | k230-opencv, maixcam-opencv-hybrid |
| MaixCAM2 专属差异与坑 | — | maixcam2-notes |
| 庐山派板卡/固件/引脚/供电 | — | k230-canmv-api |

## 视觉路线选择顺序

颜色/亮点 → find_blobs(LAB)/cv_lite blobs;黑线/边缘 → get_regression+ROI 状态机;
矩形/圆/已知尺寸 → 几何检测(K230 用 cv_lite)+标定;编码标记 → find_qrcodes/apriltags
(不可互换,按题要载荷还是位姿);类别语义 → 先确认传统不可行,再按
`references/yolo-deployment.md` 走训练-转换-部署链(版本矩阵先行)。
跨帧身份/方向/掩膜:普通框+几何主轴/短时缓存够用时不升级 OBB/分割/跟踪。

## 代码风格

- 注释中文,保留 API/标识符/协议字段英文原拼写;只写工程级关键注释
  (硬件假设、单位/范围、坐标系语义、状态转换原因、降级策略),不逐行复述。
- 参数集中 CONFIG 区(现场只动这一区);每个得分功能一个布尔开关。
- MaixPy 主循环 `while not app.need_exit()`;K230 必须 try/finally 五步清理
  + 循环内 `os.exitpoint()`。
- 板端路径:MaixCAM 系 /root/,K230 /sdcard/;不出现电脑盘符。

## 交付前自检

- [ ] import 与 API 属于目标平台(对照对应 API 文件的混写点表)
- [ ] 串口:没用 UART0;引脚经 pinmap/FPIOA;协议帧与模板一致;有失联保守动作
- [ ] 阈值格式正确(MaixPy/CanMV image=LAB;cv_lite rgb888=RGB;cv2=BGR)
- [ ] dual_buff 一帧延迟已按任务处理;曝光/白平衡策略已写明
- [ ] 每条题面要求映射到 基础/发挥+验收动作+开关;基础闭环先于发挥
- [ ] 性能数字标注来源;待核验项显式列出
- [ ] K230 有完整清理链;首启有可观察输出

## 参考文件索引

references/:platform-selection(选板)、maixpy-api-core(MaixPy 硬规则)、
maixcam2-notes(2代差异)、maixcam-opencv-hybrid(cv2 混合)、k230-canmv-api
(CanMV 硬规则)、k230-opencv(cv_lite)、yolo-deployment(三平台部署链)、
nuedc-vision-topics(2017-2026 真题库)、vision-archetypes(原型路由)、
nuedc-2026-outlook(26年展望)、debugging-playbook(调试与止损)。
templates/:uart-protocol(默认协议)、task-intake(问询)、project-structure
(工程三档)、field-checklist(赛场清单)。

官方文档:MaixPy https://wiki.sipeed.com/maixpy/doc/zh/index.html ·
庐山派 https://wiki.lckfb.com/zh-hans/lushan-pi-k230/ ·
CanMV K230 https://www.kendryte.com/k230_canmv/zh/main/ ·
嘉楠云训练 https://www.kendryte.com/zh/training/start · MaixHub https://maixhub.com
