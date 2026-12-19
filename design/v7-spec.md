# v7 实现规格（所有子 agent 共用）

目标：把 `design/residents/` 的四位住客设定和 `design/mockups/qingdao-v2/` 的视觉方案，做成真正能在展台上运行的作品，品质对标全国大赛一等奖。

- 展台：用户的笔记本，2560×1600，16:10，系统缩放 150%，Edge 全屏后的 CSS 视口是 1707×1067。
- 主模式：松果 CAM 板（`run-cam.cmd`，端口 8767）。
- 彩排模式：`run.cmd`，端口 8765，不采集，自动演示完整流程。
- 角色**只显示文字，不配音**，ElevenLabs 和 Qwen-TTS 都不在运行时使用。可以保留音效：敲门、开门、翻卡、盖章、快门。

## 体验流程（每位住客约 4 分半）

1. **门外待机**：青岛老楼，四扇窗里各有一位住客的剪影。游客敲两下桌面（板上识别声音），彩排时自动敲。
2. **开门出场**：镜头推向门，门开、透出光，转到住客的世界。住客入场后先按人数打招呼（单人用 `hello`，两人 `pair`，三人 `trio`；有人引荐时用 `from.<上一位>`），再说 `intro`。
3. **聊三轮**：每轮的顺序是"提问 → 游客说话（实时显示听到的字）→ 住客接一句 → 讲知识点并弹出知识卡"。其中一轮是猜谜。
4. **专属动作**：先讲 `action.story`，再给手势提示，配进度环。识别成功播放 `reward` 和 `encore`，未识别播放 `action.miss`。
5. **合影**。互动开始后持续寻找合适画面。任意一位游客在脸旁比 V 超过 3 秒即可触发右上角 3 秒倒计时，期间保持手势，定格后先展示原片。后台使用游客画面与当前住客参考图生成统一风格合影，并与原片并排展示。游客说过"不拍照"或"关掉摄像头"就跳过。
6. **盖章**：青岛手账翻开，盖上这一站的红章，配游玩卡和二维码（二维码只含离线文字）。
7. **引荐与告别**：按环形顺序引荐下一位（`refer.<下一位>`），说 `goodbye`，门关上，回到门外。拜访过的窗户亮起彩色住客并盖小章，下一位的窗户发光。
8. **集齐四位**：最后一位说 `finale`，打开整本手账：一张路线地图、四个章、总二维码。

### 环形顺序与会话

- 环：`gull → wind → taoist → brewer → gull`。
- 一组游客 = 一个会话（session），记录见过谁、盖了哪些章、收了哪些知识卡。
- 第一次敲门随机挑住客；之后优先挑环上的下一位，见过就继续往后找。
- 第二位住客起，省掉"怎么说话、怎么比 V"这类教学提示。
- 会话何时结束：
  - 集齐四位、结尾页展示完；
  - 或者回到门外后约 90 秒没人敲门；
  - 或者工作人员按 Esc。
- 结束后清空本组的足迹和手账。

## 三条回答路径（每轮）

1. **命中本轮关键词**：回复对应的固定台词（见各角色 `.md` 的分支表，原有 `knock/lines.py` 的 `talk_*` 关键词继续沿用）。
2. **自由回答**：由本机模型（`local_chat.py`）用角色口吻接一句，不超过 22 字，**禁止陈述任何事实、年份、地名介绍**。模型失败或超时（约 6 秒）时，改用这个角色的通用接话池。每个角色 6 句，按开心、提问、难过、听不懂分类，由后端 agent 按角色口吻写好，同步写进对应的 `.md`。
3. **沉默或说"跳过"**：不接话，直接讲知识点。

另外三条规则：

- **猜谜轮**：从识别出的文字里提取阿拉伯数字或中文数字（如"一百二十""一千一百多"），按区间挑回复。无数字时走"没有数字"分支。
- **任何一轮**说"不拍照"或"关掉摄像头"，处理方式和现有逻辑一致。
- **知识点永远是固定台词**，屏幕同时弹出知识卡。

## 知识卡（每位住客 3 张，共 12 张）

