# 叩门有礼 · 青岛

四位角色分别控制 UNO/PCA9685 的四路舵机，见 [接线、启用与故障处理](HARDWARE.md)。正式模式用 `run-cam.cmd --servo-port COM3` 启用。合影完成或跳过后，向镜头比 OK 保持 3 秒即可领取礼物，随后自动查看手账。合影、盖章和自动彩排均不驱动机关。

**一扇门，四个青岛。** 游客对着展台的门轻敲两下，门后四位青岛住客中的一位出来接待：栈桥的海鸥阿白、五四广场的五月的风、崂山的海豹道士、登州路老厂房的啤酒小人。

住客用自己的口吻和游客聊三轮，讲三个真实的青岛知识点（其中一轮是猜谜），请游客做一个专属手势，问大家愿不愿意合影，最后在"青岛手账"上盖一枚章，附一页可以照着去的游玩卡。告别时，住客会引荐下一位。再敲门，就去见下一位。集齐四枚章，手账上就连出一条青岛路线。

- 每位住客约 4 分钟，一组 1 至 3 人。常规流程支持免触控。任意一位游客比耶保持 3 秒就能触发合影，倒计时期间保持手势即可。
- 角色对白由电脑后端调用 MiniMax 同步语音合成播放，同时保留字幕。知识点全部是核对过来源的固定台词，本机模型只负责用角色口吻接住游客的话，不陈述事实。
- 游客音频、实时预览和字幕在本机临时处理。住客回复文本会发送到 MiniMax 合成语音。互动开始后，镜头持续寻找符合条件的合影画面，符合时就在后台生成统一风格的合照。游客说“不拍照”或“关掉摄像头”会立即停止这一过程。展台不保存游客照片或录音。

设定与事实：[四位住客](design/residents/README.md) · 规格：[v7-spec](design/v7-spec.md) · 审查记录：[第一轮](design/reviews/v7-review-1.md) · 截图：[design/screens/v7](design/screens/v7)

![门外](design/screens/v7/01-attract.png)

## 运行

| 双击 | 地址 | 用途 |
| --- | --- | --- |
| [run-cam.cmd](run-cam.cmd) | [8767](http://127.0.0.1:8767/) | 正式展出：松果 CAM 负责敲门、人数、手势和合影画面，电脑负责对白与识别 |
| [run.cmd](run.cmd) | [8765](http://127.0.0.1:8765/) | 自动彩排：四位住客依次演示完整路线，全程不采集 |
| [run-live.cmd](run-live.cmd) | [8766](http://127.0.0.1:8766/) | 备用：电脑自带的麦克风与摄像头 |
| [run-ar.cmd](run-ar.cmd) | [AR 合影模块](AR-PHOTOBOOTH.md) | 可选 Unity 三明治 AR 合影棚。使用前先停止主流程以释放松果 CAM |

展台电脑请关闭锁屏和睡眠。页面一旦被隐藏，展台会自动暂停，停止采集。

1. 松果 CAM 用 USB 数据线直连电脑，默认地址 `10.6.178.1`；换接口时用 `run-cam.cmd --host 10.6.179.1`。启动时由工作人员在终端输入板子的 SSH 口令，口令只在本次进程内使用。
2. 门外显示"正在听敲门声"后，游客在麦克风附近的桌面轻敲两下，门环会按同样的节奏回敲，然后开门。
3. 看到"轮到你啦"就直接说话，几个人可以轮流说。说"跳过"或保持安静会继续往下走。说"不拍照"或"关掉摄像头"后，本组后面每位住客都会遵守。
4. 任意一位入镜者在脸旁比 V 并保持三秒即可倒数。右上角直接显示 3 秒倒计时，倒计时期间不需要放下手。定格后先看原始合影，统一风格的合影会在后台完成后自动并排出现。跳过或生成失败仍可继续。
5. 盖章后，手账页的二维码会自动放大几秒，游客可以用手机扫码或拍照带走游玩卡（二维码只含文字）。
6. 告别、关门后回到门外。拜访过的窗户亮起住客，下一位的窗户发光。门外约 90 秒没人敲门，本组的手账自动收起。

状态可查 [本机状态页](http://127.0.0.1:8767/api/status)：`online` 表示板子已连接，`conversation: local` 表示本机对话模型就绪。首次加载模型可能要几十秒，布展时等它就绪再接待。

## 原始合影与统一风格合影

在项目根目录的 `.env` 设置 `AGENT_API_KEY`，使用[火山方舟 Agent Plan 专属密钥](https://docs.volcengine.com/docs/ark/agent-plan-personal-visual-models?lang=zh)。重启服务生效。正式模式和电脑摄像头模式的 `/api/status` 中，`seedream: true` 表示已配置密钥。默认使用 `doubao-seedream-5.5`，可用 `SEEDREAM_MODEL` 指定套餐内其他兼容模型。只调用套餐的 `/api/plan/v3/images/generations` 接口。

互动开始后，展台把符合条件的本机画面放入后台任务。定格后原片立即展示，后台完成后自动并排展示两张合影。等待时可直接继续领礼物，生成失败时仍可看原片。离开页面后两张临时图片都会清空。

进入赠礼、暂停或重置时，展台会清空两张图。已经发出的云端请求无法撤回，离开后不再展示迟到的结果。彩排使用项目自带的虚拟游客插画和四张预先生成的样片，不请求 Seedream。

## Unity AR 合影棚

队友的 Unity 6 三明治 AR 合影模块位于 [photobooth](photobooth/)，说明见 [AR-PHOTOBOOTH.md](AR-PHOTOBOOTH.md)。它与网页流程共用四个 IP 模型和松果 CAM 的本地帧桥，但摄像头仍遵守单进程独占。主流程和 Unity 合影棚不能同时直接打开同一台松果 CAM。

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

- 实时预览与合影定格分开处理。板端会遮挡检测到的旁观者脸部，仍请旁观者站在画面外。比 V 只同意本机合影，云端生成另行确认。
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


## 话题池与随机抽题

当前话题池共有 54 个青岛专属话题。第一次完整体验四位住客时，每位住客仍按原来的 `r1/r2/r3` 顺序聊天。整组完成后再次体验，才从对应住客的不少于 13 个话题中按拜访 key 固定抽取 3 个不重复 ID。题目、回答、知识卡和手账都使用同一个话题 ID，每张卡片右上角显示稳定的 `NO. xx / 54` 编号。
