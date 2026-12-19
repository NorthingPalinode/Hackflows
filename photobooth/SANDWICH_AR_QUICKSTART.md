# 《城市IP敲门屋》三明治 AR 实时模块快速上手指南（UX · DX · AX）

本模块实现 **「后景 3D 场景/IP → 中间实时抠图真人 → 前景 3D 飘浮道具」** 的 URP 三明治 AR 合成管线，适配 **Unity 6000.0.85f2 + URP 17.0.4 + InputSystem 1.20.0 + `com.github.homuler.mediapipe` 0.16.3**，开箱即用，严禁直连 PineaCam 开发板 SSH。

---

## 一、30 秒快速体验（UX / 现场操作员）

1. **打开工程**：使用 **Unity 6000.0.85f2**（切勿升级）打开本仓库的 `photobooth/UnityApp`。
2. **可选启动 PineaCam 视频桥**：如需接入 USB 开发板摄像头，先双击 `photobooth/LocalAiServer/start_pineacam_bridge.bat`（监听 `http://127.0.0.1:8768/frame.jpg`）；未启动时会自动在 **1.5 秒** 内无感退回本机摄像头。
3. **一键建场景**：在 Unity 顶部菜单栏点击：
   > **`QingdaoDoorHouse` → `Create Sandwich AR Demo Scene`**
   - 自动给空的 Layer 8 / 9 / 10 命名为 `IP_Behind` / `IP_Person` / `IP_Front`；
   - 自动生成材质 `Assets/Materials/M_PersonCutout.mat`；
   - 自动生成并保存 `Assets/Scenes/SandwichDemo.unity`。
4. **点击 Play**：立刻看到 **青岛复古木门框（后景）→ 实时抠图游客（中层）→ 飘浮 3D 祥云与气泡（前景）** 的立体层次与底部合规标识栏。

---

## 二、现场调试热键一览（兼容 Unity 6 InputSystem）

| 热键 | 功能说明 | 现场典型用途 |
| :---: | :--- | :--- |
| **`C`** | 切换视频源（PineaCam HTTP 桥 ↔ 本机 WebCam） | 拔插开发板或演示备机摄像头时一键切换 |
| **`B`** | 切换抠图模式（MediaPipe CPU 真抠图 ↔ 柔和椭圆兜底） | 对比真实抠图效果，或极端逆光环境临时应急 |
| **`M`** | 开关水平镜像（默认开启） | 游客照镜子般自然摆姿势 |
| **`F`** | 画面与蒙版同步上下翻转（`Shift + F` 仅翻转蒙版 Y） | 某些摄像头倒装时一键校正 |
| **`G`** | 开关黑白蒙版调试视图 | 现场校准灯光与抠图阈值 |
| **`[` / `]`** | 降低 / 提高抠图阈值（步进 `0.03`，范围 `0.05~0.95`） | 强背光略调高，暗环境略调低 |
| **`P`** | 咔嚓保存三明治实时合影 PNG | 原子写入 `LocalAiServer/output/sandwich_capture_YYYYMMDD_HHMMSS.png`（**绝不覆盖 `latest_photo.png`**） |
| **`H`** | 隐藏 / 显示左上角调试栏 | 正式 Expo 接客时隐藏调试信息（底部合规底栏常驻显示） |

---

## 三、3D 资产挂点与 Layer 规范（DX / 美术与动画师）

### 1. URP 3-Camera 5-Layer 渲染顺序契约

| 渲染顺序 | Camera 名称 | URP 类型 | 渲染层级（Layer） | 画面内容 |
| :---: | :--- | :--- | :--- | :--- |
| **1（最底）** | `BackCamera`（MainCamera） | `Base` | `Default (0)` + **Layer 8 `IP_Behind`** | 深海夜幕背景、青岛复古木门框、后景 3D IP 角色 |
| **2（中层）** | `PersonCamera` | `Overlay`（正交铺满） | **Layer 9 `IP_Person`** | `PersonCutoutQuad`（实时人像抠图 + 柔边羽化 + 微暖色统一） |
| **3（最顶）** | `FrontCamera` | `Overlay`（透视同位） | **Layer 10 `IP_Front`** | 前景 3D 祥云/海浪气泡、前景互动道具与粒子 |

> **防黑屏兜底**：即使 `ProjectSettings/TagManager.asset` 中 Layer 8/9/10 未命名或被其他名称占用，`SandwichBoothRig` 也会强制按整数层号 `8 / 9 / 10` 渲染，不会出现黑屏。

### 2. 拖入真实 `.glb` IP 模型（无需写代码）

1. 将纯英文命名的 `.glb`（如 `xuanqing.glb`、`abai.glb`、`maiya.glb`）导入 `Assets/Models/IP_Characters/`（由已安装的 `glTFast 6.22.0` 自动解析）。
2. 在 Hierarchy 展开 `SandwichBoothRig`：
   - **想让 3D 角色站在游客身后** → 拖到 `Back3D_Layer8/CustomBack3DAnchor` 下作为子物体（运行时自动递归归入 Layer 8 `IP_Behind`）；
   - **想让 3D 道具/萌宠/气泡飘在游客身前** → 拖到 `Front3D_Layer10/CustomFront3DAnchor` 下作为子物体（运行时自动递归归入 Layer 10 `IP_Front`）。
