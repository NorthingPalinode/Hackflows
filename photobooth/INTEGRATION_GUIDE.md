# 《叩门有礼 · 青岛》串联对接手册（`INTEGRATION_GUIDE.md`）

> **目标读者**：主仓库 `NorthingPalinode/Hackflows`（`knock/`、`web/`、`firmware/`）开发者、06 拍报机 / 手账对接方、以及后续接手联调的 AI 智能体。  
> **核心原则**：**端口隔离、摄像头互斥防护、落盘原子化、超时永不卡死**。

---

## 一、主仓 `knock/` 与本模块 `photobooth/` 架构衔接

主仓库现有服务与本子系统分工清晰、零端口冲突：

| 仓库目录 | 负责体验环节 | 默认端口 / 通信方式 | 核心职责 |
| :--- | :--- | :--- | :--- |
| **`knock/`**（主仓现有） | 第 1–4 步（敲门 → 开门对话 → 话题池 → 手账） | `8767` / `8765` / `8766` | 物理敲门响应、语音对话编排、住客话题池、电子手账生成 |
| **`photobooth/LocalAiServer/pineacam_bridge.py`** | 第 5 步前置（视频采集桥） | **`127.0.0.1:8768`** (HTTP) | 通过 SSH 桥接松果 CAM（`10.6.178.1`），向 Unity 输出低延迟 JPEG 帧流 |
| **`photobooth/UnityApp/`** | 第 5 步（AR 实景互动合影） | 桌面全屏应用（消费 `8768` & `8000`） | 实时松果/PC 画面 + MediaPipe 双手 4 手势 + 掌心托举 3D IP + 极速直出 / AI 风格化 |
| **`photobooth/LocalAiServer/server.py`** | 第 6 步（AI 生图与拍报机落盘） | **`127.0.0.1:8000`** (FastAPI) | 云端生图/对话调度、2.5s/18s 双超时兜底、原子写入 `output/latest_photo.png` + `latest_meta.json` |

```mermaid
flowchart LR
    subgraph MainRepo["主仓 knock/ (8765 / 8766 / 8767)"]
        K["敲门 / 语音对话 / 话题池 / 手账"]
    end

    subgraph Hardware["采集硬件"]
        PCam["松果 CAM (MaixCAM2 10.6.178.1)\n单进程独占 + /maixapp/modelbest/run/busy"]
        USB["备机 PC USB 摄像头"]
    end

    subgraph PhotoBooth["photobooth/ 子系统"]
        Bridge["pineacam_bridge.py\nhttp://127.0.0.1:8768/frame.jpg"]
        Unity["Unity 6 AR 合影棚\n(双手手势 + 掌心托举 + 3-2-1 抓拍)"]
        AISrv["LocalAiServer (FastAPI)\nhttp://127.0.0.1:8000"]
        Out["LocalAiServer/output/\nlatest_photo.png + latest_meta.json\n(os.replace 原子写入)"]
    end

    subgraph Print["下游消费方"]
        News["06 拍报机 / 电子手账"]
    end

    K -.->|"进入合影环节（释放摄像头或转发帧流）"| Unity
    PCam --> Bridge
    Bridge -->|"GET /frame.jpg"| Unity
    USB -.->|"1.5s 无响应自动回退 / C 键切换"| Unity
    Unity -->|"POST /api/photo (AI模式, 18s 兜底)"| AISrv
    AISrv -->|"先图后 JSON 原子落盘"| Out
    Unity -.->|"可选直出落盘 (默认 false)"| Out
    Out --> News
```

---

## 二、关键硬件防冲突提醒（必读！）

> [!CAUTION]
> **松果 CAM（Sipeed MaixCAM2，`10.6.178.1` / 备 `10.6.179.1`）的底层 V4L2/ISP 摄像头设备为严格「单进程独占」**，且设备端通过锁文件 **`/maixapp/modelbest/run/busy`** 协调系统应用与外部脚本！
> 如果主仓 `knock/` 与 `photobooth/LocalAiServer/pineacam_bridge.py` **同时**去打开松果摄像头，必然导致其中一方报错、黑屏或摄像头锁死！

