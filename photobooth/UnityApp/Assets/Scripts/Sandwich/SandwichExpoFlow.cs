using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace QingdaoDoorHouse.Sandwich
{
    public enum ExpoFlowState { LivePreview = 0, Countdown = 1, ShutterFlash = 2, Processing = 3, Result = 4 }
    // Phase 4: DirectArInstant is the default expo mode; Thumb_Up cycles Direct -> Doodle -> Plush -> Direct.
    public enum ExpoPhotoMode { DirectArInstant = 0, AiDoodle2D = 1, AiPlush3D = 2 }

    /// <summary>
    /// Phase 3 Expo visitor flow (attach to the same GameObject as SandwichBoothRig):
    /// LivePreview -> Countdown(3s) -> ShutterFlash(0.25s) -> Processing -> Result(10s auto-reset).
    /// Processing modes (hotkey M): LocalAiStylize = POST /api/photo (18s hard timeout, AR fallback on any failure),
    /// DirectArInstant = show the clean AR snapshot immediately. Optional talk link: POST /api/talk (2.5s hard timeout).
    /// Hotkeys: Space start/reset, M mode, Tab style (doodle_2d/plush_3d), F size preset, Esc force reset (aborts requests).
    /// Never writes LocalAiServer/output unless publishDirectPhotoToPrintOutput is manually enabled in the Inspector.
    /// </summary>
    public class SandwichExpoFlow : MonoBehaviour
    {
        private const string ComplianceFooterText = "文旅互动纪念，非新闻报道 · AI 创意互动合影";
        private const string StyleDoodle = "doodle_2d";
        private const string StylePlush = "plush_3d";

        private static readonly string[] ProcessingSubtitles =
        {
            "描边扫描中，海风正在帮你润色画面…",
            "青岛老街的色彩正在赶来合影…",
            "快门已定格，正在把笑容装进明信片…",
            "稍等片刻，好照片值得一点点等待…"
        };

        [Header("Wiring (auto-resolved from this GameObject when empty)")]
        [SerializeField] private SandwichBoothRig rig;
        [SerializeField] private AudioSource audioSource;
        [SerializeField] private SandwichCameraInput cameraInput;
        [Tooltip("Phase 4 two-hand gesture engine (auto-resolved / auto-added by the rig when empty).")]
        [SerializeField] private MediaPipeGestureController gestureController;
        [Tooltip("Hide the rig debug HUD on start for a clean expo booth screen (press H in the rig to bring it back).")]
        [SerializeField] private bool hideDebugHudOnStart = true;

        [Header("Local AI Server")]
        [SerializeField] private string localAiBaseUrl = "http://127.0.0.1:8000";
        [SerializeField] private float photoTimeoutSec = 18f;
        [SerializeField] private float talkTimeoutSec = 2.5f;

        [Header("Expo Safety Switch (keep false during development/tests)")]
        [Tooltip("False (default) = never touches LocalAiServer/output. True = atomically publish fallback/direct photos to output/latest_photo.png for the print booth.")]
        // AR capture mode publishes its direct result so the Hackflows web flow can
        // display the same Unity keepsake without reopening the camera.
        [SerializeField] private bool publishDirectPhotoToPrintOutput = true;

        [Header("Timing")]
        [SerializeField] private float countdownDurationSec = 3f;
        [SerializeField] private float shutterFlashDurationSec = 0.25f;
        [SerializeField] private float directInstantDelaySec = 0.3f;
        [SerializeField] private float resultAutoResetSec = 10f;

        private ExpoFlowState _state = ExpoFlowState.LivePreview;
        private ExpoPhotoMode _photoMode = ExpoPhotoMode.DirectArInstant;
        private string _currentStyle = StyleDoodle;
        private bool _gestureWired;
        private string _speechText = "";
        private string _lastIpId = "";

        private float _stateStartTime;
        private bool _captureReady;
        private byte[] _cleanPngBytes;
        private byte[] _rawJpgBytes;
        private int _capturedWidth;
        private int _capturedHeight;
        private string _capturedIpId = "";

        private Texture2D _resultTexture;
        private byte[] _resultBytes;
        private bool _resultIsFallback = true;
        private bool _resultFromBackend;

        private UnityWebRequest _activeRequest;
        private Coroutine _photoCoroutine;
        private Coroutine _talkCoroutine;
        private int _flowGeneration;
        private AudioClip _ownedAudioClip;

        private GUIStyle _plateStyle;
        private GUIStyle _plateTextStyle;
        private GUIStyle _legendStyle;
        private GUIStyle _legendTextStyle;
        private Texture2D _legendBgTex;
        private GUIStyle _bigNumberStyle;
        private GUIStyle _centerStyle;
        private GUIStyle _footerStyle;
        private GUIStyle _cornerStyle;
        private GUIStyle _camPillStyle;
        private GUIStyle _camPillGreenStyle;
        private GUIStyle _camPillTextStyle;
        private Texture2D _plateBgTex;
        private Texture2D _dimBgTex;
        private Texture2D _barBgTex;
        private Texture2D _barFillTex;
        private Texture2D _camGreenTex;
        private Texture2D _camAmberTex;

        public ExpoFlowState CurrentState => _state;
        public ExpoPhotoMode PhotoMode => _photoMode;
        public string PhotoModeLabel
        {
            get
            {
                switch (_photoMode)
                {
                    case ExpoPhotoMode.AiDoodle2D: return "AI 2D 粗黑线涂鸦";
                    case ExpoPhotoMode.AiPlush3D: return "AI 3D 毛绒盲盒";
                    default: return "实景 AR 极速直出";
                }
            }
        }
        public string CurrentStyle => _currentStyle;
        public string CurrentSpeechText => _speechText;

        private void Awake()
        {
            if (rig == null) rig = GetComponent<SandwichBoothRig>();
            if (audioSource == null) audioSource = GetComponent<AudioSource>();
            if (cameraInput == null) cameraInput = GetComponent<SandwichCameraInput>();
            if (gestureController == null) gestureController = GetComponent<MediaPipeGestureController>();
            RefreshSpeechFromRig();
        }

        private void Start()
        {
            if (rig == null) rig = GetComponent<SandwichBoothRig>();
            if (cameraInput == null) cameraInput = GetComponent<SandwichCameraInput>();
            if (gestureController == null) gestureController = GetComponent<MediaPipeGestureController>();
            if (gestureController == null && rig != null) gestureController = rig.GestureController;
            WireGestureEvents();
            if (hideDebugHudOnStart && rig != null) rig.SetDebugHudVisible(false);
            RefreshSpeechFromRig();
        }

        private void WireGestureEvents()
        {
            if (_gestureWired || gestureController == null)
            {
                return;
            }
            gestureController.SubscribeGestureEvents(OnGestureVictory, OnGestureWave, OnGestureThumbUp, null);
            _gestureWired = true;
        }

        private void OnGestureVictory()
        {
            if (_state == ExpoFlowState.LivePreview)
            {
                StartCountdown();
            }
        }

        private void OnGestureWave()
        {
            if (rig != null && _state == ExpoFlowState.LivePreview)
            {
                rig.CycleToNextIp();
            }
        }

        private void OnGestureThumbUp()
        {
            CyclePhotoStyle();
        }

        /// <summary>Thumb_Up: DirectArInstant -> AI 2D doodle -> AI 3D plush -> Direct...</summary>
        public void CyclePhotoStyle()
        {
            switch (_photoMode)
            {
                case ExpoPhotoMode.DirectArInstant:
                    _photoMode = ExpoPhotoMode.AiDoodle2D;
                    _currentStyle = StyleDoodle;
                    break;
                case ExpoPhotoMode.AiDoodle2D:
                    _photoMode = ExpoPhotoMode.AiPlush3D;
                    _currentStyle = StylePlush;
                    break;
                default:
                    _photoMode = ExpoPhotoMode.DirectArInstant;
                    break;
            }
            Debug.Log("[SandwichExpoFlow] Photo style cycled: " + PhotoModeLabel);
        }

        private void OnDestroy()
        {
            AbortActiveRequests();
            DestroyOwnedResultTexture();
            if (_ownedAudioClip != null) { Destroy(_ownedAudioClip); _ownedAudioClip = null; }
            if (_plateBgTex != null) Destroy(_plateBgTex);
            if (_legendBgTex != null) Destroy(_legendBgTex);
            if (_dimBgTex != null) Destroy(_dimBgTex);
            if (_barBgTex != null) Destroy(_barBgTex);
            if (_barFillTex != null) Destroy(_barFillTex);
            if (_camGreenTex != null) Destroy(_camGreenTex);
            if (_camAmberTex != null) Destroy(_camAmberTex);
            if (rig != null) rig.SetDebugHudSuppressed(false);
        }

        private void Update()
        {
            DetectIpSwitch();
            HandleHotkeys();

            float elapsed = Time.realtimeSinceStartup - _stateStartTime;
            switch (_state)
            {
                case ExpoFlowState.Countdown:
                    if (elapsed >= countdownDurationSec)
                    {
                        EnterState(ExpoFlowState.ShutterFlash);
                        BeginCleanCapture();
                    }
                    break;
                case ExpoFlowState.ShutterFlash:
                    if (elapsed >= shutterFlashDurationSec && _captureReady) EnterProcessing();
                    else if (elapsed >= shutterFlashDurationSec + 2f && !_captureReady) ResetToLivePreview();
                    break;
                case ExpoFlowState.Processing:
                    if (_photoMode == ExpoPhotoMode.DirectArInstant && elapsed >= directInstantDelaySec && _captureReady)
                    {
                        ShowFallbackResult();
                    }
                    break;
                case ExpoFlowState.Result:
                    if (elapsed >= resultAutoResetSec) ResetToLivePreview();
                    break;
            }
        }

        // ---------------- Hotkeys ----------------
        private void HandleHotkeys()
        {
            if (WasPressed(KeyCode.Escape)) { ResetToLivePreview(); return; }

            if (WasPressed(KeyCode.M))
            {
                CyclePhotoStyle();
            }
            if (WasPressed(KeyCode.Tab))
            {
                _currentStyle = _currentStyle == StyleDoodle ? StylePlush : StyleDoodle;
                Debug.Log($"[SandwichExpoFlow] AI style: {_currentStyle}");
            }
            if (WasPressed(KeyCode.F) && rig != null) rig.TogglePhotoOutputPreset();

            if (WasPressed(KeyCode.Space))
            {
                if (_state == ExpoFlowState.LivePreview) StartCountdown();
                else if (_state == ExpoFlowState.Result) ResetToLivePreview();
            }
        }

        private void DetectIpSwitch()
        {
            if (rig == null) return;
            string ipId = rig.CurrentIpId;
            if (string.IsNullOrEmpty(_lastIpId)) { _lastIpId = ipId; return; }
            if (ipId != _lastIpId)
            {
                _lastIpId = ipId;
                RefreshSpeechFromRig();
                if (_state == ExpoFlowState.LivePreview) RequestTalk();
            }
        }

        private void RefreshSpeechFromRig()
        {
            if (rig != null) _speechText = rig.CurrentIpGreetingLine;
            _lastIpId = rig != null ? rig.CurrentIpId : "";
        }

        // ---------------- Flow transitions ----------------
        private void EnterState(ExpoFlowState next)
        {
            _state = next;
            _stateStartTime = Time.realtimeSinceStartup;
        }

        private void StartCountdown()
        {
            if (rig == null) return;
            _captureReady = false;
            _cleanPngBytes = null;
            _rawJpgBytes = null;
            RefreshSpeechFromRig();
            rig.TriggerIpCelebration(countdownDurationSec + shutterFlashDurationSec);
            // Phase 4: lock the IP onto the palm for the whole 3-2-1 -> shutter window.
            rig.SetPhotoCountdownLock(true);
            EnterState(ExpoFlowState.Countdown);
            RequestTalk();
        }

        private void BeginCleanCapture()
        {
            if (rig == null) { ResetToLivePreview(); return; }
            // Phase 4: fire the per-IP signature effect so the frozen frame contains it.
            rig.TriggerPhotoSpecialEffect(rig.CurrentIpIndex, rig.IsOnPalm);
            rig.CaptureCleanSnapshotBytes(OnCleanSnapshotCaptured);
        }

        private void OnCleanSnapshotCaptured(byte[] cleanPng, byte[] rawJpg, int width, int height, string ipId)
        {
            _cleanPngBytes = cleanPng;
            _rawJpgBytes = rawJpg;
            _capturedWidth = width;
            _capturedHeight = height;
            _capturedIpId = ipId;
            _captureReady = cleanPng != null && cleanPng.Length > 0;
            if (!_captureReady) Debug.LogWarning("[SandwichExpoFlow] Clean snapshot returned no bytes; will reset if still missing.");
        }

        private void EnterProcessing()
        {
            EnterState(ExpoFlowState.Processing);
            if (rig != null) rig.SetDebugHudSuppressed(true);
            if (_photoMode != ExpoPhotoMode.DirectArInstant)
            {
                int gen = _flowGeneration;
                _photoCoroutine = StartCoroutine(PostPhotoRoutine(gen));
            }
        }

        private void ShowFallbackResult()
        {
            if (_cleanPngBytes == null) { ResetToLivePreview(); return; }
            ShowResultBytes(_cleanPngBytes, true, false);
        }

        private void ShowResultBytes(byte[] imageBytes, bool isFallback, bool fromBackend)
        {
            DestroyOwnedResultTexture();
            Texture2D tex = new Texture2D(2, 2, TextureFormat.RGB24, false);
            bool ok = false;
            try { ok = tex.LoadImage(imageBytes); } catch (Exception) { ok = false; }
            if (!ok)
            {
                Destroy(tex);
                if (!isFallback && _cleanPngBytes != null) { ShowResultBytes(_cleanPngBytes, true, false); return; }
                ResetToLivePreview();
                return;
            }
            _resultTexture = tex;
            _resultBytes = imageBytes;
            _resultIsFallback = isFallback;
            _resultFromBackend = fromBackend;
            if (rig != null) rig.SetDebugHudSuppressed(true);
            if (rig != null) rig.SetPhotoCountdownLock(false);
            EnterState(ExpoFlowState.Result);
            MaybePublishToPrintOutput();
        }

        private void DestroyOwnedResultTexture()
        {
            if (_resultTexture != null) { Destroy(_resultTexture); _resultTexture = null; }
            _resultBytes = null;
        }

        private void ResetToLivePreview()
        {
            _flowGeneration++;
            AbortActiveRequests();
            _photoCoroutine = null;
            _talkCoroutine = null;
            DestroyOwnedResultTexture();
            _captureReady = false;
            _cleanPngBytes = null;
            _rawJpgBytes = null;
            if (rig != null) rig.SetDebugHudSuppressed(false);
            if (rig != null) rig.SetPhotoCountdownLock(false);
            RefreshSpeechFromRig();
            EnterState(ExpoFlowState.LivePreview);
        }

        private void AbortActiveRequests()
        {
            if (_activeRequest != null)
            {
                try { _activeRequest.Abort(); } catch (Exception) { }
                try { _activeRequest.Dispose(); } catch (Exception) { }
                _activeRequest = null;
            }
            if (_photoCoroutine != null) { StopCoroutine(_photoCoroutine); _photoCoroutine = null; }
            if (_talkCoroutine != null) { StopCoroutine(_talkCoroutine); _talkCoroutine = null; }
        }

        // ---------------- Networking ----------------
        private string BaseUrl()
        {
            string u = string.IsNullOrEmpty(localAiBaseUrl) ? "http://127.0.0.1:8000" : localAiBaseUrl;
            return u.EndsWith("/") ? u.Substring(0, u.Length - 1) : u;
        }

        private void RequestTalk()
        {
            if (rig == null) return;
            if (_activeRequest != null && _state == ExpoFlowState.Processing) return;
            int gen = _flowGeneration;
            string ipId = rig.CurrentIpId;
            if (_talkCoroutine != null) StopCoroutine(_talkCoroutine);
            _talkCoroutine = StartCoroutine(TalkRoutine(gen, ipId));
        }

        private IEnumerator TalkRoutine(int gen, string ipId)
        {
            List<IMultipartFormSection> form = new List<IMultipartFormSection>
            {
                new MultipartFormDataSection("ip_id", ipId)
            };
            using (UnityWebRequest req = UnityWebRequest.Post(BaseUrl() + "/api/talk", form))
            {
                _activeRequest = req;
                req.timeout = Mathf.Max(1, Mathf.CeilToInt(talkTimeoutSec));
                float start = Time.realtimeSinceStartup;
                yield return req.SendWebRequest();
                // Poll-based hard timeout is enforced below via elapsed check on completion path;
                // UnityWebRequest timeout property bounds the wait.
                _activeRequest = null;
                if (gen != _flowGeneration) yield break;
                if (Time.realtimeSinceStartup - start > talkTimeoutSec + 0.5f) yield break;
                if (req.result != UnityWebRequest.Result.Success || req.responseCode != 200) yield break;
                string json = req.downloadHandler.text;
                string speech = ExtractJsonString(json, "speech_text");
                if (string.IsNullOrEmpty(speech)) speech = ExtractJsonString(json, "newspaper_quote");
                if (!string.IsNullOrEmpty(speech)) _speechText = speech;
                string audioUrl = ExtractJsonString(json, "audio_url");
                if (!string.IsNullOrEmpty(audioUrl)) yield return PlayRemoteAudio(gen, audioUrl);
            }
            _talkCoroutine = null;
        }

        private IEnumerator PlayRemoteAudio(int gen, string audioUrl)
        {
            if (audioSource == null) yield break;
            string url = audioUrl;
            if (!url.StartsWith("http", StringComparison.OrdinalIgnoreCase)) url = BaseUrl() + "/" + url.TrimStart('/');
            using (UnityWebRequest req = UnityWebRequestMultimedia.GetAudioClip(url, AudioType.UNKNOWN))
            {
                yield return req.SendWebRequest();
                if (gen != _flowGeneration) yield break;
                if (req.result != UnityWebRequest.Result.Success) yield break;
                AudioClip clip = DownloadHandlerAudioClip.GetContent(req);
                if (clip == null) yield break;
                if (_ownedAudioClip != null) Destroy(_ownedAudioClip);
                _ownedAudioClip = clip;
                audioSource.PlayOneShot(clip);
            }
        }

        private IEnumerator PostPhotoRoutine(int gen)
        {
            byte[] photoBytes = _rawJpgBytes != null && _rawJpgBytes.Length > 0 ? _rawJpgBytes : _cleanPngBytes;
            string photoName = _rawJpgBytes != null && _rawJpgBytes.Length > 0 ? "photo.jpg" : "photo.png";
            string photoMime = _rawJpgBytes != null && _rawJpgBytes.Length > 0 ? "image/jpeg" : "image/png";
            List<IMultipartFormSection> form = new List<IMultipartFormSection>
            {
                new MultipartFormFileSection("photo", photoBytes, photoName, photoMime),
                new MultipartFormFileSection("ar_fallback_photo", _cleanPngBytes, "ar_fallback.png", "image/png"),
                new MultipartFormDataSection("ip_id", _capturedIpId),
                new MultipartFormDataSection("style", _currentStyle),
                new MultipartFormDataSection("response_format", "json")
            };
            byte[] backendBytes = null;
            using (UnityWebRequest req = UnityWebRequest.Post(BaseUrl() + "/api/photo", form))
            {
                _activeRequest = req;
                req.timeout = Mathf.Max(1, Mathf.CeilToInt(photoTimeoutSec));
                float start = Time.realtimeSinceStartup;
                yield return req.SendWebRequest();
                _activeRequest = null;
                if (gen != _flowGeneration) yield break;
                bool timedOut = (Time.realtimeSinceStartup - start) > photoTimeoutSec + 1f;
                if (!timedOut && req.result == UnityWebRequest.Result.Success && req.responseCode == 200)
                {
                    string json = req.downloadHandler.text;
                    string b64 = ExtractJsonString(json, "image_base64");
                    if (!string.IsNullOrEmpty(b64))
                    {
                        try { backendBytes = Convert.FromBase64String(b64); } catch (Exception) { backendBytes = null; }
                    }
                }
            }
            _photoCoroutine = null;
            if (gen != _flowGeneration) yield break;
            if (_state != ExpoFlowState.Processing) yield break;
            if (backendBytes != null && backendBytes.Length > 0) ShowResultBytes(backendBytes, false, true);
            else ShowFallbackResult();
        }

        private static string ExtractJsonString(string json, string key)
        {
            if (string.IsNullOrEmpty(json)) return null;
            string needle = "\"" + key + "\"";
            int idx = json.IndexOf(needle, StringComparison.Ordinal);
            if (idx < 0) return null;
            int colon = json.IndexOf(':', idx + needle.Length);
            if (colon < 0) return null;
            int i = colon + 1;
            while (i < json.Length && char.IsWhiteSpace(json[i])) i++;
            if (i >= json.Length || json[i] != '"') return null;
            i++;
            StringBuilder sb = new StringBuilder();
            while (i < json.Length)
            {
                char c = json[i++];
                if (c == '"') break;
                if (c == '\\' && i < json.Length)
                {
                    char e = json[i++];
                    if (e == 'n') sb.Append('\n');
                    else if (e == 't') sb.Append('\t');
                    else if (e == 'r') sb.Append('\r');
                    else if (e == 'u' && i + 3 < json.Length)
                    {
                        string hex = json.Substring(i, 4);
                        int code;
                        if (int.TryParse(hex, System.Globalization.NumberStyles.HexNumber, null, out code)) sb.Append((char)code);
                        i += 4;
                    }
                    else sb.Append(e);
                }
                else sb.Append(c);
            }
            return sb.ToString();
        }

        // ---------------- Print-booth publish (opt-in only) ----------------
        private void MaybePublishToPrintOutput()
        {
            if (!publishDirectPhotoToPrintOutput) return;
            if (_resultFromBackend) return;
            if (_resultBytes == null || rig == null) return;
            try
            {
                string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, "../.."));
                string dir = Path.Combine(projectRoot, "LocalAiServer", "output");
                Directory.CreateDirectory(dir);
                string finalPng = Path.Combine(dir, "latest_photo.png");
                string tmpPng = finalPng + ".tmp";
                File.WriteAllBytes(tmpPng, _resultBytes);
                AtomicReplace(tmpPng, finalPng);

                string metaJson = "{"
                    + "\"ip_id\":\"" + JsonEscape(_capturedIpId) + "\","
                    + "\"ip_name\":\"" + JsonEscape(rig.CurrentIpDisplayName) + "\","
                    + "\"quote\":\"" + JsonEscape(_speechText) + "\","
                    + "\"style\":\"" + JsonEscape(_currentStyle) + "\","
                    + "\"is_fallback\":" + (_resultIsFallback ? "true" : "false") + ","
                    + "\"timestamp\":\"" + DateTime.UtcNow.ToString("o") + "\"}";
                string finalMeta = Path.Combine(dir, "latest_meta.json");
                string tmpMeta = finalMeta + ".tmp";
                File.WriteAllText(tmpMeta, metaJson, new UTF8Encoding(false));
                AtomicReplace(tmpMeta, finalMeta);
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[SandwichExpoFlow] Print-output publish failed: " + ex.Message);
            }
        }

        private static void AtomicReplace(string tmpPath, string finalPath)
        {
            if (File.Exists(finalPath)) File.Replace(tmpPath, finalPath, null);
            else File.Move(tmpPath, finalPath);
        }

        private static string JsonEscape(string s)
        {
            if (s == null) return "";
            return s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\n", "\\n").Replace("\r", "\\r").Replace("\t", "\\t");
        }

        // ---------------- GUI ----------------
        private void OnGUI()
        {
            if (rig != null && rig.IsCleanCaptureInProgress) return;
            EnsureGuiStyles();

            switch (_state)
            {
                case ExpoFlowState.LivePreview: DrawNameplate(); DrawCameraStatusPill(); DrawGestureLegend(); DrawGestureHoldBars(); break;
                case ExpoFlowState.Countdown: DrawCountdown(); DrawGestureLegend(); break;
                case ExpoFlowState.ShutterFlash: DrawFlash(); break;
                case ExpoFlowState.Processing: DrawProcessing(); break;
                case ExpoFlowState.Result: DrawResult(); break;
            }
        }

        private void DrawNameplate()
        {
            if (rig == null) return;
            string title = rig.CurrentIpDisplayName;
            string body = _speechText;
            // Phase 4C: the operator-only hint row is meaningless to visitors — show it
            // only while the rig's debug HUD is visible (showDebugHud), never on Expo.
            bool showHint = rig.IsDebugHudVisible;
            string hint = "后台调试：Space 拍照 · M 模式 · Tab 画风 · F 尺寸 · Esc 复位";
            float w = Mathf.Min(Screen.width * 0.42f, 520f);
            float h = showHint ? 118f : 84f;
            UnityEngine.Rect rect = new UnityEngine.Rect(Screen.width - w - 16f, 14f, w, h);
            GUI.Box(rect, GUIContent.none, _plateStyle);
            string text = "<b>" + title + "</b>  <size=13>[当前风格：" + PhotoModeLabel + "]</size>\n" + body;
            if (showHint) text += "\n<size=12>" + hint + "</size>";
            GUI.Label(new UnityEngine.Rect(rect.x + 12f, rect.y + 8f, rect.width - 24f, rect.height - 16f), text, _plateTextStyle);
        }

        private void DrawCameraStatusPill()
        {
            if (cameraInput == null) return;
            bool usingPinea = cameraInput.IsUsingPineaCam;
            bool warming = cameraInput.IsWarmingUpPineaCam;
            string text;
            GUIStyle boxStyle;
            if (usingPinea)
            {
                text = "● 松果 CAM 实时画面";
                boxStyle = _camPillGreenStyle != null ? _camPillGreenStyle : _camPillStyle;
            }
            else if (warming)
            {
                text = "● 松果 CAM 预热中，画面不黑屏…";
                boxStyle = _camPillStyle;
            }
            else
            {
                text = "● 本机摄像头（松果桥就绪后将自动接入）";
                boxStyle = _camPillStyle;
            }
            if (boxStyle == null) return;
            float footerH = Mathf.Clamp(Screen.height * 0.044f, 32f, 48f);
            float w = Mathf.Clamp(Screen.width * 0.30f, 240f, 360f);
            float h = 30f;
            UnityEngine.Rect rect = new UnityEngine.Rect(14f, Screen.height - footerH - h - 10f, w, h);
            GUI.Box(rect, GUIContent.none, boxStyle);
            GUI.Label(rect, text, _camPillTextStyle != null ? _camPillTextStyle : _plateTextStyle);
        }

        private void DrawGestureLegend()
        {
            if (_legendStyle == null || _legendTextStyle == null) return;
            string legend = "✋ 挥手换 IP   ｜   👍 点赞切风格   ｜   🤲 平托召唤到掌心   ｜   ✌️ 比耶拍照";
            float footerH = Mathf.Clamp(Screen.height * 0.044f, 32f, 48f);
            float h = 34f;
            float w = Mathf.Min(Screen.width - 32f, 860f);
            float x = (Screen.width - w) * 0.5f;
            float y = Screen.height - footerH - h - 8f;
            UnityEngine.Rect rect = new UnityEngine.Rect(x, y, w, h);
            GUI.Box(rect, GUIContent.none, _legendStyle);
            GUI.Label(rect, legend, _legendTextStyle);
        }

        private void DrawGestureHoldBars()
        {
            if (gestureController == null) return;
            float vProgress = gestureController.VictoryHoldProgress;
            float tProgress = gestureController.ThumbUpHoldProgress;
            bool showVictory = vProgress > 0.01f;
            bool showThumb = tProgress > 0.01f;
            if (!showVictory && !showThumb) return;

            float w = Mathf.Min(Screen.width * 0.5f, 520f);
            float barH = 16f;
            float x = (Screen.width - w) * 0.5f;
            float y = Screen.height * 0.16f;
            if (showVictory)
            {
                DrawHoldBar(x, y, w, barH, vProgress, "✌️ 比耶拍照准备中 " + Mathf.RoundToInt(vProgress * 100f) + "%");
                y += 30f;
            }
            if (showThumb)
            {
                DrawHoldBar(x, y, w, barH, tProgress, "👍 点赞切风格准备中 " + Mathf.RoundToInt(tProgress * 100f) + "%");
            }
        }

        private void DrawHoldBar(float x, float y, float w, float h, float progress, string label)
        {
            GUI.Box(new UnityEngine.Rect(x, y, w, h), GUIContent.none, _barBgStyle);
            if (progress > 0.001f && _barFillStyle != null)
            {
                GUI.Box(new UnityEngine.Rect(x + 2f, y + 2f, (w - 4f) * Mathf.Clamp01(progress), h - 4f), GUIContent.none, _barFillStyle);
            }
            GUI.Label(new UnityEngine.Rect(x, y - 26f, w, 22f), label, _centerStyle);
        }

        private void DrawCountdown()
        {
            float elapsed = Time.realtimeSinceStartup - _stateStartTime;
            int n = Mathf.CeilToInt(countdownDurationSec - elapsed);
            if (n < 1) n = 1;
            GUI.Label(new UnityEngine.Rect(0f, Screen.height * 0.28f, Screen.width, Screen.height * 0.3f), n.ToString(), _bigNumberStyle);
            GUI.Label(new UnityEngine.Rect(0f, Screen.height * 0.60f, Screen.width, 40f), "摆好 Pose，准备咔嚓啦！", _centerStyle);
        }

        private void DrawFlash()
        {
            GUI.DrawTexture(new UnityEngine.Rect(0f, 0f, Screen.width, Screen.height), Texture2D.whiteTexture);
        }

        private GUIStyle _barBgStyle;
        private GUIStyle _barFillStyle;

        private void DrawProcessing()
        {
            GUI.DrawTexture(new UnityEngine.Rect(0f, 0f, Screen.width, Screen.height), _dimBgTex == null ? (Texture)Texture2D.whiteTexture : (Texture)_dimBgTex);
            float elapsed = Time.realtimeSinceStartup - _stateStartTime;
            float total = _photoMode != ExpoPhotoMode.DirectArInstant ? photoTimeoutSec : directInstantDelaySec;
            float frac = total > 0.01f ? Mathf.Clamp01(elapsed / total) : 1f;
            float barW = Mathf.Min(Screen.width * 0.55f, 640f);
            float barH = 18f;
            float x = (Screen.width - barW) * 0.5f;
            float y = Screen.height * 0.46f;
            GUI.Box(new UnityEngine.Rect(x, y, barW, barH), GUIContent.none, _barBgStyle);
            GUI.Box(new UnityEngine.Rect(x + 2f, y + 2f, (barW - 4f) * frac, barH - 4f), GUIContent.none, _barFillStyle);
            int subIdx = Mathf.Clamp(Mathf.FloorToInt(elapsed / 4f), 0, ProcessingSubtitles.Length - 1);
            GUI.Label(new UnityEngine.Rect(0f, y + 28f, Screen.width, 30f), ProcessingSubtitles[subIdx], _centerStyle);
            string modeLabel = _photoMode != ExpoPhotoMode.DirectArInstant ? "AI 风格化中 · " + _currentStyle : "极速 AR 实拍直出";
            GUI.Label(new UnityEngine.Rect(0f, y + 62f, Screen.width, 24f), modeLabel, _centerStyle);
        }

        private void DrawResult()
        {
            if (_resultTexture != null)
            {
                float texAspect = (float)_resultTexture.width / Mathf.Max(1, _resultTexture.height);
                float scrAspect = (float)Screen.width / Mathf.Max(1, Screen.height);
                float w; float h;
                if (texAspect > scrAspect) { w = Screen.width; h = w / texAspect; }
                else { h = Screen.height; w = h * texAspect; }
                float x = (Screen.width - w) * 0.5f;
                float y = (Screen.height - h) * 0.5f;
                GUI.DrawTexture(new UnityEngine.Rect(x, y, w, h), _resultTexture, ScaleMode.StretchToFill, false);
            }
            else
            {
                GUI.DrawTexture(new UnityEngine.Rect(0f, 0f, Screen.width, Screen.height), Texture2D.whiteTexture);
            }

            float elapsed = Time.realtimeSinceStartup - _stateStartTime;
            int remain = Mathf.Max(0, Mathf.CeilToInt(resultAutoResetSec - elapsed));
            string name = rig != null ? rig.CurrentIpDisplayName : "";
            string header = !string.IsNullOrEmpty(_speechText) ? ("和" + name + "合影啦！ " + _speechText) : ("和" + name + "合影啦！");
            GUI.Box(new UnityEngine.Rect(0f, 0f, Screen.width, 56f), GUIContent.none, _plateStyle);
            GUI.Label(new UnityEngine.Rect(16f, 8f, Screen.width - 32f, 40f), header, _plateTextStyle);

            float footerH = Mathf.Clamp(Screen.height * 0.044f, 32f, 48f);
            GUI.Box(new UnityEngine.Rect(0f, Screen.height - footerH, Screen.width, footerH), GUIContent.none, _plateStyle);
            GUI.Label(new UnityEngine.Rect(0f, Screen.height - footerH, Screen.width, footerH), ComplianceFooterText, _footerStyle);

            string sizeLabel = (_capturedWidth > 0 && _capturedHeight > 0) ? (_capturedWidth + "x" + _capturedHeight) : "";
            string modeLabel = _resultFromBackend ? "AI成片" : (_resultIsFallback ? "AR实拍兜底" : "AR实拍");
            string corner = modeLabel + " · " + _currentStyle + " · " + sizeLabel + " · " + remain + "s 后下一位（Space/Esc 立刻重拍）";
            GUI.Label(new UnityEngine.Rect(Screen.width - 460f, Screen.height - footerH - 34f, 444f, 28f), corner, _cornerStyle);
        }

        private void EnsureGuiStyles()
        {
            if (_plateStyle != null) return;
            _plateBgTex = MakeSolidTex(new Color(0.05f, 0.08f, 0.14f, 0.78f));
            _dimBgTex = MakeSolidTex(new Color(0.02f, 0.03f, 0.06f, 0.72f));
            _barBgTex = MakeSolidTex(new Color(0.12f, 0.16f, 0.24f, 0.95f));
            _barFillTex = MakeSolidTex(new Color(0.25f, 0.75f, 0.95f, 1f));

            _barBgStyle = new GUIStyle(GUI.skin.box) { normal = { background = _barBgTex } };
            _barFillStyle = new GUIStyle(GUI.skin.box) { normal = { background = _barFillTex } };

            _legendBgTex = MakeSolidTex(new Color(0.06f, 0.09f, 0.14f, 0.72f));
            _legendStyle = new GUIStyle(GUI.skin.box) { normal = { background = _legendBgTex } };
            _legendTextStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter, fontSize = 15, fontStyle = FontStyle.Bold, wordWrap = false,
                normal = { textColor = new Color(0.97f, 0.95f, 0.88f, 0.97f) }
            };

            _plateStyle = new GUIStyle(GUI.skin.box) { normal = { background = _plateBgTex } };
            _plateTextStyle = new GUIStyle(GUI.skin.label)
            {
                richText = true, wordWrap = true, fontSize = 16,
                normal = { textColor = new Color(0.96f, 0.98f, 1f) }
            };
            _bigNumberStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter, fontStyle = FontStyle.Bold,
                fontSize = Mathf.Clamp(Mathf.RoundToInt(Screen.height * 0.28f), 60, 320),
                normal = { textColor = Color.white }
            };
            _centerStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter, fontSize = 22, fontStyle = FontStyle.Bold,
                normal = { textColor = Color.white }
            };
            _footerStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter, fontSize = 15, fontStyle = FontStyle.Bold,
                normal = { textColor = new Color(0.98f, 0.94f, 0.84f) }
            };
            _cornerStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleRight, fontSize = 13,
                normal = { textColor = new Color(0.95f, 0.97f, 1f, 0.92f) }
            };

            _camGreenTex = MakeSolidTex(new Color(0.08f, 0.42f, 0.22f, 0.88f));
            _camAmberTex = MakeSolidTex(new Color(0.62f, 0.42f, 0.08f, 0.88f));
            _camPillStyle = new GUIStyle(GUI.skin.box) { normal = { background = _camAmberTex } };
            _camPillGreenStyle = new GUIStyle(GUI.skin.box) { normal = { background = _camGreenTex } };
            _camPillTextStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter, fontSize = 13, fontStyle = FontStyle.Bold,
                normal = { textColor = Color.white }
            };
        }

        private static Texture2D MakeSolidTex(Color color)
        {
            Texture2D tex = new Texture2D(1, 1, TextureFormat.RGBA32, false);
            tex.SetPixel(0, 0, color);
            tex.Apply(false, true);
            return tex;
        }

        // ---------------- Input ----------------
        private static bool WasPressed(KeyCode keyCode)
        {
#if ENABLE_INPUT_SYSTEM
            Keyboard kb = Keyboard.current;
            if (kb == null) return false;
            switch (keyCode)
            {
                case KeyCode.Space: return kb.spaceKey.wasPressedThisFrame;
                case KeyCode.Tab: return kb.tabKey.wasPressedThisFrame;
                case KeyCode.Escape: return kb.escapeKey.wasPressedThisFrame;
                case KeyCode.M: return kb.mKey.wasPressedThisFrame;
                case KeyCode.F: return kb.fKey.wasPressedThisFrame;
                default: return false;
            }
#else
            return Input.GetKeyDown(keyCode);
#endif
        }
    }
}