| 卡 ID | 出现时机 | 内容要点 | 插画 |
| --- | --- | --- | --- |
| gull-1 | 第一轮知识点 | 油条是栈桥海鸥最常见的口粮（G6） | 海鸥在空中接住抛起的油条块 |
| gull-2 | 第二轮 | 小青岛原名"青岛"，城市因它得名，又叫琴岛（G8、G9） | 小青岛与白色灯塔（已有） |
| gull-3 | 第三轮 | 1994 年开始喂鸥，从两千多只到十多万只（G4、G5） | 红嘴鸥飞过回澜阁（已有） |
| wind-1 | 第一轮 | 五四广场：地铁 2/3/8 号线五四广场站，海边就是广场（W6） | 黄昏的五四广场与海 |
| wind-2 | 第二轮 | 1919 年五四运动；雕塑 1997 年落成，高 30 米、500 余吨（W1–W3） | 红色螺旋雕塑特写 |
| wind-3 | 第三轮，选"海" | 2008 年奥运帆船比赛在青岛举办（W5） | 奥帆中心帆船（已有） |
| wind-3h | 第三轮，选"老房子" | 八大关十条路以关隘命名，万国建筑（W7） | 八大关红瓦别墅与林荫路 |
| taoist-1 | 第一轮（`r1.fact2`） | 斑海豹是国家一级保护动物（T6） | 斑海豹趴在海边礁石上 |
| taoist-2 | 第二轮 | 《聊斋志异·崂山道士》王生学穿墙（T4） | 古装书生一头撞上墙的诙谐场面（无文字） |
| taoist-3 | 第三轮 | 巨峰 1132.7 米，海岸线第一高峰（T1、T2） | 云海之上的崂山巨峰与大海 |
| brewer-1 | 第一轮 | 青岛话：喝叫"哈"，蛤蜊叫"嘎啦"（B6） | 一盘辣炒蛤蜊与海边小桌（不出现酒） |
| brewer-2 | 第二轮 | 1903 年建厂，1906 年慕尼黑金奖（B1、B2） | 红砖老厂房外景（已有） |
| brewer-3 | 第三轮 | 1991 年首届啤酒节，每年七八月（B7） | 夏夜节庆灯串与人群剪影（不出现酒和商标） |

知识卡字段：`kicker`（如"青岛小知识 · 栈桥 2/3"）、`topicNo`（稳定的 `01`–`54` 编号）、`big`（大字，如"1994"）、`unit`（如"年冬天"）、`title`、`body`（不超过 60 字）、`source`、`art`。前端把编号显示在卡片右上角。

## 后端 ↔ 前端接口约定

保持现有安全约束：只在本机回环地址监听，检查 Origin 和 Content-Type，限制请求体大小，CSP 不变。版本号改为 `APP = "knock-qingdao-v7"`。

### 静态资源

`knock/__main__.py` 改为**安全地托管 `web/` 下全部静态文件**：只认白名单里的扩展名，规范化路径，禁止 `..`，不支持目录列表。这样前端增删文件时不用改后端。`/models/<key>.glb` 照旧映射到 `ip设计参考`。

### `GET /api/status`

```json
{"app":"knock-qingdao-v7","mode":"demo|board|desktop","online":true,"conversation":"local|warming|off",
 "script": { "<key>": ResidentScript, ... }, "ring": ["gull","wind","taoist","brewer"]}
```

`ResidentScript` 由 `knock/script.py` 提供，内容逐字取自 `design/residents/<key>.md`：

```json
{"key":"gull","name":"海鸥阿白","place":"栈桥 · 回澜阁","gesture":"palm","prompt":"张开手，托住油条",
 "lines":{"hello":"…","pair":"…","trio":"…","intro":"…","from.wind":"…","invite":"…","action.story":"…","action":"…",
          "reward":"…","encore":"…","action.miss":"…","goodbye":"…","finale":"…","refer.wind":"…", "ack.happy.0":"…"},
 "rounds":[{"id":"r1","kind":"branch","ask":"…","card":"gull-1"}, {"id":"r2","kind":"quiz","ask":"…","card":"gull-2"}, …],
 "cards":{"gull-1":{"kicker":"…","big":"…","unit":"…","title":"…","body":"…","source":"…","art":"/art/v7/cards/gull-1.webp"}},
 "stamp":{"ring":"栈桥 · 回澜阁 · 飞羽","icon":"pavilion|spiral|peak|mug","gift":"栈桥飞羽",
          "where":"…","how":"…","when":"…","tip":"…","walk":"…"},
 "relay":{"phrases":{"talk_seafood":"想带海鲜去野餐", …},"names":{"wind":"那阵红风", …},"reactions":["{name}说，{you}{phrase}？…", …]}}
```

游玩卡字段（v7.1 起严格按语义）：`where` 真实去处，`how` 交通，`when` 最佳季节或时段，`tip` 小贴士，`walk` 真实的邻近去处。手账、印章、游玩卡只写真实地名（崂山是"崂山风景区 · 太清 / 巨峰"）；虚构的"海边晒阳石"只出现在住客自我介绍里。`relay` 是"传话"素材，前端不需要使用，服务器已在 `party` 里拼好整句。

### `POST /api/action`

请求体为 `{"id":visitUUID,"session":sessionUUID,"action":…, …}`，所有动作都带 `session`。

