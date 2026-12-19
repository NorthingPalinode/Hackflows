using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
#if HAS_MEDIAPIPE_UNITY_PLUGIN
using Mediapipe;
using Mediapipe.Tasks.Components.Containers;
using Mediapipe.Tasks.Core;
using Mediapipe.Tasks.Vision.Core;
using Mediapipe.Tasks.Vision.GestureRecognizer;
#endif

namespace QingdaoDoorHouse.Sandwich
{
    /// <summary>
    /// Phase 4 two-hand pure-gesture engine (MediaPipe GestureRecognizer, CPU, VIDEO mode, ~15 FPS):
    /// 1) Palm cradle (21-landmark geometry): side-up / flat supporting palm summons the IP onto the palm.
    /// 2) Victory (classifier OR geometry fallback, works tilted/sideways): hold 0.45s -> photo.
    /// 3) Wave (Open_Palm + fast lateral swing): cycle IP.
    /// 4) Thumb_Up (classifier): hold 0.55s -> cycle photo style.
    /// Screen-space landmarks: sx = mirror ? 1-x : x, sy = 1-y (MediaPipe y=0 is top, Unity y=0 is bottom).
    /// Feed it each frame via ProcessFrame(cameraInput.CurrentTexture); the Rig drives it.
    /// </summary>
    public class MediaPipeGestureController : MonoBehaviour
    {
        private const string GestureModelFileName = "gesture_recognizer.bytes";

        [Header("Wiring (auto-resolved from this GameObject when empty)")]
        [SerializeField] private SandwichCameraInput cameraInput;

        [Header("Inference")]
        [Tooltip("Mirror the live-reality display so hand world positions land on the visible hand. Auto-synced from SandwichCameraInput.IsMirrored in Start.")]
        [SerializeField] private bool mirrorHorizontally = true;
        [SerializeField, Range(5f, 30f)] private float targetFps = 15f;
        [SerializeField] private int inputWidth = 384;
        [SerializeField] private int inputHeight = 216;

        [Header("Gesture Timing")]
        [SerializeField, Range(0.1f, 2f)] private float victoryHoldSeconds = 0.45f;
        [SerializeField, Range(0.1f, 2f)] private float thumbUpHoldSeconds = 0.55f;
        [SerializeField, Range(0.4f, 2.5f)] private float palmExitGraceSeconds = 0.8f;
        [SerializeField, Range(0.5f, 5f)] private float victoryCooldownSeconds = 2.5f;
        [SerializeField, Range(0.5f, 5f)] private float thumbUpCooldownSeconds = 1.8f;
        [SerializeField, Range(0.5f, 5f)] private float waveCooldownSeconds = 1.8f;

        // ---- Public outputs (read by SandwichBoothRig / SandwichExpoFlow) ----
        public event Action OnVictoryPhotoTriggered;
        public event Action OnWaveNextIpTriggered;
        public event Action OnThumbUpCycleStyleTriggered;
        public event Action<bool> OnPalmCradleChanged;

        public bool IsPalmCradleActive => _palmActive;
        /// <summary>Smoothed palm anchor in screen viewport coords (x 0 left -> 1 right, y 0 bottom -> 1 top), already mirror-corrected.</summary>
        public Vector2 PalmAnchorViewport => _palmAnchor;
        /// <summary>0.85 (hand far) .. 1.25 (hand near) scale multiplier derived from wrist->middle-tip length.</summary>
        public float PalmScaleFactor => _palmScaleFactor;
        public float VictoryHoldProgress => victoryHoldSeconds > 0.001f ? Mathf.Clamp01(_victoryHoldTime / victoryHoldSeconds) : 0f;
        public float ThumbUpHoldProgress => thumbUpHoldSeconds > 0.001f ? Mathf.Clamp01(_thumbUpHoldTime / thumbUpHoldSeconds) : 0f;
        public bool IsVictoryDetected => _victoryDetected;
        public bool IsThumbUpDetected => _thumbUpDetected;
        public int DetectedHandCount => _lastHandCount;
        public string StatusText => _statusText;
        public bool IsRecognizerReady => _recognizerReady;

