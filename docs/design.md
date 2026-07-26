# nuedc-vision Skill 设计文档

日期:2026-07-26
状态:已批准(方案A:单 skill + 平台路由)

## 目标

为 2026 年全国大学生电子设计竞赛(NUEDC)视觉方向准备的 AI 编程助手 skill,
主要供 Claude Code 使用,兼容 Codex。覆盖硬件:MaixCAM2、MaixCAM Pro、
立创·庐山派 K230;技术栈:MaixPy、CanMV、OpenCV、YOLO。

拿到题面后 skill 应能:选平台 → 匹配真题原型 → 评分优先规划最小闭环 →
生成符合各平台 API 约束的代码 → 联调 / 现场调参 / 降级。

## 与参考仓库(LanHua01/MaixCAM-skill)的关系

继承其精华:评分优先最小闭环、先基础后发挥、方案选择门禁、
两次失败转全链路审查、"待实测"标注纪律、按需工程规模。

关键改进:

1. **多平台**:参考仓库只覆盖 MaixCAM Pro;本 skill 增加 MaixCAM2
   (AX630C,3.2T NPU,YOLO 性能包络完全不同)与庐山派 K230,
   并把"选哪块板"作为第一个工程决策。
2. **分平台 OpenCV 策略**(用户确认):MaixCAM2/Pro 原生 MaixPy 优先
   (更快),cv2 是有性能代价的补充手段;K230 上 OpenCV 是主力工具。
   替代参考仓库"禁止 OpenCV"的一刀切硬规则。
3. **协议固化**:内置团队 ASCII 帧(X..Y..Z..E)+ MSPM0 下位机默认模板,
   带可靠性升级选项;不再每次从零问询。
4. **真题库含真实要求**:从 CCBP/NUEDC_Topic 提取历年视觉题的真实题面
   评分要求,不是只有题名。
5. **26 年定向**:26 年器件清单逐项映射到视觉任务方向。
6. **小车控制题优先**(用户确认):团队主攻小车控制类赛题。真题库对小车
   题做最深覆盖;视觉原型把车载巡线/车载目标识别放在首位;协议模板默认
   按"视觉→底盘下位机纠偏"设计;26 年展望重点分析小车方向
   (清单约束:长≤35cm、宽≤25cm、禁履带和麦克纳姆轮)。

## 仓库结构

```
Vision-skill/
├── SKILL.md                      # 主工作流:硬规则、平台路由、评分优先门禁、API 自检
├── README.md                     # 介绍 + Claude Code/Codex 两种安装方式
├── docs/design.md                # 本文档
├── references/
│   ├── platform-selection.md     # 三板选型决策表
│   ├── maixpy-api-core.md        # MaixCAM2+Pro 通用 MaixPy API 硬规则
│   ├── maixcam2-notes.md         # MaixCAM2 专属差异与性能包络
│   ├── maixcam-opencv-hybrid.md  # 板端 image2cv+cv2 混合写法与取舍
│   ├── k230-canmv-api.md         # 庐山派 CanMV API + 引脚
│   ├── k230-opencv.md            # K230 OpenCV 主力用法
│   ├── yolo-deployment.md        # 双平台部署链(.mud / .kmodel)
│   ├── nuedc-vision-topics.md    # 历年视觉真题库(真实题面要求)
│   ├── vision-archetypes.md      # 视觉原型路由
│   ├── nuedc-2026-outlook.md     # 26 年清单分析
│   └── debugging-playbook.md     # 分层调试与赛场止损
└── templates/
    ├── uart-protocol.md          # 默认协议模板(ASCII 帧 + MSPM0)
    ├── project-structure.md      # 工程规模三档
    ├── task-intake.md            # 题面问询清单
    └── field-checklist.md        # 赛前/赛场检查清单
```

不做 scripts/:Claude Code 能直接读代码,静态检查脚本是补偿设计(YAGNI)。

## 内容生产与核验规则

- API 写法逐条对照官方资料(Sipeed MaixPy 文档、立创庐山派 wiki、
  CanMV K230 文档);查不到的标"待板端核验",不臆造。
- 性能数字必须注明来源(官方基准或"待实测")。
- 真题要求从题面 PDF 原文提取,注明年份题号。

## 验收标准

1. SKILL.md 控制在 ~200 行内,细节放 references 按需加载。
2. 所有代码示例的 import 与 API 调用与对应平台官方文档一致。
3. 三平台(MaixCAM2/Pro/K230)均有可运行的最小示例与 YOLO 部署路径。
4. 真题库覆盖 2019-2026 省赛的视觉题,每题含任务/评分/视觉职责摘要。
5. 推送到 GitHub 仓库 Dvoid128/Vision-skill main 分支。
