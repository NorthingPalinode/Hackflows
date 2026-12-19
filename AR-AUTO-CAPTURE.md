# Hackflows AR 自动采集优化版

这个目录是路演正式版的隔离优化副本。正式版 `D:\agent_project\Hackflows` 和桌面上的 `Hackflows-正式采集.cmd` 不会被此版本覆盖。

## 启动

双击桌面上的 `Hackflows-AR自动采集.cmd`。它会加载当前 Windows 用户的 DPAPI 加密 CAM 密码，启动本地 AI 服务，打开 Unity 6 AR 工程（检测到编辑器时），再启动 `--board --servo-port COM5` 采集服务。

仓库内也提供 `run-ar-capture.cmd`，它设置 `HACKFLOWS_AUTO=1` 和 `HACKFLOWS_AR=1`，浏览器会打开带自动模式标记与 AR 合影标记的 URL。演示模式会按 3 秒自动推进，采集模式仍由真实敲门、语音和手势传感器确认。

## 合影行为

网页合影阶段会先读取 `photobooth/LocalAiServer/output/latest_photo.png`。Unity AR 直接成片后会被网页展示，等待窗口没有拿到 Unity 成片时会回到原有 CAM 合影流程。Unity 工程默认把直接 AR 成片原子写入该文件。

Unity 优先尝试 PineaCam。主采集流程占用松果 CAM 时，Unity 会自动回退到本机摄像头，避免两个进程抢占同一设备。

## 检查

- `py -m compileall -q knock tools`
- `node --check web/room.js`
- Unity 工程版本为 `6000.0.85f2`

Unity 编辑器未安装时，桌面脚本仍会启动采集网页，使用网页内置合影回退，不会影响正式版脚本。