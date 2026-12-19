# AR 合影子系统

这是合并进 Hackflows 的 Unity 6 三明治 AR 合影包。完整交付说明位于 [SANDWICH_AR_QUICKSTART.md](SANDWICH_AR_QUICKSTART.md) 和 [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md)。

目录分工如下。

- `UnityApp/` 是 Unity `6000.0.85f2` 工程，包含四个青岛 IP、三层 AR 合成、MediaPipe 手势和拍照流程。
- `LocalAiServer/` 是本机 FastAPI 生图服务与松果 CAM 视频桥。
- `tests/` 是该子系统的独立测试。

本目录不保存密钥或游客照片。MediaPipe `.tgz` 下载包放在 `downloads/`，该目录已加入忽略规则。主流程和 AR 工程不能同时直接占用同一台松果 CAM，接入方法见根目录 [AR-PHOTOBOOTH.md](../AR-PHOTOBOOTH.md)。