        public bool MirrorHorizontally
        {
            get => mirrorHorizontally;
            set => mirrorHorizontally = value;
        }

        private bool _palmActive;
        private Vector2 _palmAnchor = new Vector2(0.5f, 0.35f);
        private float _palmScaleFactor = 1f;
        private float _palmLostTime = -100f;
        private bool _hasPalmAnchor;

        private bool _victoryDetected;
        private bool _thumbUpDetected;
        private float _victoryHoldTime;
        private float _thumbUpHoldTime;
        private float _victoryCooldownEnd = -100f;
        private float _thumbUpCooldownEnd = -100f;
        private float _waveCooldownEnd = -100f;

        // Wave tracking: recent (time, palmCenterX) samples of an upright open palm.
        private readonly List<Vector2> _waveSamples = new List<Vector2>();
        private float _lastFrameTime;
        private long _lastTimestampMs;
        private int _lastHandCount;
        private string _statusText = "正在初始化双手手势识别...";

        private RenderTexture _inputRT;
        private Texture2D _readableTexture;
        private bool _recognizerReady;

#if HAS_MEDIAPIPE_UNITY_PLUGIN
        private GestureRecognizer _recognizer;
        private GestureRecognizerResult _result;
#endif

        private void Awake()
        {
            inputWidth = Mathf.Clamp(inputWidth, 160, 640);
            inputHeight = Mathf.Clamp(inputHeight, 120, 480);
            if (cameraInput == null)
            {
                cameraInput = GetComponent<SandwichCameraInput>();
            }
            if (cameraInput != null)
            {
                mirrorHorizontally = cameraInput.IsMirrored;
            }
            InitializeRecognizer();
        }

        private void OnDestroy()
        {
#if HAS_MEDIAPIPE_UNITY_PLUGIN
            DisposeRecognizer();
#endif
            if (_inputRT != null)
            {
                _inputRT.Release();
                Destroy(_inputRT);
                _inputRT = null;
            }
            if (_readableTexture != null)
            {
                Destroy(_readableTexture);
                _readableTexture = null;
            }
            OnVictoryPhotoTriggered = null;
            OnWaveNextIpTriggered = null;
            OnThumbUpCycleStyleTriggered = null;
            OnPalmCradleChanged = null;
        }

        /// <summary>
        /// Feed the latest camera texture. Internally throttled to targetFps and downsampled.
        /// Safe to call every frame; no-ops while the recognizer is not ready.
        /// </summary>
        public void ProcessFrame(Texture sourceTexture)
        {
            if (sourceTexture == null || !_recognizerReady)
            {
                return;
            }

            float now = Time.realtimeSinceStartup;
            float minInterval = targetFps > 0.01f ? 1f / targetFps : 0f;
            if (now - _lastFrameTime < minInterval)
            {
                return;
            }
            float dt = Mathf.Max(0.001f, now - _lastFrameTime);
            _lastFrameTime = now;

#if HAS_MEDIAPIPE_UNITY_PLUGIN
            if (!TryReadDownsampled(sourceTexture))
            {
                return;
            }

            long timestampMs = (long)(now * 1000f);
            if (timestampMs <= _lastTimestampMs)
            {
                timestampMs = _lastTimestampMs + 1;
            }
            _lastTimestampMs = timestampMs;

            using (var mpImage = new Mediapipe.Image(_readableTexture))
            {
                bool ok = false;
                try
                {
                    ok = _recognizer.TryRecognizeForVideo(mpImage, timestampMs, null, ref _result);
                }
                catch (Exception ex)
                {
                    _statusText = "手势识别异常: " + ex.Message;
                    return;
                }

                if (ok)
                {
                    AnalyzeResult(dt, now);
                }
                else
                {
                    OnNoHands(dt, now);
                }
            }
#endif
        }

#if HAS_MEDIAPIPE_UNITY_PLUGIN
        private bool TryReadDownsampled(Texture source)
        {
            if (_inputRT == null || _inputRT.width != inputWidth || _inputRT.height != inputHeight)
            {
                if (_inputRT != null)
                {
                    _inputRT.Release();
                    Destroy(_inputRT);
                }
                if (_readableTexture != null)
                {
                    Destroy(_readableTexture);
                }
                _inputRT = new RenderTexture(inputWidth, inputHeight, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB)
                {
                    name = "Sandwich_GestureInputRT"
                };
                _readableTexture = new Texture2D(inputWidth, inputHeight, TextureFormat.RGB24, false)
                {
                    name = "Sandwich_GestureReadable",
                    wrapMode = TextureWrapMode.Clamp,
                    filterMode = FilterMode.Bilinear
                };
            }

            // Blit flipped vertically: MediaPipe expects row 0 = image top.
            RenderTexture prev = RenderTexture.active;
            try
            {
                Graphics.Blit(source, _inputRT, new Vector2(1f, -1f), new Vector2(0f, 1f));
                RenderTexture.active = _inputRT;
                _readableTexture.ReadPixels(new UnityEngine.Rect(0, 0, inputWidth, inputHeight), 0, 0, false);
                _readableTexture.Apply(false, false);
            }
            catch (Exception)
            {
                return false;
            }
            finally
            {
                RenderTexture.active = prev;
            }
            return true;
        }

