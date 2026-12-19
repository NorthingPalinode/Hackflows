using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace QingdaoDoorHouse.Sandwich
{
    /// <summary>
    /// Dual-source camera input for the Sandwich AR pipeline:
    /// 1) Prefers local PineaCam HTTP bridge (http://127.0.0.1:8768/frame.jpg, never SSH directly).
    /// 2) Automatically falls back to local Windows WebCamTexture after 1.5s of no response at startup.
    /// 3) While on the local webcam (and not manually locked), silently probes /health every 2s and
    ///    hot-switches to PineaCam once the bridge is up (frame_seq &gt; 0).
    /// 4) Manual switch (hotkey C / ToggleSource) gives PineaCam a 6s warm-up while keeping the old picture on screen.
    /// </summary>
    public class SandwichCameraInput : MonoBehaviour
    {
        [Header("PineaCam HTTP Bridge (Local Only)")]
        [SerializeField] private string pineaCamFrameUrl = "http://127.0.0.1:8768/frame.jpg";
        [SerializeField] private bool preferPineaCamOnStart = true;
        [Tooltip("Phase 4 strict mode (default ON, forced in Awake): stay on PineaCam forever, gently reconnect on drop, never auto-fallback to the local webcam. Press C manually for emergency local webcam.")]
        [SerializeField] private bool strictPineaCamOnly = true;
        [Tooltip("Display mirror for the live-reality fullscreen picture (selfie view). Gesture coordinates must use the same mirror.")]
        [SerializeField] private bool mirrorHorizontally = true;
        [SerializeField, Range(5f, 30f)] private float pineaCamPollFps = 24f;
        [SerializeField, Range(0.5f, 5f)] private float autoFallbackSeconds = 1.5f;
        [SerializeField, Range(1, 5)] private int httpTimeoutSeconds = 2;
        [Tooltip("Grace period when the user (or the background probe) switches to PineaCam while another source is still showing.")]
        [SerializeField, Range(2f, 15f)] private float manualWarmupSeconds = 6f;
        [Tooltip("Silent background /health probe interval while running on the local webcam.")]
        [SerializeField, Range(0.5f, 10f)] private float autoReconnectProbeSeconds = 2f;
        [SerializeField] private bool enableAutoReconnect = true;

        [Header("Local WebCam Fallback")]
        [SerializeField] private string preferredWebCamName = "";
        [SerializeField] private int requestedWidth = 1280;
        [SerializeField] private int requestedHeight = 720;
        [SerializeField] private int requestedFps = 30;

        [Header("Controls")]
        [Tooltip("Disabled automatically when SandwichBoothRig manages hotkeys to prevent double-toggle.")]
        [SerializeField] private bool enableStandaloneHotkey = true;

        private Texture2D _pineaCamTexture;
        private WebCamTexture _webCamTexture;
        private Coroutine _pollCoroutine;
        private Coroutine _probeCoroutine;
        private UnityWebRequest _activeRequest;
        private UnityWebRequest _probeRequest;

        private bool _isUsingPineaCam;
        private bool _pineaCamHasFrame;
        private float _lastPineaCamSuccessTime;
        private float _pineaCamStartAttemptTime;
        private int _frameCount;
        private string _statusText = "正在初始化摄像头...";
        private string _activeWebCamDeviceName = "";

        // Warm-up: PineaCam is polled while the previous source stays visible.
        private bool _pineaWarmingUp;
        private bool _warmupIsAuto;
        private float _currentGraceSeconds = 1.5f;
        // True when the user (or config) explicitly pinned the local webcam; disables background hot-reconnect.
        private bool _userLockedLocal;

        [Serializable]
        private sealed class BridgeHealthDto
        {
            public int frame_seq;
        }

        /// <summary>
        /// Fired when the active source changes or a switch attempt ends.
        /// Arg1: true when PineaCam is now the live source. Arg2: short user-facing message.
        /// </summary>
        public event Action<bool, string> OnCameraSourceChanged;

        public Texture CurrentTexture
        {
            get
            {
                if (_isUsingPineaCam)
                {
                    return _pineaCamHasFrame ? _pineaCamTexture : null;
                }
                return (_webCamTexture != null && _webCamTexture.isPlaying) ? _webCamTexture : null;
            }
        }

        public bool IsUsingPineaCam => _isUsingPineaCam;
        public bool IsWarmingUpPineaCam => _pineaWarmingUp;
        public bool IsLocalLocked => _userLockedLocal;
        public string StatusText => _statusText;

        public bool IsReady
        {
            get
            {
                if (_isUsingPineaCam)
                {
                    return _pineaCamHasFrame && _pineaCamTexture != null && _pineaCamTexture.width > 16;
                }
                return _webCamTexture != null && _webCamTexture.isPlaying && _webCamTexture.width > 16;
            }
        }

        public int FrameCount => _frameCount;

        public bool IsVerticallyMirrored =>
            !_isUsingPineaCam && _webCamTexture != null && _webCamTexture.videoVerticallyMirrored;

        /// <summary>Phase 4 live-reality display mirror (selfie view). Gesture screen coords use the same flag.</summary>
        public bool IsMirrored => mirrorHorizontally;

        public bool MirrorHorizontally
        {
            get => mirrorHorizontally;
            set => mirrorHorizontally = value;
        }

        public bool StrictPineaCamOnly
        {
            get => strictPineaCamOnly;
            set => strictPineaCamOnly = value;
        }

        /// <summary>Live source aspect (width/height); 16:9 fallback while no frame is ready yet.</summary>
        public float SourceAspectRatio
        {
            get
            {
                Texture tex = CurrentTexture;
                if (tex != null && tex.width > 16 && tex.height > 16)
                {
                    return (float)tex.width / tex.height;
                }
                return 16f / 9f;
            }
        }

        public bool EnableStandaloneHotkey
        {
            get => enableStandaloneHotkey;
            set => enableStandaloneHotkey = value;
        }

        public string PineaCamFrameUrl
        {
            get => pineaCamFrameUrl;
            set => pineaCamFrameUrl = value;
        }

        private void Awake()
        {
            // The optimized AR launcher may run beside the main capture station.
            // Prefer PineaCam, then fall back to a local webcam so the two flows
            // never fight over one physical camera.
            strictPineaCamOnly = false;
            if (pineaCamPollFps < 12f || pineaCamPollFps > 30f)
            {
                pineaCamPollFps = 24f;
            }
        }

        private void Start()
        {
            _pineaCamTexture = new Texture2D(2, 2, TextureFormat.RGB24, false)
            {
                name = "Sandwich_PineaCamFrame",
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };

            if (preferPineaCamOnStart || strictPineaCamOnly)
            {
                SwitchToPineaCam();
            }
            else
            {
                SwitchToLocalWebCam("手动配置使用本机摄像头", true);
            }
        }

        private void Update()
        {
            if (enableStandaloneHotkey && WasToggleKeyPressed())
            {
                ToggleSource();
            }

            if (!_isUsingPineaCam && _webCamTexture != null && _webCamTexture.isPlaying)
            {
                if (_webCamTexture.didUpdateThisFrame)
                {
                    _frameCount++;
                    if (_webCamTexture.width > 16 && !_pineaWarmingUp)
                    {
                        _statusText = $"本机摄像头 ({_activeWebCamDeviceName}) {_webCamTexture.width}x{_webCamTexture.height}";
                    }
                }
            }
        }

        private void OnDestroy()
        {
            OnCameraSourceChanged = null;
            StopPineaCamPolling();
            StopProbe();
            StopLocalWebCam();

            if (_pineaCamTexture != null)
            {
                Destroy(_pineaCamTexture);
                _pineaCamTexture = null;
            }
        }

        /// <summary>
        /// Toggles between PineaCam HTTP bridge and local Windows WebCamTexture (manual, hotkey C).
        /// Switching to PineaCam keeps the current picture on screen for up to manualWarmupSeconds.
        /// </summary>
        public void ToggleSource()
        {
            if (_isUsingPineaCam || _pineaWarmingUp)
            {
                // Manual switch (or cancel of a pending warm-up) pins the local webcam.
                SwitchToLocalWebCam("已切换至本机摄像头", true);
            }
            else
            {
                BeginPineaWarmup(false);
            }
        }

        /// <summary>Startup path: PineaCam first, quick 1.5s fallback to the local webcam when silent.</summary>
        public void SwitchToPineaCam()
        {
            StopProbe();
            StopLocalWebCam();
            StopPineaCamPolling();

            _userLockedLocal = false;
            _pineaWarmingUp = false;
            _isUsingPineaCam = true;
            _pineaCamHasFrame = false;
            _currentGraceSeconds = Mathf.Max(0.5f, autoFallbackSeconds);
            _pineaCamStartAttemptTime = Time.realtimeSinceStartup;
            _lastPineaCamSuccessTime = -1f;
            _statusText = $"正在连接 PineaCam 桥 ({pineaCamFrameUrl})...";

            _pollCoroutine = StartCoroutine(PollPineaCamLoop());
        }

        public void SwitchToLocalWebCam(string reason = "", bool lockLocal = true)
        {
            StopPineaCamPolling();
            StopProbe();
            _pineaWarmingUp = false;
            _isUsingPineaCam = false;
            _pineaCamHasFrame = false;
            _userLockedLocal = lockLocal;

            StartLocalWebCam(reason);

            if (!_userLockedLocal)
            {
                StartProbe();
            }
        }

        /// <summary>
        /// Starts polling PineaCam while the current source keeps displaying. The switch only happens on the first frame.
        /// </summary>
        private void BeginPineaWarmup(bool auto)
        {
            StopProbe();
            StopPineaCamPolling();

            _userLockedLocal = false;
            _pineaWarmingUp = true;
            _warmupIsAuto = auto;
            _pineaCamHasFrame = false;
            _currentGraceSeconds = Mathf.Max(2f, manualWarmupSeconds);
            _pineaCamStartAttemptTime = Time.realtimeSinceStartup;
            _lastPineaCamSuccessTime = -1f;
            _statusText = $"松果桥预热中（最长 {_currentGraceSeconds:0}s），暂时保留当前画面...";

            _pollCoroutine = StartCoroutine(PollPineaCamLoop());
        }

        private void CompleteWarmupSwitch()
        {
            bool wasAuto = _warmupIsAuto;
            _pineaWarmingUp = false;
            _isUsingPineaCam = true;
            StopLocalWebCam();
            _statusText = $"PineaCam HTTP 实时流 {_pineaCamTexture.width}x{_pineaCamTexture.height}";
            RaiseSourceChanged(true, wasAuto ? "松果 CAM 已自动接入！" : "已切换至松果 CAM");
        }

        private void FailWarmup()
        {
            bool wasAuto = _warmupIsAuto;
            _pineaWarmingUp = false;
            _pineaCamHasFrame = false;
            _pollCoroutine = null;

            if (wasAuto)
            {
                // Silent: stay on the local webcam and keep probing.
                _statusText = "本机摄像头（松果桥就绪后将自动接入）";
                StartProbe();
                return;
            }

            _statusText = "未检测到松果桥，请先双击 LocalAiServer/start_pineacam_bridge.bat";
            RaiseSourceChanged(false, "未检测到松果桥，请先双击 LocalAiServer/start_pineacam_bridge.bat");
            StartProbe();
        }

        private void RaiseSourceChanged(bool usingPinea, string message)
        {
            Action<bool, string> handler = OnCameraSourceChanged;
            if (handler != null)
            {
                handler(usingPinea, message);
            }
        }

        private bool IsPollActive => _isUsingPineaCam || _pineaWarmingUp;

        private IEnumerator PollPineaCamLoop()
        {
            float minInterval = 1f / Mathf.Max(1f, pineaCamPollFps);

            while (IsPollActive && enabled)
            {
                float reqStart = Time.realtimeSinceStartup;
                bool requestFailed = false;
                string url = string.IsNullOrWhiteSpace(pineaCamFrameUrl)
                    ? "http://127.0.0.1:8768/frame.jpg"
                    : pineaCamFrameUrl.Trim();

                using (UnityWebRequest request = UnityWebRequest.Get(url))
                {
                    _activeRequest = request;
                    request.timeout = Mathf.Clamp(httpTimeoutSeconds, 1, 5);
                    request.SetRequestHeader("Cache-Control", "no-cache");

                    var op = request.SendWebRequest();
                    while (!op.isDone)
                    {
                        if (!IsPollActive)
                        {
                            request.Abort();
                            _activeRequest = null;
                            yield break;
                        }

                        if (HasExceededFallbackTimeout())
                        {
                            request.Abort();
                            _activeRequest = null;
                            HandlePollTimeout();
                            yield break;
                        }

                        yield return null;
                    }

                    _activeRequest = null;

                    if (!IsPollActive)
                    {
                        yield break;
                    }

                    if (request.result == UnityWebRequest.Result.Success)
                    {
                        byte[] data = request.downloadHandler != null ? request.downloadHandler.data : null;
                        if (data != null && data.Length > 128 && _pineaCamTexture != null)
                        {
                            // Reuse single Texture2D instance; markNonReadable=false keeps texture usable safely.
                            bool loaded = _pineaCamTexture.LoadImage(data, false);
                            if (loaded && _pineaCamTexture.width > 16)
                            {
                                _pineaCamHasFrame = true;
                                _lastPineaCamSuccessTime = Time.realtimeSinceStartup;

                                if (_pineaWarmingUp)
                                {
                                    CompleteWarmupSwitch();
                                }

                                _frameCount++;
                                _statusText = $"PineaCam HTTP 实时流 {_pineaCamTexture.width}x{_pineaCamTexture.height}";
                            }
                            else
                            {
                                requestFailed = true;
                            }
                        }
                        else
                        {
                            requestFailed = true;
                        }
                    }
                    else
                    {
                        requestFailed = true;
                        if (_pineaWarmingUp)
                        {
                            float waited = Time.realtimeSinceStartup - _pineaCamStartAttemptTime;
                            _statusText = $"松果桥预热中 {waited:0.0}/{_currentGraceSeconds:0}s，暂时保留当前画面...";
                        }
                        else
                        {
                            _statusText = $"PineaCam 等待响应 ({request.error})...";
                        }
                    }
                }

                if (HasExceededFallbackTimeout())
                {
                    HandlePollTimeout();
                    yield break;
                }

                float elapsed = Time.realtimeSinceStartup - reqStart;
                float waitSec = Mathf.Max(0.005f, minInterval - elapsed);
                if (requestFailed)
                {
                    // Avoid hammering a not-yet-listening bridge during warm-up.
                    waitSec = Mathf.Max(waitSec, 0.25f);
                }
                yield return new WaitForSecondsRealtime(waitSec);
            }
        }

        private void HandlePollTimeout()
        {
            if (_pineaWarmingUp)
            {
                FailWarmup();
            }
            else if (strictPineaCamOnly)
            {
                // Phase 4 lock-on: never fall back to the local webcam automatically.
                // Gently restart polling (info-level status only, no warning spam).
                _pollCoroutine = null;
                _pineaCamHasFrame = false;
                _pineaCamStartAttemptTime = Time.realtimeSinceStartup;
                _lastPineaCamSuccessTime = -1f;
                _statusText = "松果 CAM 等待重连中…（按 C 键可临时切换本机摄像头救场）";
                if (isActiveAndEnabled)
                {
                    _pollCoroutine = StartCoroutine(PollPineaCamLoop());
                }
            }
            else
            {
                FallbackToWebCam("PineaCam 桥无响应，已自动切回本机摄像头（后台将持续静默探测并自动重连）");
            }
        }

        private bool HasExceededFallbackTimeout()
        {
            float now = Time.realtimeSinceStartup;
            // After the first frame, a stream drop uses the short fallback window; before it, the (longer) grace.
            if (_lastPineaCamSuccessTime > 0f)
            {
                return (now - _lastPineaCamSuccessTime) >= Mathf.Max(0.5f, autoFallbackSeconds);
            }
            return (now - _pineaCamStartAttemptTime) >= Mathf.Max(0.5f, _currentGraceSeconds);
        }

        private void FallbackToWebCam(string reason)
        {
            // Expected during bridge warm-up, so log at info level only (no yellow warning).
            Debug.Log($"[SandwichCameraInput] {reason}");
            _isUsingPineaCam = false;
            _pineaWarmingUp = false;
            _pineaCamHasFrame = false;
            _pollCoroutine = null;
            StartLocalWebCam(reason);
            StartProbe();
        }

        private void StartProbe()
        {
            if (!enableAutoReconnect || _userLockedLocal || !isActiveAndEnabled || _probeCoroutine != null)
            {
                return;
            }
            _probeCoroutine = StartCoroutine(ProbeBridgeLoop());
        }

        private void StopProbe()
        {
            if (_probeRequest != null)
            {
                try
                {
                    _probeRequest.Abort();
                }
                catch (Exception)
                {
                    // Ignore abort race on teardown.
                }
                _probeRequest = null;
            }

            if (_probeCoroutine != null)
            {
                StopCoroutine(_probeCoroutine);
                _probeCoroutine = null;
            }
        }

        private string BuildHealthUrl()
        {
            string url = string.IsNullOrWhiteSpace(pineaCamFrameUrl)
                ? "http://127.0.0.1:8768/frame.jpg"
                : pineaCamFrameUrl.Trim();
            int slash = url.LastIndexOf('/');
            return (slash > 8 ? url.Substring(0, slash) : url) + "/health";
        }

        /// <summary>Silent /health probe while on the local webcam. Never logs warnings when the bridge is offline.</summary>
        private IEnumerator ProbeBridgeLoop()
        {
            string healthUrl = BuildHealthUrl();
            float interval = Mathf.Max(0.5f, autoReconnectProbeSeconds);

            while (!_isUsingPineaCam && !_pineaWarmingUp && !_userLockedLocal && enabled)
            {
                yield return new WaitForSecondsRealtime(interval);

                if (_isUsingPineaCam || _pineaWarmingUp || _userLockedLocal)
                {
                    break;
                }

                bool bridgeReady = false;
                using (UnityWebRequest request = UnityWebRequest.Get(healthUrl))
                {
                    _probeRequest = request;
                    request.timeout = 1;
                    yield return request.SendWebRequest();
                    _probeRequest = null;

                    if (request.result == UnityWebRequest.Result.Success && request.responseCode == 200)
                    {
                        string json = request.downloadHandler != null ? request.downloadHandler.text : null;
                        if (!string.IsNullOrEmpty(json))
                        {
                            try
                            {
                                BridgeHealthDto dto = JsonUtility.FromJson<BridgeHealthDto>(json);
                                bridgeReady = dto != null && dto.frame_seq > 0;
                            }
                            catch (Exception)
                            {
                                bridgeReady = false;
                            }
                        }
                    }
                }

                if (bridgeReady && !_isUsingPineaCam && !_pineaWarmingUp && !_userLockedLocal)
                {
                    _probeCoroutine = null;
                    BeginPineaWarmup(true);
                    yield break;
                }
            }

            _probeCoroutine = null;
        }

        private void StartLocalWebCam(string reason)
        {
            StopLocalWebCam();

            WebCamDevice[] devices = WebCamTexture.devices;
            if (devices == null || devices.Length == 0)
            {
                _statusText = "未检测到本机摄像头且 PineaCam 未连接";
                Debug.Log("[SandwichCameraInput] No local WebCamDevice found and PineaCam bridge is unavailable.");
                return;
            }

            string chosenName = devices[0].name;
            if (!string.IsNullOrEmpty(preferredWebCamName))
            {
                for (int i = 0; i < devices.Length; i++)
                {
                    if (devices[i].name.IndexOf(preferredWebCamName, StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        chosenName = devices[i].name;
                        break;
                    }
                }
            }

            try
            {
                _activeWebCamDeviceName = chosenName;
                _webCamTexture = new WebCamTexture(chosenName, requestedWidth, requestedHeight, requestedFps);
                _webCamTexture.Play();
                _statusText = string.IsNullOrEmpty(reason)
                    ? $"本机摄像头启动中 ({chosenName})..."
                    : $"{reason} ({chosenName})";
            }
            catch (Exception ex)
            {
                _statusText = $"本机摄像头启动失败: {ex.Message}";
                Debug.LogWarning($"[SandwichCameraInput] Failed to start WebCamTexture: {ex.Message}");
            }
        }

        private void StopPineaCamPolling()
        {
            if (_activeRequest != null)
            {
                try
                {
                    _activeRequest.Abort();
                }
                catch (Exception)
                {
                    // Ignore abort race on teardown.
                }
                _activeRequest = null;
            }

            if (_pollCoroutine != null)
            {
                StopCoroutine(_pollCoroutine);
                _pollCoroutine = null;
            }
        }

        private void StopLocalWebCam()
        {
            if (_webCamTexture != null)
            {
                try
                {
                    if (_webCamTexture.isPlaying)
                    {
                        _webCamTexture.Stop();
                    }
                }
                catch (Exception)
                {
                    // Ignore driver stop errors on teardown.
                }

                Destroy(_webCamTexture);
                _webCamTexture = null;
            }
        }

        private static bool WasToggleKeyPressed()
        {
#if ENABLE_INPUT_SYSTEM
            return Keyboard.current != null && Keyboard.current.cKey.wasPressedThisFrame;
#else
            return Input.GetKeyDown(KeyCode.C);
#endif
        }
    }
}
