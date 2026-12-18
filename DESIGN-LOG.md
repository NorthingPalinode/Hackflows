# 设计记录

## 共同基准

采用用户提供的青岛盲盒屋概念、已确认的红砖门廊和纸票设计。保留暖黄门灯、贝壳门环、青岛门牌以及朱红与墨绿的票面。参考 [WCAG 目标尺寸](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html)，整扇门可供触碰。原生按钮有按压和键盘反馈。图标用 Lucide Static 1.94.0，许可证随图标保留。

## 四个角色

原始设计图、GLB、打印文件仍保留在 [ip设计参考](ip设计参考)。实时镜头读取四个原始 GLB，使用 Three.js。骨骼驱动酿酒师的手臂和头部，阿白各部件分开做动作。海豹道士和五月的风原文件是整体网格，用位置权重驱动衣袖、头部和螺旋。WebGL2 不可用时回退到同一模型的透明本地渲染。背景延展见 [场景说明](design/mockups/scenes.md)。

## 九段体验更新

按用户提供的九段动画清单拆开出场和招呼，增加倾听、回应、合影、送礼后告别和回屋。取消游客端设备启动按钮，保留识别状态、麦克风就绪反馈、左右站位和三秒确认圈。横屏投影与竖屏展台使用相同流程。真实动作以设备就绪后开始计时。

- [敲门](design/screens/visit/01-door.png) · [倾听](design/screens/visit/01-listen.png) · [同框](design/screens/visit/01-pose.png)
- [道士回应](design/screens/visit/02-answer.png) · [合影确认](design/screens/visit/02-offer.png) · [倒计时](design/screens/visit/02-countdown.png) · [赠礼](design/screens/visit/02-ticket.png)
- [酿酒师](design/screens/visit/03-intro.png) · [五月的风](design/screens/visit/04-action.png)

彩排同框使用 [三位虚构成年游客插图](web/scenes/rehearsal.png)，由图像生成工具按青岛红瓦海湾、三人并肩、脸旁比 V 的陶偶风格绘制。仅在彩排和自动化测试中使用此图。实机前台从门口开始持续显示镜头小窗，邀请阶段切换到同框大图。预览和定格都使用相同画布，保留画面边缘，角色在右侧，倒数移到右上角以免遮脸。

## 语音

本轮切换为 NextRouter 的 eleven_v4。四位角色独立音色，只在制作阶段发送固定台词。已合成并校验 58 句，平台剩余额度不足，另外 78 句和临场自由回答以字幕呈现。旧配音和本地语音合成均不再作为回退。[四人邀请试听](design/eleven-v4.wav) · [当前素材清单](web/voices/eleven/cast.json)。


## 合影与多人

用单人、双人和三人站位分别控制人数反馈。手势要在脸旁保持三秒，每个确认圈独立计时。未确认前可实时调整站位，无法定格或保存，已确认的朋友可先放下手。预览画面中每位角色只需绘制一次固定姿势，游客部分接收连续新帧。图像中断时不使用旧帧完成倒数，遮挡范围发生变化时重置同意状态。


## 连续预览复验

用同一位住客和三人插画模拟 USB 逐帧输入，检查 [门口小窗](design/screens/live/door-1280.png)、[邀请](design/screens/live/invite-1280.png)、[确认](design/screens/live/offer-768.png)、[倒数](design/screens/live/countdown-390.png) 和 [平板票码位置](design/screens/live/ticket-768.png)。这些是本机浏览器测试截图，没有使用真人影像。