        private void AnalyzeResult(float dt, float now)
        {
            List<NormalizedLandmarks> hands = _result.handLandmarks;
            int count = hands != null ? hands.Count : 0;
            _lastHandCount = count;
            if (count == 0)
            {
                OnNoHands(dt, now);
                return;
            }

            // Convert every hand to screen space once (y up), keep raw x/y beside it.
            var screenPts = new List<Vector2[]>();
            for (int h = 0; h < count; h++)
            {
                List<Mediapipe.Tasks.Components.Containers.NormalizedLandmark> lms = hands[h].landmarks;
                if (lms == null || lms.Count < 21)
                {
                    screenPts.Add(null);
                    continue;
                }
                var pts = new Vector2[21];
                for (int i = 0; i < 21; i++)
                {
                    float lx = lms[i].x;
                    float ly = lms[i].y;
                    pts[i] = new Vector2(mirrorHorizontally ? 1f - lx : lx, 1f - ly);
                }
                screenPts.Add(pts);
            }

            // ---- 1) Palm cradle (geometry) ----
            int cradleHand = -1;
            float cradleScore = float.NegativeInfinity;
            for (int h = 0; h < count; h++)
            {
                Vector2[] p = screenPts[h];
                if (p == null) continue;
                if (!IsPalmCradlePose(p)) continue;
                // Prefer the hand nearest the previous anchor (stable tracking); otherwise the largest/lowest hand.
                Vector2 anchor = ComputePalmAnchor(p);
                float score;
                if (_hasPalmAnchor && _palmActive)
                {
                    score = -Vector2.Distance(anchor, _palmAnchor);
                }
                else
                {
                    float handLen = Vector2.Distance(p[0], p[12]);
                    score = handLen * 2f - anchor.y;
                }
                if (score > cradleScore)
                {
                    cradleScore = score;
                    cradleHand = h;
                }
            }

            if (cradleHand >= 0)
            {
                Vector2[] p = screenPts[cradleHand];
                Vector2 anchor = ComputePalmAnchor(p);
                float k = 1f - Mathf.Exp(-dt * 10f);
                _palmAnchor = _hasPalmAnchor ? Vector2.Lerp(_palmAnchor, anchor, k) : anchor;
                _hasPalmAnchor = true;
                float len = Vector2.Distance(p[0], p[12]);
                float targetScale = Mathf.Clamp(len / 0.28f, 0.85f, 1.25f);
                _palmScaleFactor = Mathf.Lerp(_palmScaleFactor, targetScale, k);
                _palmLostTime = now;
                if (!_palmActive)
                {
                    _palmActive = true;
                    RaisePalmCradleChanged(true);
                }
            }
            else if (_palmActive && now - _palmLostTime > palmExitGraceSeconds)
            {
                _palmActive = false;
                _hasPalmAnchor = false;
                RaisePalmCradleChanged(false);
            }

            // ---- 2) Victory (other hand only) ----
            bool victoryNow = false;
            bool thumbUpNow = false;
            bool waveNow = false;
            for (int h = 0; h < count; h++)
            {
                Vector2[] p = screenPts[h];
                if (p == null) continue;
                string gestureName;
                float gestureScore;
                GetTopGesture(h, out gestureName, out gestureScore);

                if (h != cradleHand)
                {
                    bool classifierVictory = string.Equals(gestureName, "Victory", StringComparison.Ordinal) && gestureScore >= 0.50f;
                    if (classifierVictory || IsVictoryGeometry(p))
                    {
                        victoryNow = true;
                    }
                }

                if (string.Equals(gestureName, "Thumb_Up", StringComparison.Ordinal) && gestureScore >= 0.55f)
                {
                    thumbUpNow = true;
                }

                if (IsWavePose(p))
                {
                    waveNow = true;
                    TrackWave(p[9].x, now);
                }
            }
            if (!waveNow)
            {
                _waveSamples.Clear();
            }

            _victoryDetected = victoryNow;
            _thumbUpDetected = thumbUpNow;

            if (victoryNow)
            {
                _victoryHoldTime += dt;
                if (_victoryHoldTime >= victoryHoldSeconds && now >= _victoryCooldownEnd)
                {
                    _victoryCooldownEnd = now + victoryCooldownSeconds;
                    _victoryHoldTime = 0f;
                    RaiseVictory();
                }
            }
            else
            {
                _victoryHoldTime = 0f;
            }

            if (thumbUpNow)
            {
                _thumbUpHoldTime += dt;
                if (_thumbUpHoldTime >= thumbUpHoldSeconds && now >= _thumbUpCooldownEnd)
                {
                    _thumbUpCooldownEnd = now + thumbUpHoldSeconds + thumbUpCooldownSeconds;
                    _thumbUpHoldTime = 0f;
                    RaiseThumbUp();
                }
            }
            else
            {
                _thumbUpHoldTime = 0f;
            }

            _statusText = "双手手势就绪：" + count + " 只手" + (_palmActive ? " · 托举中" : "");
        }