| 动作 | 额外字段 | 返回 |
| --- | --- | --- |
| `listen` | — | 板上等待敲门，返回 `{"event":"open","resident":k,"from":上一位或null,"entry":"microphone","first":bool,"session":{"noCamera":bool,"noPhoto":bool}}`。同一个拜访 id 已开过门时直接返回同一位，不再监听。本组四位都见过时立即返回 `{"event":"unavailable","complete":true,"session":{"met":[…],"cards":[…],"noCamera":bool,"noPhoto":bool}}` |
| `tap` / `demo` | `resident?`（仅彩排可指定） | 同上；彩排或手动敲门。同一个拜访 id 重复调用返回同一位 |
| `party` | — | `{"event":"group","count":0..3,"opening":{"id":"pair","text":"…"},"relay":{"text":"…"}或null,"session":{"noCamera":bool,"noPhoto":bool}}`；`opening` 由服务器按人数和引荐来源选好；同一次拜访重复调用返回同一结果。会话已关摄像头、彩排或设备离线时不做人数检测，`count` 为 0，照样返回开场白和传话，所以前端**总是**调用 `party` |
| `talk` | `round`: 0/1/2 | `{"event":"answered","round":r,"heard":["…"],"path":"branch\|quiz\|free\|silent","reply":{"id":"talk_seafood"\|null,"text":"…"},"verdict":"close\|low\|high\|right\|near\|null","facts":[{"id":"r1.fact","text":"…"}],"card":"gull-1"}`，或 `{"event":"declined","noCamera":bool,"noPhoto":true,"session":{"noCamera":bool,"noPhoto":bool}}` |
| `gesture` | — | `{"event":"done"}` 或 `{"event":"timeout","seen":bool}` |
| `booth` | — | 与现有合影流程相同 |
| `shutter` | — | 结束取景。只为本轮已确认且已送达前端的最新有效帧保留一次性摘要，最长 25 秒。返回 `seedream` 表示是否可选云端合影。 |
| `stamp` | — | `{"event":"stamp","stamp":{"resident":k,"code":"QD-XXXXXX","date":"2026-12-19","note":"寄语","response":"hand\|skip\|demo"},"session":{"met":[…],"cards":[…],"noCamera":bool,"noPhoto":bool},"next":k或null,"finale":bool}`，同一次拜访重复调用返回同一个章 |
| `reset` | — | 清空本会话 |
| `talk` 手动选择 | `round` 和可选的整数 `choice` | `0`、`1` 取本轮 `rounds[round].choices` 里的左右选项，`2` 跳过。三个值都不采集声音，返回同上。省略 `choice` 时彩排走示范回答，实机听游客说话。 |
| `outside` | — | 回到门外时发送，返回 `{"event":"outside"}`。沿用本组 `session`，可带下一次拜访的新 `id`。从回到门外开始计时，重复发送不续期，90 秒没有敲门则清空本组。 |
| 倾听反馈（`GET /api/feedback/<visitId>`） | — | `talk` 期间随 `heard` 返回 `level`，取值 0 到 1，表示当前音量。结束或取消后清除字幕和音量。 |

### `POST /api/seedream`

前端在互动期间自动提交 `id`、`session`、`consent: true` 和后台取景得到的 `jpeg`（Base64），游客无需点击按钮。后台验证会话、隐私选择和帧摘要，按当前住客选择参考图。响应为不缓存的图片，失败时保留本地原片。彩排、纯机关联调、普通预览和没有任何一位游客确认的帧均不能发起生成。

### v7.1 会话语义（后端已实现）

- **会话级隐私**：任何一位住客那里说过"不拍照"，本组 `noPhoto` 变为 true；说过"关掉摄像头"，`noCamera` 和 `noPhoto` 都变为 true。之后所有住客都遵守：`view` 返回 `unavailable`，`party` 不做人数检测，`gesture` 在 `noCamera` 时返回 `consent_required`，`booth` 返回 `consent_required`。标记出现在 `open`、`party`、`declined`、`stamp.session` 和 `view` 的 `unavailable` 里，字段名统一为 `session.noCamera`、`session.noPhoto`，只会从 false 变 true，`reset` 或会话过期后清空。
- **"见过"的定义**：开门（`open`）只是选定住客；收到这次拜访的 `party`、`talk`、`gesture`、`booth` 或 `stamp` 才记进 `met`。同一个拜访 id 重复 `listen`/`tap`/`demo` 返回同一位。换新 id 开门时，本组开过门却没进入的旧拜访作废（之后用旧 id 请求得 400），它的住客不会被跳过，`from` 只引用真正见过的住客。
- **传话**：会话只记下上一位住客命中的固定分支标签（优先 `talk_*`），不存原话。下一位的 `party` 返回 `relay.text`，前端在开场白之后、`intro` 之前显示；没有可转述的标签时为 null。
- **预览断开**：动作开始时如果本拜访的预览已断，服务器关闭它，改用板子直连采集，不再返回 `unavailable`。前端收到 `/api/view` 的 `closed` 后可以重新请求 `view`。
- **门外准备**：新拜访的 `view` 会释放本组上一位的预览和正在收尾的采集，不再因此返回 409；预览线程等板子空出来（最多约 6 秒），`view` 本身立即返回，前端可以马上开始 `listen`。
- **本机模型守护**：模型进程退出或连续 3 次健康检查失败时，后台按 2、5、15、30、60 秒退避重启；期间 `dialogueEngine` 为 `restarting`，自由回答走通用接话池，不阻塞请求。