### 两种推荐共存方案

#### 方案 A（推荐 · 单摄像头同机无缝串联）
由主仓 `knock/` 与 `photobooth/` 分时或代理共享松果 CAM，二选一落地：
1. **分时释放模式（最稳）**：
   - 当主程序 `knock/` 从「语音对话」进入「AR 合影」阶段前，先调用设备端 `cam.close()` 并确保移除 `/maixapp/modelbest/run/busy`；
   - 再启动/唤醒 `pineacam_bridge.py` 接管取帧；
   - 合影结束退出 `pineacam_bridge.py` 时，桥接脚本内置 `finally` 块会自动执行 `cam.close()` 并仅当锁文件属于自己时删除 `/maixapp/modelbest/run/busy`，把设备干干净净还给主程序。
2. **统一帧流代理模式（零切换延迟）**：
   - 若主程序 `knock/` 需要全程持有松果 CAM，**请勿启动 `pineacam_bridge.py`**；
   - 改为由主程序直接在本机 **`http://127.0.0.1:8768/frame.jpg`** 暴露当前最新一帧 JPEG（`Content-Type: image/jpeg`，`Cache-Control: no-store`），并在 `/health` 返回 JSON；
   - `UnityApp` 的 `SandwichCameraInput.cs` 无需改一行代码即可直接消费该帧流！

#### 方案 B（推荐 · 12.20 Expo 双机 / 双摄零风险演示）
- **主互动机**：运行 `knock/`（敲门 + 语音对话 + 手账），独占松果 CAM；
- **合影拍照机**：独立运行 `photobooth/`（接入第二台松果 CAM，或直接不启桥接、让 Unity 1.5s 自动回退 / 按 **`C`** 键切至 PC 高清 USB 摄像头），彻底杜绝硬件抢占，两台机器可同时服务两组游客提升 500 人 Expo 吞吐量。

---

## 三、拍报机 / 手账原子输出契约

下游 06 拍报机或手账系统只需监听或轮询 `photobooth/LocalAiServer/output/`（或通过 HTTP 拉取 `http://127.0.0.1:8000/output/latest_meta.json` 与 `/output/latest_photo.png`）。

### 3.1 原子写入铁律（零半截文件）
1. **严格顺序**：必须**先写 `latest_photo.png` 成功落盘**，再写 **`latest_meta.json`**。
2. **原子替换**：两个文件均先写入同目录 `.tmp` 临时文件 → `flush()` + `os.fsync()` 刷盘 → 调用 `os.replace(tmp, target)` 原子替换。
3. **消费建议**：下游拍报机/手账程序**只需监听 `latest_meta.json` 的 `timestamp` 字段变化**，一旦变化即代表对应的新 `latest_photo.png` 已经 100% 完整落盘，可直接读取打印或入账，绝不会出现读到半张损坏图片的问题。

### 3.2 测试保护开关（默认安全）
- 在 Unity `SandwichExpoFlow.cs` 中，字段 **`publishDirectPhotoToPrintOutput` 默认为 `false`**：
  - 处于「实景 AR 极速直出」模式时，测试抓拍默认**不会**覆写 `LocalAiServer/output/latest_photo.png`（避免现场调试污染拍报机队列）；
  - 按 **`P`** 键的调试抓拍写入 `sandwich_capture_YYYYMMDD_HHMMSS.png`，同样**绝不覆写** `latest_photo.png`；
  - 正式接拍报机时：若走 **AI 风格化模式**，`server.py` 会在每次 `/api/photo` 返回前自动原子落盘；若希望 **实景极速直出模式** 也同步落盘给拍报机，在 Unity Inspector 中将 `SandwichExpoFlow -> publishDirectPhotoToPrintOutput` 勾选为 `true` 即可。