        private void TrackWave(float palmCenterX, float now)
        {
            _waveSamples.Add(new Vector2(now, palmCenterX));
            float minX = palmCenterX;
            float maxX = palmCenterX;
            for (int i = _waveSamples.Count - 1; i >= 0; i--)
            {
                if (now - _waveSamples[i].x > 0.65f)
                {
                    _waveSamples.RemoveAt(i);
                    continue;
                }
                minX = Mathf.Min(minX, _waveSamples[i].y);
                maxX = Mathf.Max(maxX, _waveSamples[i].y);
            }

            if (maxX - minX >= 0.16f && now >= _waveCooldownEnd)
            {
                _waveCooldownEnd = now + waveCooldownSeconds;
                _waveSamples.Clear();
                RaiseWave();
            }
        }

        private void OnNoHands(float dt, float now)
        {
            _lastHandCount = 0;
            _victoryDetected = false;
            _thumbUpDetected = false;
            _victoryHoldTime = 0f;
            _thumbUpHoldTime = 0f;
            _waveSamples.Clear();
            if (_palmActive && now - _palmLostTime > palmExitGraceSeconds)
            {
                _palmActive = false;
                _hasPalmAnchor = false;
                RaisePalmCradleChanged(false);
            }
            _statusText = "双手手势就绪：未检测到手";
        }

        // ---- Geometry predicates (all in screen space, y up) ----

        private static float Dist(Vector2 a, Vector2 b) => Vector2.Distance(a, b);

        private static bool FingerExtended(Vector2[] p, int tip, int mcp)
        {
            return Dist(p[tip], p[0]) > Dist(p[mcp], p[0]) * 1.32f;
        }