- 彩排模式下，`talk` 用每位住客预设的示范回答（每轮一条），后端在 `script.py` 里写好 `demo` 字段，走真实的分类流程。三轮要尽量覆盖到命中关键词、猜谜和自由回答三条路径；自由回答用预写好的 `demoReply`，不调用模型。

### `GET /api/feedback/<visitId>`

保留现有字段，`talk` 时新增 `"heard":"实时识别的文字"`（最多 30 字，清洗规则同 `dialogue.clean`）。前端用它做"正在听"的实时字幕。只在本机屏幕上显示，不写日志，不保存。

## 前端要求（`web/`）

- 视觉以 `design/mockups/qingdao-v2/index.html` 和它的截图为准。在此基础上提升精致度：
  - 动效：门推近、门开透光、角色入场、对白逐字出现、知识卡滑入后飞进右上角手账、印章压下晕开、窗户亮起；
  - 光影、字体排印和节奏。
- **角色用 3D 实时渲染**：沿用并升级 `web/actor.js`，加载 GLB。
  - 每个世界单独打光，主光方向和色温匹配底图：栈桥是清晨暖白，五四广场是晚霞橙紫，崂山是晨雾冷青，老厂房是琥珀暖光；
  - 加接地阴影、待机呼吸、说话时的轻微动作，以及动作环节的表演；
  - WebGL 不可用时，退回 `web/portraits/*.png`。
- 场景底图放在 `web/art/v7/{facade,gull,wind,taoist,brewer}.webp`，知识卡插画放在 `web/art/v7/cards/<卡ID>.webp`。先用现有占位图，美术 agent 会用高清版覆盖，文件名不变。
- 字体：标题和对白用 Noto Serif SC（本机已装，系统字体名 "Noto Serif SC"），界面文字用 Noto Sans SC，游客纸条用手写体。手写体要做成本地 woff2 子集（马善政，OFL 许可），放在 `web/fonts/`，不依赖网络。
- 对白停留时间 = max(2.8 秒, 1.2 秒 + 每字 0.2 秒)。逐字出现约每秒 30 字。
- 工作人员按键保留：F1 说明、Esc 重置、空格敲门或跳过、←/→ 手动选回答、B 手账、M 声音、1–4 指定住客（仅彩排）、D 切换自动或手动（仅彩排）。另外支持 `prefers-reduced-motion`。
- 页面隐藏或暂停时取消采集（沿用现有逻辑）。合影、动作、倾听的隐私提示保留，但要做得轻巧不啰嗦。

## 文件归属（防止互相覆盖）

| 负责人 | 可以修改的文件 |
| --- | --- |
| 后端 agent | `knock/**`、`tests/test_visit.py`、`tests/test_station.py`、`tests/test_models.py`、`tests/test_preview.py`、`tools/*.py`（不含 `tools/graphics`）、`requirements*.txt`、`run*.cmd`、`design/residents/*.md`（只追加通用接话和示范回答） |
| 前端 agent | `web/**`（不含 `web/art/v7`）、`tests/test_browser.py`、`tools/graphics/**` |
| 美术 agent | `web/art/v7/**`、`design/mockups/qingdao-v2/art/**` |
| 主控（Claude） | `README.md`、`PRODUCT.md`、`DESIGN*.md`、`design/v7-spec.md`、git 提交与推送 |

- 只有主控可以连接松果 CAM 板：板子同一时间只能被一个进程占用，子 agent 不要运行 `run-cam.cmd` 或 `tools/check_*.py`。
- 子 agent 不要提交 git。


### 话题池与随机抽题

每位住客拥有不少于 13 个与青岛有关的 authored 话题。第一次完整项目体验沿用 `rounds` 的原始三题顺序。整组完成后，第二次及以后才在一次拜访开始时按稳定 key 固定抽取 3 个不重复 ID，前端只展示这次拜访的题目，不能用 `rounds` 覆盖已选结果。54 个话题使用稳定的 1–54 编号，知识卡和手账卡片右上角显示编号。
