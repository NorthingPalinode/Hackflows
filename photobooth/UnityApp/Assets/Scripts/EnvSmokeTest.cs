using System;
using System.Collections;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace QingdaoDoorHouse
{
    /// <summary>
    /// Drop-in runtime environment self-check script.
    /// Runs automatically on Start() and anytime F9 is pressed:
    /// checks Unity version/resolution, webcam list, LocalAiServer /health connectivity,
    /// all 6 Qingdao IP readiness flags, MediaPipe compile flag, and hardware knock listeners.
    /// </summary>
    public class EnvSmokeTest : MonoBehaviour
    {
        [Header("Smoke Test Options")]
        [SerializeField] private bool runOnStart = true;
        [SerializeField] private string fallbackHealthUrl = "http://127.0.0.1:8000/health";
        [SerializeField] private float healthTimeoutSeconds = 3.0f;
        [SerializeField] private bool showCornerStatusBanner = true;

        private LocalAiClient _localAiClient;
        private HardwareAndPrintBridge _hardwareBridge;
        private Coroutine _runningTest;
        private string _lastSummaryBanner = "等待体检 (按 F9 运行)";

        private void Awake()
        {
#if UNITY_2023_1_OR_NEWER
            _localAiClient = FindFirstObjectByType<LocalAiClient>();
            _hardwareBridge = FindFirstObjectByType<HardwareAndPrintBridge>();
#else
            _localAiClient = FindObjectOfType<LocalAiClient>();
            _hardwareBridge = FindObjectOfType<HardwareAndPrintBridge>();
#endif
        }

        private void Start()
        {
            if (runOnStart)
            {
                TriggerSmokeTest();
            }
        }

        private void Update()
        {
            if (WasF9PressedThisFrame())
            {
                TriggerSmokeTest();
            }
        }

        public void TriggerSmokeTest()
        {
            if (_runningTest != null)
            {
                StopCoroutine(_runningTest);
            }

            _runningTest = StartCoroutine(RunSmokeTestRoutine());
        }

        private IEnumerator RunSmokeTestRoutine()
        {
            StringBuilder report = new StringBuilder();
            report.AppendLine("========== 《城市IP敲门屋》Unity 启动体检报告 (按 F9 可复检) ==========");

            // 1. Unity environment & resolution
            report.AppendLine($"[1/5] Unity 版本: {Application.unityVersion} | 平台: {Application.platform}");
            report.AppendLine($"      当前分辨率: {Screen.width}x{Screen.height} | 全屏: {Screen.fullScreen} | 目标帧率: {Application.targetFrameRate}");

            // 2. MediaPipe plugin define status
#if MEDIAPIPE_UNITY_PLUGIN
            report.AppendLine("[2/5] MediaPipe 插件宏: 已开启 (MEDIAPIPE_UNITY_PLUGIN)");
#else
            report.AppendLine("[2/5] MediaPipe 插件宏: 未开启（当前零依赖原生 WebCamTexture 模式，装完 .tgz 后按需开启）");
#endif

            // 3. Webcam detection
            WebCamDevice[] cameras = WebCamTexture.devices;
            if (cameras == null || cameras.Length == 0)
            {
                report.AppendLine("[3/5] 摄像头检查: 未检测到摄像头（无摄像头时仍可用内置占位帧联调）");
            }
            else
            {
                report.AppendLine($"[3/5] 摄像头检查: 检测到 {cameras.Length} 个设备：");
                for (int i = 0; i < cameras.Length; i++)
                {
                    report.AppendLine($"      - [{i}] {cameras[i].name} (前置={cameras[i].isFrontFacing})");
                }
            }

            // 4. Hardware bridge status
            if (_hardwareBridge != null)
            {
                report.AppendLine(
                    $"[4/5] 硬件与拍报机桥接: UDP:{_hardwareBridge.UdpPort}({(_hardwareBridge.IsUdpListening ? "就绪" : "未开")}) | " +
                    $"TCP/HTTP:{_hardwareBridge.TcpHttpPort}({(_hardwareBridge.IsTcpHttpListening ? "就绪" : "未开")}) | " +
                    $"输出目录: {_hardwareBridge.ResolvedOutputDir}");
            }
            else
            {
                report.AppendLine("[4/5] 硬件与拍报机桥接: 场景中未挂载 HardwareAndPrintBridge（可稍后补挂）");
            }

            // 5. LocalAiServer /health connectivity & 6 IP readiness
            bool healthDone = false;
            bool healthOk = false;
            HealthResponse healthResp = null;
            string healthMsg = string.Empty;

            if (_localAiClient != null)
            {
                _localAiClient.CheckHealth((ok, resp, msg) =>
                {
                    healthOk = ok;
                    healthResp = resp;
                    healthMsg = msg;
                    healthDone = true;
                });

                while (!healthDone)
                {
                    yield return null;
                }
            }
            else
            {
                yield return DirectHealthCheckRoutine((ok, resp, msg) =>
                {
                    healthOk = ok;
                    healthResp = resp;
                    healthMsg = msg;
                });
            }

            if (!healthOk || healthResp == null)
            {
                report.AppendLine($"[5/5] 本地 Python AI 后台: 未连通 ({healthMsg})");
                report.AppendLine("      提示: 请先双击 LocalAiServer\\start_server.bat 启动 http://127.0.0.1:8000，再按 F9 复检；即使断网 Unity 也会自动走离线兜底。");
                _lastSummaryBanner = $"体检完成：摄像头 {cameras?.Length ?? 0} 个 | Python 后台未连通（离线兜底可用，按 F9 复检）";
            }
            else
            {
                int readyCount = 0;
                report.AppendLine(
                    $"[5/5] 本地 Python AI 后台: 连通正常！provider={healthResp.provider} | " +
                    $"超时设置 talk={healthResp.timeouts?.talk ?? 0f:0.0}s / photo={healthResp.timeouts?.photo ?? 0f:0.0}s");

                for (int i = 0; i < LocalAiClient.DefaultIpIds.Length; i++)
                {
                    string ipId = LocalAiClient.DefaultIpIds[i];
                    IpReadyStatus st = healthResp.ready_ips != null ? healthResp.ready_ips.GetById(ipId) : null;
                    if (st != null && st.ref_ready && st.audio_ready && st.fallback_photo_ready)
                    {
                        readyCount++;
                    }

                    if (st != null)
                    {
                        report.AppendLine(
                            $"      - {ipId} ({st.ip_name} / {st.landmark}): " +
                            $"参考图={(st.ref_ready ? "OK" : "缺")} | 音频={(st.audio_ready ? "OK" : "缺")} | 兜底图={(st.fallback_photo_ready ? "OK" : "缺")}");
                    }
                    else
                    {
                        report.AppendLine($"      - {ipId}: /health 未返回状态");
                    }
                }

                _lastSummaryBanner = $"体检通过：摄像头 {cameras?.Length ?? 0} 个 | 后台 {healthResp.provider} | 6 IP 就绪 {readyCount}/6 (F9复检)";
            }

            report.AppendLine("======================================================================");
            Debug.Log(report.ToString());
            _runningTest = null;
        }

        private IEnumerator DirectHealthCheckRoutine(Action<bool, HealthResponse, string> callback)
        {
            using (UnityWebRequest req = UnityWebRequest.Get(fallbackHealthUrl))
            {
                req.timeout = Mathf.CeilToInt(Mathf.Max(1f, healthTimeoutSeconds));
                yield return req.SendWebRequest();

                if (req.result != UnityWebRequest.Result.Success)
                {
                    callback?.Invoke(false, null, req.error);
                    yield break;
                }

                try
                {
                    HealthResponse parsed = JsonUtility.FromJson<HealthResponse>(req.downloadHandler.text);
                    bool ok = parsed != null && string.Equals(parsed.status, "ok", StringComparison.OrdinalIgnoreCase);
                    callback?.Invoke(ok, parsed, ok ? "ok" : "invalid_status");
                }
                catch (Exception ex)
                {
                    callback?.Invoke(false, null, ex.Message);
                }
            }
        }

        private void OnGUI()
        {
            if (!showCornerStatusBanner)
            {
                return;
            }

            GUIStyle style = new GUIStyle(GUI.skin.box)
            {
                fontSize = 13,
                alignment = TextAnchor.MiddleLeft
            };
            style.normal.textColor = new Color(0.85f, 1f, 0.85f, 1f);
            GUI.Box(new Rect(16, 64, Mathf.Min(Screen.width - 32, 620), 28), _lastSummaryBanner, style);
        }

        private static bool WasF9PressedThisFrame()
        {
#if ENABLE_INPUT_SYSTEM
            Keyboard kb = Keyboard.current;
            if (kb != null && kb.f9Key.wasPressedThisFrame)
            {
                return true;
            }
#endif

#if ENABLE_LEGACY_INPUT_MANAGER
            return Input.GetKeyDown(KeyCode.F9);
#else
            return false;
#endif
        }
    }
}
