# 叩门有礼 · 青岛

实体礼物机关已接入：四位角色分别控制 UNO/PCA9685 的四路舵机，见 [接线、启用与故障处理](HARDWARE.md)。正式模式用 `run-cam.cmd --servo-port COM3` 启用；不传端口时保持原体验。合影完成或跳过后进入独立赠礼页，点击“领取礼物”才触发一次，随后查看手账；合影和盖章均不驱动机关，自动彩排不出货。

**一扇门，四个青岛。** 游客对着展台的门轻敲两下，门后四位青岛住客中的一位出来接待：栈桥的海鸥阿白、五四广场的五月的风、崂山的海豹道士、登州路老厂房的啤酒小人。

住客用自己的口吻和游客聊三轮，讲三个真实的青岛知识点（其中一轮是猜谜），请游客做一个专属手势，问大家愿不愿意合影，最后在"青岛手账"上盖一枚章，附一页可以照着去的游玩卡。告别时，住客会引荐下一位。再敲门，就去见下一位。集齐四枚章，手账上就连出一条青岛路线。

- 每位住客约 4 分钟，一组 1 至 3 人。游客全程不碰鼠标键盘，不开任何权限。
- 角色只用文字对白（不配音）。知识点全部是核对过来源的固定台词；本机模型只负责用角色口吻接住游客的话，不陈述事实。
- 声音、画面和对话都在本机处理，不上传，不保存。

设定与事实：[四位住客](design/residents/README.md) · 规格：[v7-spec](design/v7-spec.md) · 审查记录：[第一轮](design/reviews/v7-review-1.md) · 截图：[design/screens/v7](design/screens/v7)

![门外](design/screens/v7/01-attract.png)

## 运行

| 双击 | 地址 | 用途 |
| --- | --- | --- |
| [run-cam.cmd](run-cam.cmd) | [8767](http://127.0.0.1:8767/) | 正式展出：松果 CAM 负责敲门、人数、手势和合影画面，电脑负责对白与识别 |
| [run.cmd](run.cmd) | [8765](http://127.0.0.1:8765/) | 自动彩排：四位住客依次演示完整路线，全程不采集 |
| [run-live.cmd](run-live.cmd) | [8766](http://127.0.0.1:8766/) | 备用：电脑自带的麦克风与摄像头 |

展台电脑请关闭锁屏和睡眠。页面一旦被隐藏，展台会自动暂停，停止采集。

1. 松果 CAM 用 USB 数据线直连电脑，默认地址 `10.6.178.1`；换接口时用 `run-cam.cmd --host 10.6.179.1`。启动时由工作人员在终端输入板子的 SSH 口令，口令只在本次进程内使用。
2. 门外显示"正在听敲门声"后，游客在麦克风附近的桌面轻敲两下，门环会按同样的节奏回敲，然后开门。
3. 看到"轮到你啦"就直接说话，几个人可以轮流说。说"跳过"或保持安静会继续往下走。说"不拍照"或"关掉摄像头"后，本组后面每位住客都会遵守。
4. 合影完全自愿：每位想入镜的人在脸旁比 V 三秒，全员确认后才显示画面。合影只在本次显示，不保存。
5. 盖章后，手账页的二维码会自动放大几秒，游客可以用手机扫码或拍照带走游玩卡（二维码只含文字）。
6. 告别、关门后回到门外。拜访过的窗户亮起住客，下一位的窗户发光。门外约 90 秒没人敲门，本组的手账自动收起。

状态可查 [本机状态页](http://127.0.0.1:8767/api/status)：`online` 表示板子已连接，`conversation: local` 表示本机对话模型就绪。首次加载模型可能要几十秒，布展时等它就绪再接待。

## 工作人员按键

| 按键 | 作用 |
| --- | --- |
| 空格 | 门外敲一下；对白、倾听、合影邀请时跳过 |
| ← → | 手动体验时选择预设回答 |
| F1 | 展台说明（暂停） |
| F2 | 评委模式：显示敲门波形、实时字幕、回答路径、手部关键点，标注"本机 · 不保存" |
| B | 打开本组的青岛手账 |
| M | 声音开关 |
| Esc | 有弹窗时只关弹窗；否则结束本组、回到门外 |
| 1–4、D | 仅彩排：指定住客；切换自动演示与手动体验 |

彩排时可以用 [海豹道士彩排](http://127.0.0.1:8765/?ip=taoist) 或 [手动体验](http://127.0.0.1:8765/?mode=manual)。

## 隐私

- 板端只回传人数、手势进度和合影所需的当前帧。合影前必须全员确认，旁观者脸部由板端遮挡。
- 倾听时的短音频只在电脑内存里识别（Silero VAD + SenseVoice），屏幕上的实时字幕不记录、不保存。
- "传话"只记住游客命中的固定话题标签（例如"想带海鲜去野餐"），不存原话。会话结束即清空。
- 状态接口不返回照片、录音或对话正文。展台不提供把游客照片存到电脑的功能。

## 在新电脑准备

Windows x64、Python 3.12、Edge。保留 `ip设计参考` 下四个 GLB 的原始文件名和整套 `web` 素材。只跑彩排不需要安装依赖。

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe tools\prepare_models.py --board-only
.\run-cam.cmd
```

有 NVIDIA 独显时，可把准备命令改为 `tools\prepare_models.py --board-only --accelerate`，下载 Vulkan 运行库和 Qwen3 4B。运行时按可用显存自动选择模型；模型进程退出后会自动重启。需要给其他程序留显存时，启动前设置 `$env:KNOCK_CPU_ONLY='1'`。

开发与测试：

```powershell
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m knock            # 彩排服务 8765
.venv\Scripts\python.exe tools\graphics\v7_screens.py   # 以展台分辨率 2560×1600 截图
```

## 板端复验

先按 F1 暂停展台，再运行下面几项。它们使用公开样本和合成输入，用来验证板端推理和 USB 链路，不能代替真人验收。

```powershell
.venv\Scripts\python.exe tools\check_cam.py
.venv\Scripts\python.exe tools\check_group.py
.venv\Scripts\python.exe tools\check_stream.py
.venv\Scripts\python.exe tools\check_preview.py
.venv\Scripts\python.exe tools\check_dialogue.py --board
```

[松果 CAM 官方资料](https://github.com/TheNight-Watch/pineacam-docs)