        private static bool IsPalmCradlePose(Vector2[] p)
        {
            // Fingers mostly extended (index/middle/ring).
            if (!FingerExtended(p, 8, 5) || !FingerExtended(p, 12, 9) || !FingerExtended(p, 16, 13))
            {
                return false;
            }

            // Palm axis (wrist -> middle tip) is horizontal-ish or diagonal-up, never pointing down.
            Vector2 axis = p[12] - p[0];
            if (axis.sqrMagnitude < 0.0001f)
            {
                return false;
            }
            if (Mathf.Abs(axis.x) < Mathf.Abs(axis.y) * 0.75f)
            {
                return false; // vertical palm: wave / victory territory, not a cradle
            }
            if (axis.y < -Mathf.Abs(axis.x) * 0.35f)
            {
                return false; // fingers clearly pointing down
            }
            return true;
        }

        private static bool IsVictoryGeometry(Vector2[] p)
        {
            // Index + middle extended, ring + pinky curled in.
            bool indexUp = Dist(p[8], p[0]) > Dist(p[6], p[0]) * 1.15f;
            bool middleUp = Dist(p[12], p[0]) > Dist(p[10], p[0]) * 1.15f;
            bool ringCurled = Dist(p[16], p[0]) < Dist(p[14], p[0]) * 1.15f;
            bool pinkyCurled = Dist(p[20], p[0]) < Dist(p[18], p[0]) * 1.15f;
            bool spread = Dist(p[8], p[12]) > Dist(p[5], p[9]) * 0.45f;
            return indexUp && middleUp && ringCurled && pinkyCurled && spread;
        }

        private static bool IsWavePose(Vector2[] p)
        {
            if (!FingerExtended(p, 8, 5) || !FingerExtended(p, 12, 9) ||
                !FingerExtended(p, 16, 13) || !FingerExtended(p, 20, 17))
            {
                return false;
            }
            // Upright palm: wrist -> middle tip mostly vertical (sideways victory/cradle excluded).
            Vector2 axis = p[12] - p[0];
            return Mathf.Abs(axis.y) > Mathf.Abs(axis.x) * 0.9f && axis.y > 0f;
        }

        private static Vector2 ComputePalmAnchor(Vector2[] p)
        {
            Vector2 anchor = p[9] * 0.45f + p[5] * 0.30f + p[0] * 0.25f;
            anchor.y += 0.035f; // feet rest just above the palm surface
            return anchor;
        }

        private void GetTopGesture(int handIndex, out string name, out float score)
        {
            name = "";
            score = 0f;
            if (_result.gestures == null || handIndex >= _result.gestures.Count)
            {
                return;
            }
            List<Category> cats = _result.gestures[handIndex].categories;
            if (cats == null || cats.Count == 0)
            {
                return;
            }
            Category best = cats[0];
            for (int i = 1; i < cats.Count; i++)
            {
                if (cats[i].score > best.score)
                {
                    best = cats[i];
                }
            }
            name = best.categoryName;
            score = best.score;
        }

        private void RaisePalmCradleChanged(bool active)
        {
            Action<bool> handler = OnPalmCradleChanged;
            if (handler != null)
            {
                handler(active);
            }
        }

        // Events are stored via fields so Raise() can stay tiny; public events forward to them.
        private Action _onVictory;
        private Action _onWave;
        private Action _onThumbUp;

        private static void Raise(Action handler)
        {
            if (handler != null)
            {
                handler();
            }
        }

        private void RaiseVictory()
        {
            Raise(_onVictory);
            Action handler = OnVictoryPhotoTriggered;
            if (handler != null) handler();
        }

        private void RaiseWave()
        {
            Raise(_onWave);
            Action handler = OnWaveNextIpTriggered;
            if (handler != null) handler();
        }

        private void RaiseThumbUp()
        {
            Raise(_onThumbUp);
            Action handler = OnThumbUpCycleStyleTriggered;
            if (handler != null) handler();
        }