3. 如需隐藏占位门框或占位气泡，直接取消勾选 `QingdaoDoorFrame_Placeholder` 或 `FloatingProps_Placeholder` 即可。

---

## 四、架构契约与文件清单（AX / 协同开发参考）

所有文件严格隔离在以下 7 个纯英文路径，**不修改** `LocalAiServer/`、`tests/`、`docs/` 及 `UnityApp/Assets/Scripts/` 根目录已有 7 个核心脚本：

| 文件路径 | 核心职责与对外接口 |
| :--- | :--- |
| `Assets/Shaders/URP_PersonCutout.shader` | Shader `"QingdaoDoorHouse/URP_PersonCutout"`：纯 URP HLSL，5-tap 柔边羽化、镜像/翻转、微暖色统一、黑白蒙版调试 |
| `Assets/Scripts/Sandwich/QingdaoDoorHouse.Sandwich.asmdef` | 独立程序集 `QingdaoDoorHouse.Sandwich`（`autoReferenced: true`、`allowUnsafeCode: true`），引用 URP / InputSystem / `Mediapipe.Runtime`，自动为 `com.github.homuler.mediapipe` 定义 `HAS_MEDIAPIPE_UNITY_PLUGIN` |
| `Assets/Scripts/Sandwich/SandwichCameraInput.cs` | 本地 HTTP 轮询 `http://127.0.0.1:8768/frame.jpg`（复用单一 `Texture2D`，`timeout=2`），1.5s 无响应自动切回本机 `WebCamTexture`；暴露 `CurrentTexture`、`IsUsingPineaCam`、`StatusText`、`IsReady`、`FrameCount`、`ToggleSource()` |
| `Assets/Scripts/Sandwich/MediaPipeSelfieSegmenter.cs` | 缩放至 `256×144` 执行 MediaPipe 0.16.3 CPU `ImageSegmenter`（`RunningMode.VIDEO` + `TrySegmentForVideo` + `TryReadChannelNormalized`），每帧 `finally` 释放原生 `Mediapipe.Image`，EMA 时间平滑输出 `R8` `MaskTexture`，无模型/异常自动降级柔和椭圆蒙版 |
| `Assets/Scripts/Sandwich/SandwichBoothRig.cs` | URP 3-Camera CameraStack 自动装配、宽高比自适应 Cover-Fit、热键与 OnGUI、常驻合规底栏「文旅互动纪念，非新闻报道 · AI 创意互动合影」、原子拍照输出 |
| `Assets/Editor/SandwichDemoMenu.cs` | 顶部一键菜单 `QingdaoDoorHouse/Create Sandwich AR Demo Scene` |
| `SANDWICH_AR_QUICKSTART.md` | 本文档 |

### 模型加载 4 级查找顺序（适配 `.tgz` 安装包）

由于 `.tgz` 安装的 `com.github.homuler.mediapipe` 0.16.3 将模型解压在 `Library/PackageCache/` 而非物理 `Packages/` 目录，`MediaPipeSelfieSegmenter` 自动按以下优先级读取 `selfie_segmentation_landscape.bytes` 为 `byte[]` 传入 `BaseOptions.modelAssetBuffer`：

1. Inspector 手动拖入的 `modelAssetOverride`（`TextAsset`）
2. `Assets/StreamingAssets/selfie_segmentation_landscape.bytes`（**打包 Standalone `.exe` 前建议复制一份至此目录**）
3. `Packages/com.github.homuler.mediapipe/PackageResources/MediaPipe/selfie_segmentation_landscape.bytes`
4. 自动扫描 `Library/PackageCache/com.github.homuler.mediapipe*/PackageResources/MediaPipe/selfie_segmentation_landscape.bytes`

---

## 五、常见排错（Troubleshooting）

- **画面显示「兜底椭圆蒙版」而非真人抠图**：
  1. 确认 Package Manager 中 `com.github.homuler.mediapipe` 已加载且无编译报错；
  2. 按 **`B`** 键检查是否误切到了手动兜底模式；
  3. 打包正式 `.exe` 运行时，请将 `selfie_segmentation_landscape.bytes` 拷贝到 `UnityApp/Assets/StreamingAssets/`。
- **人像与蒙版上下错位**：按 **`Shift + F`** 翻转蒙版 Y 轴，或检查 `MediaPipeSelfieSegmenter` 的 `flipInputVerticallyForMediaPipe`。
- **前景或后景看不到刚拖入的 `.glb`**：确认模型已放在 `CustomBack3DAnchor`（Layer 8）或 `CustomFront3DAnchor`（Layer 10）下，且缩放/位置在相机视野内（默认相机位于 `Z = -4.2` 看向 `Z = 0`）。
- **PineaCam 画面卡顿或退回本机摄像头**：确认 `start_pineacam_bridge.bat` 正在运行且浏览器打开 `http://127.0.0.1:8768/health` 返回正常；按 **`C`** 键可重新尝试切回 PineaCam。
- **按 `P` 拍照找不到文件**：默认保存在 `photobooth/LocalAiServer/output/sandwich_capture_YYYYMMDD_HHMMSS.png`，绝不会影响拍报机监听的 `latest_photo.png`。
