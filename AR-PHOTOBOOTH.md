# AR 合影棚

队友提供的 Unity 三明治 AR 合影模块已经合并到 [photobooth](photobooth/)。它保留后景 3D 青岛 IP、中层游客画面和前景道具三个渲染层，并支持松果 CAM、电脑摄像头回退、MediaPipe 手势和 AI 风格化合影。

## 与叩门主流程的关系

- `knock/` 继续负责敲门、三轮对话、语音、手账和礼物。
- `photobooth/LocalAiServer/pineacam_bridge.py` 提供 `127.0.0.1:8768/frame.jpg`。
- `photobooth/UnityApp/` 是独立的 Unity 6 AR 合影应用。
- 两个应用不能同时直接打开同一台松果 CAM。正式接入时应使用分时交接，或者让主流程提供统一帧流。

Unity 工程目前未改变主网页的免鼠标流程。主网页已经有自己的三秒比耶拍照、原始合照和后台统一风格合照。Unity AR 适合在合影环节作为全屏沉浸式拍照端使用。

## 启动顺序

1. 先关闭 `run-cam.cmd`，释放松果 CAM。
2. 在 `photobooth/LocalAiServer/` 启动 `start_pineacam_bridge.bat`。
3. 用 Unity `6000.0.85f2` 打开 `photobooth/UnityApp/`，运行 `SandwichDemo.unity`。
4. Unity 未连接桥时会按交付包配置处理本机摄像头回退。按 `C` 可以手动切换来源。

首次打开 Unity 前，按照 [photobooth/README.md](photobooth/README.md) 下载 MediaPipe 0.16.3 的本地包到 `photobooth/downloads/`。该下载包被 Git 忽略，不会进入仓库。

## 手势

- ✌️ 任意一位游客比耶超过 3 秒，右上角倒数 3 秒并拍照，倒计时期间保持手势。
- 🤲 掌心托举当前 3D IP。
- ✋ 挥手切换当前 AR IP。
- 👍 切换实景直出、2D 涂鸦和 3D 毛绒合影风格。

## 输出和隐私

AI 服务使用 `photobooth/LocalAiServer/` 的原子输出约定。抓拍和游客画面只在当前流程内存中处理，输出目录默认只保留 `.gitkeep`。密钥放在本机 `.env`，不要提交。