        private void InitializeRecognizer()
        {
            byte[] modelBytes = TryLoadGestureModelBytes(out string sourceLabel);
            if (modelBytes == null || modelBytes.Length == 0)
            {
                _statusText = "未找到 gesture_recognizer.bytes，双手手势不可用（键盘热键仍可调试）。";
                Debug.LogWarning("[MediaPipeGestureController] gesture_recognizer.bytes not found; gesture input disabled.");
                return;
            }

            try
            {
                var baseOptions = new BaseOptions(
                    delegateCase: BaseOptions.Delegate.CPU,
                    modelAssetBuffer: modelBytes);
                var options = new GestureRecognizerOptions(
                    baseOptions: baseOptions,
                    runningMode: RunningMode.VIDEO,
                    numHands: 2,
                    minHandDetectionConfidence: 0.45f,
                    minHandPresenceConfidence: 0.45f,
                    minTrackingConfidence: 0.45f);
                _recognizer = GestureRecognizer.CreateFromOptions(options);
                _result = GestureRecognizerResult.Alloc(2);
                _recognizerReady = true;
                _statusText = "双手手势识别就绪 (" + sourceLabel + ")";
                Debug.Log("[MediaPipeGestureController] GestureRecognizer CPU ready from " + sourceLabel + " (" + modelBytes.Length + " bytes).");
            }
            catch (Exception ex)
            {
                DisposeRecognizer();
                _statusText = "手势识别初始化失败: " + ex.Message;
                Debug.LogWarning("[MediaPipeGestureController] GestureRecognizer init failed: " + ex.Message);
            }
        }

        private void DisposeRecognizer()
        {
            if (_recognizer != null)
            {
                // BaseVisionTaskApi implements IDisposable.Dispose() explicitly.
                ((IDisposable)_recognizer).Dispose();
                _recognizer = null;
            }
            _recognizerReady = false;
        }

        private static byte[] TryLoadGestureModelBytes(out string sourceLabel)
        {
            // 1) StreamingAssets
            string streamingPath = Path.Combine(Application.streamingAssetsPath, GestureModelFileName);
            if (TryReadFileBytes(streamingPath, out byte[] bytes))
            {
                sourceLabel = "StreamingAssets";
                return bytes;
            }

            // 2) Packages/com.github.homuler.mediapipe/PackageResources/MediaPipe/
            string packagesPath = Path.GetFullPath(Path.Combine(
                Application.dataPath,
                "../Packages/com.github.homuler.mediapipe/PackageResources/MediaPipe",
                GestureModelFileName));
            if (TryReadFileBytes(packagesPath, out bytes))
            {
                sourceLabel = "Packages";
                return bytes;
            }

            // 3) Library/PackageCache/com.github.homuler.mediapipe*/PackageResources/MediaPipe/
            string packageCacheRoot = Path.GetFullPath(Path.Combine(Application.dataPath, "../Library/PackageCache"));
            if (Directory.Exists(packageCacheRoot))
            {
                try
                {
                    string[] dirs = Directory.GetDirectories(packageCacheRoot, "com.github.homuler.mediapipe*");
                    for (int i = 0; i < dirs.Length; i++)
                    {
                        string cachedModelPath = Path.Combine(dirs[i], "PackageResources", "MediaPipe", GestureModelFileName);
                        if (TryReadFileBytes(cachedModelPath, out bytes))
                        {
                            sourceLabel = "PackageCache";
                            return bytes;
                        }
                    }
                }
                catch (Exception ex)
                {
                    Debug.LogWarning("[MediaPipeGestureController] Failed scanning Library/PackageCache: " + ex.Message);
                }
            }

            sourceLabel = "NotFound";
            return null;
        }

        private static bool TryReadFileBytes(string path, out byte[] bytes)
        {
            bytes = null;
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
            {
                return false;
            }
            try
            {
                bytes = File.ReadAllBytes(path);
                return bytes != null && bytes.Length > 0;
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[MediaPipeGestureController] Failed reading model at '" + path + "': " + ex.Message);
                return false;
            }
        }
#else
        private void InitializeRecognizer()
        {
            _statusText = "未定义 HAS_MEDIAPIPE_UNITY_PLUGIN，双手手势不可用（键盘热键仍可调试）。";
        }
#endif

        // Public event subscription surface: bridge the private raise-actions to real events.
        public void SubscribeGestureEvents(Action onVictory, Action onWave, Action onThumbUp, Action<bool> onPalmChanged)
        {
            _onVictory = onVictory;
            _onWave = onWave;
            _onThumbUp = onThumbUp;
            OnPalmCradleChanged = onPalmChanged;
        }
    }
}
