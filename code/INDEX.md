# code/ 资产索引:从这里起步,不要从零写

原则:**新任务 = 选一个最接近的 pipeline 模板 + 换检测函数 + 调 CONFIG 区**。
所有模板都已内置:状态机(单帧误检不动作)、ROI 跟随提速、卡尔曼(丢帧顶帧+延迟补偿)、
固定周期串口(丢失帧=心跳)、FPS 打印。这些是历年真题反复验证的得分结构,别删。

## algorithms/(平台无关纯 Python,直接拷到板上 import)

| 文件 | 内容 | 什么时候用 | 关键参数经验值 |
|---|---|---|---|
| kalman.py | AlphaBeta(默认)+ Kalman2D;coast 丢帧顶帧;**predict_ahead 延迟补偿** | 一切"目标坐标→控制"链路;打运动靶必用 predict_ahead | alpha=0.5;KF q=5 r=4;LAG 实测 0.03~0.10s |
| pid.py | PID(测量微分+积分限幅+死区)/ 增量式 / ServoGimbal 两轴封装 | 云台伺服、任何板端闭环 | 云台 kp0.08 ki0.002 kd0.02 限幅2° 死区2px |
| tracker.py | 候选→锁定→coast→丢失状态机 + **ROI 跟随**(检测提速 3~10×)+ pick_best | 所有检测任务(强制) | confirm 3 帧 / lost 5 帧 / jump 80px |
| geometry.py | 角点排序、四边形校验、**4点单应+逆映射**、focal 测距、**画圆轨迹生成** | 打靶(角点→靶心)、画圆题、棋盘、测量 | angle_tol=35° |
| line_roi.py | 三带 ROI 巡线误差+线角+停止线/交叉事件 | 视觉巡线(注意:常规巡线优先灰度阵列) | 近带权重0.7;停止线覆盖率0.6 |

## maixcam/(MaixPy,三板通用,自动分板选串口)

| 文件 | 对应题型 | 检测路线 |
|---|---|---|
| main_aim_gimbal.py | **打靶云台**(2025E/2023E/2026吉D) | cv2 黑框矩形→单应→靶心;含激光静差补偿、提前量、PID 云台 |
| main_rect_track.py | 矩形目标跟踪(25E 升级版) | cv2 双阈值(inRange/adaptive 可切)+ROI 跟随+卡尔曼 |
| main_line_follow.py | 视觉巡线+线型事件 | 原生 find_blobs 三带 |
| uart_link.py | 协议封装(所有 main 共用) | UART1/UART4 自动分板;限流发送;M/T/K 指令解析 |

## k230/(庐山派 CanMV,cv_lite 主力)

| 文件 | 对应题型 | 检测路线 |
|---|---|---|
| main_cvlite_target.py | 矩形靶/圆目标(激光斑/钢球) | cv_lite 找矩形38fps/找圆24fps;含软件白平衡兜底 |
| main_pnp_distance.py | **单目测距**(2025C/2020G) | cv_lite PnP 一条龙;连拍取中值;M1 触发一键测量 |
| main_yolo_detect.py | 语义识别(2025H) | PipeLine+libs.YOLO;结果过状态机再上报 |
| uart_link.py | 协议封装 | UART2(GPIO11/12);read 返回 None 语义已处理 |

## 组装口诀

```
检测(平台最快API) → pick_best(几何评分) → tracker.feed(状态机)
→ kalman.update/coast(滤波) → predict_ahead(提前量) → PID/串口(限流+心跳)
```

换题只动"检测"一段:黑框→find_rectangles/cv2 approxPolyDP;色块→find_blobs;
圆→find_circles;语义→YOLO。后面整条链不用动。

## 部署备忘

- MaixCAM:algorithms/*.py + uart_link.py + 选中的 main 放同一工程目录,
  MaixVision 打开文件夹运行**完整项目**。
- K230:全部拷到 /sdcard/(main 改名 main.py 可离线自启);先跑
  `import cv_lite` 确认固件支持。
- 每个 main 的 CONFIG 区顶部参数是经验初值,现场必标定项:颜色/灰度阈值、
  激光静差 LASER_OFF、延迟 PREDICT_LAG、相机内参。
