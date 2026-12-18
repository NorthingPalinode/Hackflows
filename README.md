# 叩门有礼 · 青岛

在门前轻敲两下，和一位青岛住客聊一句，合影、收下电子纪念票。每轮接待 1 至 3 人，一组只遇见一位住客。游客全程无需点鼠标或打开设备权限。

[18 秒角色回话](design/replies.wav) · [完整对话试听](design/dialogue.wav) · [试听台词和实测范围](design/dialogue.md) · [原配音](design/cast.wav) · [自动彩排录像](design/rehearsal.mp4) · [三人合影示意](design/screens/visit/02-countdown.png) · [成票](design/screens/visit/01-ticket.png) · [现场脚本与验收](PRODUCT.md) · [视觉规范](DESIGN.md)

## 开场

| 双击文件 | 本机入口 | 用途 |
| --- | --- | --- |
| [run-cam.cmd](run-cam.cmd) | [8767](http://127.0.0.1:8767/) | 松果 CAM 麦克风、镜头和板上识别，电脑负责画面、对话和播放声音 |
| [run.cmd](run.cmd) | [8765](http://127.0.0.1:8765/) | 自动彩排，四位住客依次演示。用三人插图和虚构回答，全程不采集 |
| [run-live.cmd](run-live.cmd) | [8766](http://127.0.0.1:8766/) | 可选的电脑自带麦克风与摄像头模式，需要系统允许桌面应用使用设备 |

建议双击启动。脚本用单独的 Edge 或 Chrome 展台配置打开页面，允许本页直接播放声音。普通浏览器标签可能因自动播放限制而静音。启动器复用同版本同模式的本机服务。现场只保留一个展台窗口，避免多个窗口抢占设备。窗口隐藏、F1 暂停或关闭会取消采集。若后台进程仍在，回到启动终端按 Ctrl+C 结束它。

1. 松果 CAM 通过 USB 数据线直连电脑，先退出占用摄像头或麦克风的板上程序。默认地址为 `10.6.178.1`，可用 `run-cam.cmd --host 10.6.179.1` 指定另一条 USB 接口。没有现成服务时由工作人员在本机终端输入 SSH 口令，仅在本次进程内使用。首次连接在 `.local/known_hosts` 固定公钥。若密钥变化，先核对实体设备。
2. 等左上角出现“正在听敲门声”。面对镜头站在画面中间，在麦克风附近的桌面轻敲两下，间隔约 0.2 到 0.8 秒。请勿敲击板子。数字住客出门，按前排人数打招呼。单人站在中间时，如果画面里出现稳定、明确的颜色，还可能听到一句与红、蓝、绿或金黄有关的招呼。
3. 看到“轮到你啦”就直接说话，几个人请轮流说。说“跳过”或保持安静都会继续。倾听时说“不拍照”可直接跳过邀请，说“关掉摄像头”可跳过本轮余下的镜头互动。角色会针对这一轮回答接一句话。
4. 合影完全自愿。邀请结束后，每位想入镜的朋友都在自己脸旁比 V，持续三秒。屏幕上的圈按镜像方向显示，三人分别对应左、中、右。全员同意后显示实时同框，约六秒整理姿势，再倒数五秒定格。多人不必在同一时刻举手。有人加入或离开可能触发重新确认。不想拍照无需做动作。画面停滞或有人进出时倒计时会中断。恢复后会重新留出摆姿势的时间。
5. 由一位朋友完成专属动作。酿酒师握拳、阿白摊手、道士推掌后停住、五月的风先挥手再停掌。看到数字后保持三秒。无响应也会继续。可用手机拍下票面，或扫描离线文字码读取寄语与票号。二维码不含照片和下载链接。
6. 告别、回屋、关门后回到待机。状态可查 [本机状态页](http://127.0.0.1:8767/api/status)。`online` 表示板子连接，`conversation: local` 表示对话模型就绪。首次加载显卡内核可能要几十秒，布展时建议等 `conversation` 变为 `local` 再接待。预热期间能使用已配音的常见回答。没有前台页面时 `sensor` 应为空。

## 工作人员操作

| 快捷键 | 用途 |
| --- | --- |
| F1、Esc | 打开说明并暂停。Esc 关闭弹窗或取消当前一轮、清空未保存合影 |
| 空格 | 门外每次敲一下，倾听或合影时跳过，赠礼时模拟完成动作 |
| ←、→ | 使用住客的两条预设回答之一 |
| B、M、S | 集票册、声音开关、将当前票面或已确认的合影保存到电脑 |
| 1 至 4 | 仅彩排，依次指定啤酒小人、海鸥阿白、海豹道士、五月的风 |
| D | 仅彩排，切换自动演示和手动体验。手动体验提供两种回答，跳过摄像头 |

也可以用 [海豹道士彩排](http://127.0.0.1:8765/?ip=taoist) 或 [手动体验](http://127.0.0.1:8765/?mode=manual)。彩排票不会写入正式集票册。板子断线时展台会明确标为自动彩排，下一轮再尝试连接。合影出错直接发电子票。ESP32、舵机、实物出货尚未接线，所有票的 `delivery` 都是 `digital_only`。

## 现场数据

- [松果 CAM 官方资料](https://github.com/TheNight-Watch/pineacam-docs) 对应本机核对版本 `5b67be6`。工作程序通过 SSH 临时运行，不安装常驻服务，不改固件。设备独占时保留官方 busy 标记，任务结束释放。板端只回传人数、可选颜色类别和手势进度，未全员同意合影前不传图片。单人颜色只用这一次，不放入集票册。实时取景只在同一台电脑的本地页面显示。
- 敲门阶段板上分析音量。倾听阶段的短时音频经 USB 送到电脑内存，用 Silero VAD 和 SenseVoice 识别普通话，常见话题优先使用已配音台词。多人分别说出熟悉的目的地、食物、祝福对象时，本机把几个要点串成一句，其他内容交给本机 Qwen。自由回复通过 ZipVoice 和 Vocos 朗读，音色只参考住客自己的合成配音。模型使用环回地址、随机端口和临时访问令牌。不会把访客声音、转写、照片转发给外部服务。
- 仅按位置、相对大小和稳定度估算前排人数，不识别身份或年龄。单人问候取脸部下方的小片色块，多帧稳定、与背景区别明显时才使用。侧后方检测到的旁观者脸部会遮挡，检测可能漏人。请把排队区设在镜头外，逆光或多人重叠时暂停。单麦克风无法可靠分开同时讲话的人。
- 展示页只在内存中保留当下画面。合影定格 16 秒后清除，非主动保存不会放入集票册。手动保存到电脑的文件由工作人员管理。浏览器本地为每个住客保存最近一张正式票，只含固定寄语、类别、日期、票号及互动方式。状态接口不返回访客照片、录音或对话正文。

## 在新电脑准备

Windows x64，Python 3.12，Edge 或 Chrome。保留 `ip设计参考` 下四个 GLB 的原始文件名和整套 `web` 素材。只彩排用 Python 标准库即可。

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe tools\prepare_models.py --board-only
.\run-cam.cmd
```

支持 NVIDIA 独显的展台可以将准备命令改为 `tools\prepare_models.py --board-only --accelerate`，下载 Vulkan 运行库与可选的 Qwen3 4B Instruct。运行时按可用显存选择本机模型。`dialogueEngine` 为 `vulkan-4b` 表示大模型已预热，`vulkan-2b` 或 `cpu-2b` 表示使用轻量 Qwen3.5 2B。如需要给投影或其他应用预留显存，在启动前设置 `$env:KNOCK_CPU_ONLY='1'`，现有进程需要退出再启动才会变化。

可选的电脑摄像头模式改用 `requirements-live.txt` 和 `tools\prepare_models.py --dialogue`。所有下载都在首次准备时进行，校验散列后存入 `.local/models`。本机模型和依赖已经装好时无需重装。开发环境包含截图、配音和测试工具。

```powershell
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
.venv\Scripts\python.exe tools\prepare_models.py --dialogue --voices
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe tools\graphics\screens.py
.venv\Scripts\python.exe tools\graphics\record.py
```

WebGL 与二维码模块已放在 `web/vendor`。仅重新构建时运行 `npm.cmd ci --prefix tools/graphics` 和 `node.exe tools/graphics/vendor.mjs`。

## 板端与配音复验

先用 F1 暂停展台，再运行下面三项。脚本只使用公开样本和预制声音，首次下载样本需联网。最后一项在开发板上用合成输入替换了麦克风和镜头，可验证数据格式、板端推理和 USB 链路，不能代替真人验收。

```powershell
.venv\Scripts\python.exe tools\check_cam.py
.venv\Scripts\python.exe tools\check_group.py
.venv\Scripts\python.exe tools\check_stream.py
```

[NextRouter 模型清单](https://credits.next-router.org/guide/resources) · [语音接口](https://labs.openai-next.com/models/qwen3-tts-flash) · [音色说明](https://help.aliyun.com/zh/model-studio/qwen-tts-voice-list)

92 句固定台词通过 NextRouter 的 Qwen3‑TTS‑Flash 预先合成。音色分配为啤酒小人 Ethan、阿白 Momo、海豹道士 Eldric Sage、五月的风 Maia。清单和校验值在 [cast.json](web/voices/cast.json)。现场无需平台密钥。16 句颜色问候和临时生成的自由回答，均由 [ZipVoice](https://github.com/k2-fsa/ZipVoice) 在本机参考这四套合成配音制作，实际语气、音高和读音会有细微差异。单独运行 `tools\cast.py` 只报告台词数量。制作新固定配音时，`--render` 才会提示输入密钥、发送缺少的剧本句子并消耗额度，`--publish` 在本地检查缓存后发布。旧的 VITS 工具只输出到 `.local` 供试听。


`tools\greetings.py` 只在本机用预先合成的角色音频制作颜色问候，试听文件放在 `.local/greetings`。改变文案时用 `--line gull-red` 这类参数指定要重录的句子，试听后加 `--publish`，对应记录见 [greetings.json](web/voices/greetings.json)。

在 Windows 已安装普通话系统声音的前提下，运行 `tools\check_dialogue.py` 可复验四段合成来访者对话，附加 `--board` 会把同样的合成语音通过 USB 测试接口送到板子，再传回识别。此测试会单独载入本机模型，建议先退出占用显存的展台服务。样本及结果在 `.local/dialogue-check`，测试脚本不会从麦克风取样。