### 3.3 `latest_meta.json` 字段契约

```json
{
  "ip_id": "abai",
  "ip_name": "海鸥阿白",
  "landmark": "栈桥·红嘴鸥",
  "quote": "今日栈桥头条：捕获一名被红嘴鸥盯上的幸运游客",
  "style": "doodle_2d",
  "is_fallback": false,
  "fallback_reason": "",
  "provider": "mock",
  "timestamp": "2026-12-19T21:00:00+08:00",
  "disclaimer": "文旅互动纪念，非新闻报道",
  "ai_label": "AI 创意互动合影",
  "safety_tip": "道具油条，请勿投喂野生海鸥"
}
```
> 注：`safety_tip` 字段仅在 `ip_id == "abai"` 时输出；所有静态输出路由均带 `Cache-Control: no-store` 防缓存。

---

## 四、API 接口速查

### 4.1 松果 CAM 视频桥（`http://127.0.0.1:8768`）

| 路由 | 方法 | 响应说明 | 用途 |
| :--- | :---: | :--- | :--- |
| **`/health`** | `GET` | `200 OK` JSON（含连接状态、FPS、帧序号、设备 IP、CORS 开启） | 巡检松果取帧是否就绪 |
| **`/frame.jpg`** | `GET` | `200 OK` 最新单帧原始 JPEG 字节（未就绪返回 `503`） | Unity `SandwichCameraInput` 轮询消费 |
| **`/mjpeg`** | `GET` | `multipart/x-mixed-replace` 连续视频流 | 浏览器实时预览排错 |
| **`/`** | `GET` | 内置 HTML 监控调试页 | 工作人员浏览器一键验看画面 |

> 单帧健康探针命令（不常驻进程，取 1 帧后验证 `cam.close()` 与 `busy` 释放）：
> ```powershell
> .\LocalAiServer\venv\Scripts\python.exe .\LocalAiServer\pineacam_bridge.py --host 10.6.178.1 --probe-once
> ```

### 4.2 LocalAiServer（`http://127.0.0.1:8000`）

| 路由 | 方法与格式 | 关键请求参数 | 关键响应与硬超时兜底 |
| :--- | :--- | :--- | :--- |
| **`/health`** | `GET` | 无 | 返回 `status: "ok"`、`provider`、`ready_ips`（各 IP 参考图/音频/兜底图就绪态）、`timeouts`、`disclaimer`、`ai_label` |
| **`/api/talk`** | `POST` (`json` 或 `multipart/form-data`) | `ip_id`（必填），可选 `frame`（JPG） | 返回 `speech_text`、`newspaper_quote`、`audio_url`、`is_fallback`；**2.5s 硬超时**，永不返回 500，超时自动下发离线台词与本地音频 |
| **`/api/photo`** | `POST` (`multipart/form-data`) | `photo`（实拍 JPG）、`ip_id`、`style`（`doodle_2d` / `plush_3d`）、可选 `ar_fallback_photo`（PNG）、`quote`、`response_format`（`json` / `png`） | **18.0s 硬超时**；超时或断网自动返回 `ar_fallback_photo` 或加框离线兜底图，**始终 `200 OK` 且照常原子落盘 `output/`** |
| **`/output/latest_photo.png`** | `GET` | 无 | 最新成片 PNG（`Cache-Control: no-store`） |
| **`/output/latest_meta.json`** | `GET` | 无 | 最新成片元数据 JSON（`Cache-Control: no-store`） |

### 4.3 可选：物理敲门触发入口（`HardwareAndPrintBridge.cs`）
如果后续希望主仓或 ESP32 直接给 Unity 发信号唤醒界面，Unity 已内置双通道监听（防抖 `0.8s`）：
- **UDP**：向 `0.0.0.0:9001` 发送 UTF-8 文本 `KNOCK`
- **本地 HTTP / TCP**：请求 `GET http://127.0.0.1:9002/knock`（返回 `200 OK`）
