using System;
using System.IO;
using UnityEngine;
#if HAS_MEDIAPIPE_UNITY_PLUGIN
using Mediapipe;
using Mediapipe.Unity;
using Mediapipe.Tasks.Core;
using Mediapipe.Tasks.Vision.Core;
using Mediapipe.Tasks.Vision.ImageSegmenter;
#endif

namespace QingdaoDoorHouse.Sandwich
{
    /// <summary>
    /// High-precision real-time selfie segmentation powered by com.github.homuler.mediapipe 0.16.3 (CPU delegate):
    /// 1) Prefers 16.37MB selfie_multiclass_256x256.bytes (6-class: background/hair/body/face/clothes/accessories),
    ///    computing personProb = 1 - confidenceMasks[0] for crisp hair, glasses, and collars; falls back to
    ///    selfie_segmentation_landscape.bytes if unavailable.
    /// 2) Zero-GC connected-component primary-person isolation (filters background passersby & noise).
    /// 3) Zero-GC primary-person tracking outputs (presence / centroid / area / motion energy) for 3D IP interaction.
    /// 4) Frame-rate throttled inference (default 24 FPS) + subtle EMA temporal smoothing (0.22) for 60+ FPS 3D/UI.
    /// </summary>
    public class MediaPipeSelfieSegmenter : MonoBehaviour
    {
        private const string MulticlassModelFileName = "selfie_multiclass_256x256.bytes";
        private const string LandscapeModelFileName = "selfie_segmentation_landscape.bytes";

        [Header("Segmentation Model & Resolution")]
        [Tooltip("Prefer 16.37MB selfie_multiclass_256x256.bytes for fine hair/glasses edges; falls back to 250KB landscape model if missing.")]
        [SerializeField] private bool useHighPrecisionMulticlassModel = true;
        [SerializeField] private int inputWidth = 256;
        [SerializeField] private int inputHeight = 256;
        [Tooltip("Inference FPS cap (0 = run every ProcessFrame call). Keeps 3D/UI smooth at 60+ FPS.")]
        [SerializeField, Range(0f, 60f)] private float maxInferenceFps = 24f;
        [SerializeField, Range(0f, 0.9f)] private float temporalSmoothing = 0.22f;

        [Header("Primary Person Isolation (Filter Passersby)")]
        [Tooltip("Keeps only the dominant foreground person near lower-center and zeros out background passersby.")]
        [SerializeField] private bool isolatePrimaryPerson = true;
        [SerializeField, Range(0.20f, 0.80f)] private float primaryPersonSeedThreshold = 0.48f;
        [SerializeField, Range(0.002f, 0.10f)] private float minPrimaryAreaRatio = 0.015f;
        [SerializeField, Range(1, 5)] private int primaryMaskDilationPixels = 2;

        [Header("Advanced Model & Mask Options")]
        [Tooltip("Optional TextAsset override for the .bytes TFLite segmentation model.")]
        [SerializeField] private TextAsset modelAssetOverride;
        [Tooltip("-1 auto-selects mask logic (>=6 masks uses 1 - mask[0], 2 masks uses mask[1], 1 mask uses mask[0]).")]
        [SerializeField] private int confidenceMaskIndexOverride = -1;
        [SerializeField] private bool invertMask = false;
        [Tooltip("Blits input vertically flipped before MediaPipe so head is at top (row 0) for TFLite, matching TryReadChannelNormalized(isVerticallyFlipped: false).")]
        [SerializeField] private bool flipInputVerticallyForMediaPipe = true;
        [SerializeField] private bool useFallbackMask = false;

        private RenderTexture _inputRT;
        private Texture2D _readableTexture;
        private Texture2D _maskTexture;

        // Zero-GC mask & connected-component buffers
        private float[] _floatBuffer;
        private float[] _emaBuffer;
        private byte[] _maskBytes;
        private byte[] _binaryMask;
        private int[] _compLabels;
        private int[] _bfsQueue;
        private byte[] _primaryMaskA;
        private byte[] _primaryMaskB;
        private byte[] _prevTrackMask;
        private bool _hasPrevTrack;

        // Primary-person tracking outputs (updated once per completed inference).
        private const float PresenceOnAreaRatio = 0.015f;
        private const float PresenceOffAreaRatio = 0.010f;
        private const float UpperBodyRegionRatio = 0.55f;
        private bool _hasPrimaryPerson;
        private Vector2 _primaryCentroid = new Vector2(0.5f, 0.4f);
        private float _primaryAreaRatio;
        private float _primaryMotionEnergy;
        private float _upperBodyMotionEnergy;

        private int _maskWidth;
        private int _maskHeight;
        private bool _hasEmaState;
        private bool _fallbackTextureGenerated;

        private bool _isMediaPipeActive;
        private bool _isMulticlassLoaded;
        private bool _loggedFallbackWarning;
        private string _loadedModelLabel = "未加载";
        private string _statusText = "正在初始化高精度人像分割...";
        private float _lastInferenceMs;
        private float _lastInferenceStartTime = -999f;
        private bool _hasCompletedInference;
        private int _lastDetectedComponentCount;

#if HAS_MEDIAPIPE_UNITY_PLUGIN
        private ImageSegmenter _segmenter;
        private ImageSegmenterResult _result;
        private long _lastTimestampMs = 0;
#endif

        public Texture2D MaskTexture => _maskTexture;

        public bool UseHighPrecisionMulticlassModel
        {
            get => useHighPrecisionMulticlassModel;
            set
            {
                if (useHighPrecisionMulticlassModel == value)
                {
                    return;
                }
                useHighPrecisionMulticlassModel = value;
                _hasEmaState = false;
                _hasCompletedInference = false;
                if (Application.isPlaying)
                {
                    ReloadSegmenter();
                }
            }
        }

        public bool IsolatePrimaryPerson
        {
            get => isolatePrimaryPerson;
            set
            {
                if (isolatePrimaryPerson == value)
                {
                    return;
                }
                isolatePrimaryPerson = value;
                _hasEmaState = false;
            }
        }

        public float MaxInferenceFps
        {
            get => maxInferenceFps;
            set => maxInferenceFps = Mathf.Clamp(value, 0f, 60f);
        }

        public bool UseFallbackMask
        {
            get => useFallbackMask;
            set
            {
                if (useFallbackMask == value)
                {
                    return;
                }
                useFallbackMask = value;
                _hasEmaState = false;
                if (useFallbackMask)
                {
                    EnsureFallbackOvalMask();
                    _statusText = "兜底椭圆蒙版（已手动切换）";
                }
                else if (_isMediaPipeActive)
                {
                    _statusText = $"MediaPipe CPU 就绪 ({_loadedModelLabel})";
                }
                else
                {
                    EnsureFallbackOvalMask();
                    _statusText = "兜底椭圆蒙版（MediaPipe 未就绪）";
                }
            }
        }

        public float TemporalSmoothing
        {
            get => temporalSmoothing;
            set => temporalSmoothing = Mathf.Clamp(value, 0f, 0.9f);
        }

        public bool InvertMask
        {
            get => invertMask;
            set => invertMask = value;
        }

        public bool IsMediaPipeActive => _isMediaPipeActive && !useFallbackMask;
        public bool IsMulticlassModelActive => _isMediaPipeActive && _isMulticlassLoaded && !useFallbackMask;
        public string StatusText => _statusText;
        public float LastInferenceMs => _lastInferenceMs;
        public int LastDetectedComponentCount => _lastDetectedComponentCount;

        /// <summary>True when the primary foreground person covers at least 1.5% of the mask (hysteresis off at 1.0%).</summary>
        public bool HasPrimaryPerson => _hasPrimaryPerson;

        /// <summary>
        /// Smoothed centroid of the primary person in camera-frame space, normalized 0..1.
        /// x: 0 left -> 1 right (NOT mirrored; the rig applies mirrorHorizontally), y: 0 bottom -> 1 top.
        /// </summary>
        public Vector2 PrimaryPersonCentroid => _primaryCentroid;

        /// <summary>Foreground area of the primary person as a 0..1 fraction of the whole mask.</summary>
        public float PrimaryPersonAreaRatio => _primaryAreaRatio;

        /// <summary>Smoothed frame-to-frame foreground mask change rate 0..1 (walking closer, nodding, waving spike it).</summary>
        public float PrimaryPersonMotionEnergy => _primaryMotionEnergy;

        /// <summary>Same change rate restricted to the upper 55% of the frame (very sensitive to waving / raised hands).</summary>
        public float UpperBodyMotionEnergy => _upperBodyMotionEnergy;

        private SandwichBoothRig _rig;

        /// <summary>
        /// Phase 4C: true when segmentation must not run — this component is disabled
        /// (rig disables it in Awake/Start under live-reality) or the rig on the same
        /// object reports liveCameraRealityMode. Checked here too because Unity Awake
        /// order across components is undefined: this Awake may run before the rig's.
        /// </summary>
        private bool IsLiveRealityDisabled()
        {
            if (!enabled) return true;
            if (_rig == null) _rig = GetComponent<SandwichBoothRig>();
            return _rig != null && _rig.LiveCameraRealityMode;
        }

        private void Awake()
        {
            // Phase 4C: live-reality mode (default) skips the 16 MB model load entirely;
            // all CPU stays with hand gestures + the 60 FPS live feed.
            if (IsLiveRealityDisabled())
            {
                _statusText = "实景模式已停用抠图（省 CPU 给手势与实时画面）";
                return;
            }
            inputWidth = Mathf.Clamp(inputWidth, 64, 512);
            inputHeight = Mathf.Clamp(inputHeight, 64, 512);

            AllocateInputBuffers();
            EnsureMaskBuffers(inputWidth, inputHeight);
            InitializeSegmenter();

            if (!_isMediaPipeActive || useFallbackMask)
            {
                EnsureFallbackOvalMask();
            }
        }

        private void OnDestroy()
        {
#if HAS_MEDIAPIPE_UNITY_PLUGIN
            DisposeSegmenter();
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

            if (_maskTexture != null)
            {
                Destroy(_maskTexture);
                _maskTexture = null;
            }
        }

        /// <summary>
        /// Processes the latest camera frame texture and updates MaskTexture (TextureFormat.R8).
        /// Respects maxInferenceFps throttling so 3D rendering stays at 60+ FPS.
        /// </summary>
        public void ProcessFrame(Texture sourceTexture)
        {
            if (IsLiveRealityDisabled()) return;
            if (sourceTexture == null)
            {
                EnsureFallbackOvalMask();
                return;
            }

            if (useFallbackMask || !_isMediaPipeActive)
            {
                EnsureFallbackOvalMask();
                return;
            }

#if HAS_MEDIAPIPE_UNITY_PLUGIN
            if (_segmenter == null || _inputRT == null || _readableTexture == null)
            {
                EnsureFallbackOvalMask();
                return;
            }

            float now = Time.realtimeSinceStartup;
            if (maxInferenceFps > 0.01f && _hasCompletedInference)
            {
                float minInterval = 1f / maxInferenceFps;
                if ((now - _lastInferenceStartTime) < minInterval)
                {
                    return;
                }
            }
            _lastInferenceStartTime = now;

            CopyTextureToReadable(sourceTexture);

            long nowMs = (long)(Time.realtimeSinceStartupAsDouble * 1000.0);
            long timestampMs = nowMs > _lastTimestampMs ? nowMs : (_lastTimestampMs + 1);
            _lastTimestampMs = timestampMs;

            try
            {
                using var mpImage = new Mediapipe.Image(_readableTexture);
                bool ok = _segmenter.TrySegmentForVideo(mpImage, timestampMs, null, ref _result);

                if (ok && _result.confidenceMasks != null && _result.confidenceMasks.Count > 0)
                {
                    int maskCount = _result.confidenceMasks.Count;
                    bool useMulticlassBackgroundInvert = false;
                    int maskIndex;

                    if (confidenceMaskIndexOverride >= 0)
                    {
                        maskIndex = Mathf.Clamp(confidenceMaskIndexOverride, 0, maskCount - 1);
                    }
                    else if (maskCount >= 6)
                    {
                        // selfie_multiclass_256x256: 0=bg, 1=hair, 2=body, 3=face, 4=clothes, 5=accessories.
                        // Using 1 - confidenceMasks[0] preserves crisp hair, glasses, and clothing edges cleanly.
                        maskIndex = 0;
                        useMulticlassBackgroundInvert = true;
                    }
                    else
                    {
                        maskIndex = maskCount > 1 ? 1 : 0;
                    }

                    Mediapipe.Image maskImage = _result.confidenceMasks[maskIndex];
                    if (maskImage != null)
                    {
                        int mw = maskImage.Width();
                        int mh = maskImage.Height();
                        if (mw > 0 && mh > 0)
                        {
                            EnsureMaskBuffers(mw, mh);
                            bool readOk = maskImage.TryReadChannelNormalized(
                                0,
                                _floatBuffer,
                                isHorizontallyFlipped: false,
                                isVerticallyFlipped: false);

                            if (readOk)
                            {
                                ConvertRawBufferToPersonProbability(useMulticlassBackgroundInvert);

                                if (isolatePrimaryPerson)
                                {
                                    ApplyPrimaryPersonIsolation(mw, mh);
                                }
                                else
                                {
                                    _lastDetectedComponentCount = 0;
                                }

                                UpdatePersonTracking(mw, mh);
                                UpdateSmoothedMaskTexture();
                                _fallbackTextureGenerated = false;
                                _hasCompletedInference = true;
                                _lastInferenceMs = (Time.realtimeSinceStartup - now) * 1000f;

                                string modeTag = useMulticlassBackgroundInvert ? "多类高精度" : "轻量二分类";
                                string isoTag = isolatePrimaryPerson ? " · 锁定主角" : " · 多人全景";
                                _statusText = $"MediaPipe {modeTag} {mw}x{mh} ({_lastInferenceMs:F1}ms){isoTag}";
                            }
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                FallbackWithWarning($"MediaPipe 推理异常，已降级椭圆蒙版: {ex.Message}");
                DisposeSegmenter();
                EnsureFallbackOvalMask();
            }
            finally
            {
                DisposeResultMasks();
            }
#else
            EnsureFallbackOvalMask();
#endif
        }

        private void ReloadSegmenter()
        {
            if (IsLiveRealityDisabled())
            {
                _statusText = "实景模式已停用抠图（省 CPU 给手势与实时画面）";
                return;
            }
#if HAS_MEDIAPIPE_UNITY_PLUGIN
            DisposeSegmenter();
#endif
            _loggedFallbackWarning = false;
            InitializeSegmenter();
            if (!_isMediaPipeActive || useFallbackMask)
            {
                EnsureFallbackOvalMask();
            }
        }

        private void ConvertRawBufferToPersonProbability(bool invertFromBackgroundMask)
        {
            int count = _floatBuffer.Length;
            bool shouldInvert = invertFromBackgroundMask ^ invertMask;

            if (shouldInvert)
            {
                for (int i = 0; i < count; i++)
                {
                    _floatBuffer[i] = 1f - Mathf.Clamp01(_floatBuffer[i]);
                }
            }
            else
            {
                for (int i = 0; i < count; i++)
                {
                    _floatBuffer[i] = Mathf.Clamp01(_floatBuffer[i]);
                }
            }
        }

        /// <summary>
        /// Zero-GC 4-connected BFS component labeling that keeps only the dominant foreground visitor
        /// near lower-center (0.5, 0.25~0.55) and zeros out background passersby/noise outside a 2px
        /// dilated safety zone while preserving original soft alpha gradients inside the zone.
        /// </summary>
        private void ApplyPrimaryPersonIsolation(int w, int h)
        {
            int totalPixels = w * h;
            float seedThresh = Mathf.Clamp(primaryPersonSeedThreshold, 0.1f, 0.9f);

            for (int i = 0; i < totalPixels; i++)
            {
                _binaryMask[i] = _floatBuffer[i] >= seedThresh ? (byte)1 : (byte)0;
                _compLabels[i] = 0;
            }

            int minArea = Mathf.Max(8, Mathf.RoundToInt(totalPixels * Mathf.Clamp(minPrimaryAreaRatio, 0.001f, 0.25f)));
            int currentLabel = 0;
            int bestLabel = 0;
            float bestScore = -1f;
            float invW = 1f / w;
            float invH = 1f / h;

            for (int startIdx = 0; startIdx < totalPixels; startIdx++)
            {
                if (_binaryMask[startIdx] == 0 || _compLabels[startIdx] != 0)
                {
                    continue;
                }

                currentLabel++;
                int qHead = 0;
                int qTail = 0;
                _bfsQueue[qTail++] = startIdx;
                _compLabels[startIdx] = currentLabel;

                int area = 0;
                double sumX = 0.0;
                double sumY = 0.0;

                while (qHead < qTail)
                {
                    int idx = _bfsQueue[qHead++];
                    int y = idx / w;
                    int x = idx - y * w;

                    area++;
                    sumX += x + 0.5;
                    sumY += y + 0.5;

                    // 4-connected neighbors
                    if (x > 0)
                    {
                        int n = idx - 1;
                        if (_binaryMask[n] != 0 && _compLabels[n] == 0)
                        {
                            _compLabels[n] = currentLabel;
                            _bfsQueue[qTail++] = n;
                        }
                    }
                    if (x + 1 < w)
                    {
                        int n = idx + 1;
                        if (_binaryMask[n] != 0 && _compLabels[n] == 0)
                        {
                            _compLabels[n] = currentLabel;
                            _bfsQueue[qTail++] = n;
                        }
                    }
                    if (y > 0)
                    {
                        int n = idx - w;
                        if (_binaryMask[n] != 0 && _compLabels[n] == 0)
                        {
                            _compLabels[n] = currentLabel;
                            _bfsQueue[qTail++] = n;
                        }
                    }
                    if (y + 1 < h)
                    {
                        int n = idx + w;
                        if (_binaryMask[n] != 0 && _compLabels[n] == 0)
                        {
                            _compLabels[n] = currentLabel;
                            _bfsQueue[qTail++] = n;
                        }
                    }
                }

                if (area < minArea)
                {
                    continue;
                }

                // Unity Texture2D row 0 is bottom (ny=0), row h-1 is top (ny=1).
                float cx = (float)(sumX / area) * invW;
                float cy = (float)(sumY / area) * invH;

                float dx = (cx - 0.5f) / 0.5f;
                float dy;
                if (cy < 0.25f)
                {
                    dy = (0.25f - cy) / 0.55f;
                }
                else if (cy > 0.55f)
                {
                    dy = (cy - 0.55f) / 0.55f;
                }
                else
                {
                    dy = 0f;
                }

                float distSq = dx * dx + dy * dy;
                float centerBottomAffinity = Mathf.Exp(-distSq * 2.2f);
                float score = area * (0.45f + 0.55f * centerBottomAffinity);

                if (score > bestScore)
                {
                    bestScore = score;
                    bestLabel = currentLabel;
                }
            }

            _lastDetectedComponentCount = currentLabel;

            if (bestLabel == 0)
            {
                // No valid foreground person detected: clear stray noise
                Array.Clear(_floatBuffer, 0, totalPixels);
                return;
            }

            // Build primary person binary mask
            for (int i = 0; i < totalPixels; i++)
            {
                _primaryMaskA[i] = _compLabels[i] == bestLabel ? (byte)1 : (byte)0;
            }

            // Separable 2D dilation (default radius = 2px) to protect fine hair/edge feather zone
            int radius = Mathf.Clamp(primaryMaskDilationPixels, 1, 5);

            // Horizontal pass: A -> B
            for (int y = 0; y < h; y++)
            {
                int rowOffset = y * w;
                for (int x = 0; x < w; x++)
                {
                    int xMin = x - radius;
                    if (xMin < 0) xMin = 0;
                    int xMax = x + radius;
                    if (xMax >= w) xMax = w - 1;

                    byte found = 0;
                    for (int kx = xMin; kx <= xMax; kx++)
                    {
                        if (_primaryMaskA[rowOffset + kx] != 0)
                        {
                            found = 1;
                            break;
                        }
                    }
                    _primaryMaskB[rowOffset + x] = found;
                }
            }

            // Vertical pass: B -> A
            for (int y = 0; y < h; y++)
            {
                int yMin = y - radius;
                if (yMin < 0) yMin = 0;
                int yMax = y + radius;
                if (yMax >= h) yMax = h - 1;
                int rowOffset = y * w;

                for (int x = 0; x < w; x++)
                {
                    byte found = 0;
                    for (int ky = yMin; ky <= yMax; ky++)
                    {
                        if (_primaryMaskB[ky * w + x] != 0)
                        {
                            found = 1;
                            break;
                        }
                    }
                    _primaryMaskA[rowOffset + x] = found;
                }
            }

            // Zero out passersby/noise outside protection zone; keep original soft probabilities inside
            for (int i = 0; i < totalPixels; i++)
            {
                if (_primaryMaskA[i] == 0)
                {
                    _floatBuffer[i] = 0f;
                }
            }
        }

        /// <summary>
        /// Zero-GC pass over the final (isolated) person probability: presence, centroid, area and motion energy.
        /// Motion = 1 - IoU of the binary foreground between consecutive inferences, scaled and attack/decay smoothed.
        /// Mask rows run bottom (y = 0) to top (y = h - 1).
        /// </summary>
        private void UpdatePersonTracking(int w, int h)
        {
            if (_prevTrackMask == null || _prevTrackMask.Length != w * h || _floatBuffer == null)
            {
                return;
            }

            float thresh = Mathf.Clamp(primaryPersonSeedThreshold, 0.1f, 0.9f);
            int upperStartRow = Mathf.Clamp(Mathf.RoundToInt(h * (1f - UpperBodyRegionRatio)), 0, h - 1);

            int area = 0;
            int diff = 0;
            int union = 0;
            int upperDiff = 0;
            int upperUnion = 0;
            long sumX = 0;
            long sumY = 0;

            for (int y = 0; y < h; y++)
            {
                int row = y * w;
                bool inUpper = y >= upperStartRow;
                for (int x = 0; x < w; x++)
                {
                    int idx = row + x;
                    byte cur = _floatBuffer[idx] >= thresh ? (byte)1 : (byte)0;
                    byte prev = _prevTrackMask[idx];

                    if (cur != 0)
                    {
                        area++;
                        sumX += x;
                        sumY += y;
                    }

                    if ((cur | prev) != 0)
                    {
                        union++;
                        if (inUpper) upperUnion++;
                        if (cur != prev)
                        {
                            diff++;
                            if (inUpper) upperDiff++;
                        }
                    }

                    _prevTrackMask[idx] = cur;
                }
            }

            float areaRatio = (float)area / (w * h);
            _primaryAreaRatio = areaRatio;

            bool wasPresent = _hasPrimaryPerson;
            bool present = wasPresent ? areaRatio >= PresenceOffAreaRatio : areaRatio >= PresenceOnAreaRatio;

            float rawMotion = 0f;
            float rawUpper = 0f;
            // Skip the frame a person appears: the previous mask was empty, so the diff would be a false spike.
            if (present && wasPresent && _hasPrevTrack && union > 0)
            {
                rawMotion = Mathf.Clamp01(2.5f * diff / union);
                rawUpper = upperUnion > 0 ? Mathf.Clamp01(2.5f * upperDiff / upperUnion) : 0f;
            }
            _hasPrevTrack = true;

            // Fast attack, slower decay so a single wave stays readable for a few frames.
            _primaryMotionEnergy = SmoothEnergy(_primaryMotionEnergy, rawMotion);
            _upperBodyMotionEnergy = SmoothEnergy(_upperBodyMotionEnergy, rawUpper);

            if (present && area > 0)
            {
                Vector2 c = new Vector2((sumX + 0.5f * area) / (area * (float)w), (sumY + 0.5f * area) / (area * (float)h));
                _primaryCentroid = wasPresent ? Vector2.Lerp(_primaryCentroid, c, 0.35f) : c;
            }
            else
            {
                _primaryMotionEnergy = 0f;
                _upperBodyMotionEnergy = 0f;
            }

            _hasPrimaryPerson = present;
        }

        private static float SmoothEnergy(float current, float raw)
        {
            float k = raw > current ? 0.6f : 0.18f;
            return current + (raw - current) * k;
        }

        private void ResetPersonTracking()
        {
            _hasPrimaryPerson = false;
            _primaryAreaRatio = 0f;
            _primaryMotionEnergy = 0f;
            _upperBodyMotionEnergy = 0f;
            _hasPrevTrack = false;
        }

        private void AllocateInputBuffers()
        {
            _inputRT = new RenderTexture(inputWidth, inputHeight, 0, RenderTextureFormat.ARGB32)
            {
                name = "Sandwich_SegmenterInputRT",
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            _inputRT.Create();

            _readableTexture = new Texture2D(inputWidth, inputHeight, TextureFormat.RGBA32, false)
            {
                name = "Sandwich_SegmenterReadableRGBA32",
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
        }

        private void EnsureMaskBuffers(int width, int height)
        {
            int pixelCount = width * height;
            bool needRecreate = _maskTexture == null ||
                                _maskWidth != width ||
                                _maskHeight != height ||
                                _floatBuffer == null ||
                                _floatBuffer.Length != pixelCount;

            if (!needRecreate)
            {
                return;
            }

            if (_maskTexture != null)
            {
                Destroy(_maskTexture);
            }

            _maskWidth = width;
            _maskHeight = height;

            _maskTexture = new Texture2D(width, height, TextureFormat.R8, false, true)
            {
                name = "Sandwich_PersonMaskR8",
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };

            _floatBuffer = new float[pixelCount];
            _emaBuffer = new float[pixelCount];
            _maskBytes = new byte[pixelCount];
            _binaryMask = new byte[pixelCount];
            _compLabels = new int[pixelCount];
            _bfsQueue = new int[pixelCount];
            _primaryMaskA = new byte[pixelCount];
            _primaryMaskB = new byte[pixelCount];
            _prevTrackMask = new byte[pixelCount];
            _hasPrevTrack = false;
            _hasEmaState = false;
            _fallbackTextureGenerated = false;
        }

        private void CopyTextureToReadable(Texture sourceTexture)
        {
            RenderTexture prevActive = RenderTexture.active;
            try
            {
                if (flipInputVerticallyForMediaPipe)
                {
                    Graphics.Blit(sourceTexture, _inputRT, new Vector2(1f, -1f), new Vector2(0f, 1f));
                }
                else
                {
                    Graphics.Blit(sourceTexture, _inputRT);
                }

                RenderTexture.active = _inputRT;
                _readableTexture.ReadPixels(new UnityEngine.Rect(0, 0, inputWidth, inputHeight), 0, 0, false);
                _readableTexture.Apply(false, false);
            }
            finally
            {
                RenderTexture.active = prevActive;
            }
        }

        private void UpdateSmoothedMaskTexture()
        {
            int count = _floatBuffer.Length;
            float blend = 1f - Mathf.Clamp(temporalSmoothing, 0f, 0.9f);

            if (!_hasEmaState)
            {
                for (int i = 0; i < count; i++)
                {
                    float v = Mathf.Clamp01(_floatBuffer[i]);
                    _emaBuffer[i] = v;
                    _maskBytes[i] = (byte)Mathf.RoundToInt(v * 255f);
                }
                _hasEmaState = true;
            }
            else
            {
                for (int i = 0; i < count; i++)
                {
                    float v = Mathf.Clamp01(_floatBuffer[i]);
                    float smoothed = _emaBuffer[i] + (v - _emaBuffer[i]) * blend;
                    _emaBuffer[i] = smoothed;
                    _maskBytes[i] = (byte)Mathf.RoundToInt(Mathf.Clamp01(smoothed) * 255f);
                }
            }

            _maskTexture.SetPixelData(_maskBytes, 0);
            _maskTexture.Apply(false, false);
        }

        private void InitializeSegmenter()
        {
            if (IsLiveRealityDisabled())
            {
                _statusText = "实景模式已停用抠图（省 CPU 给手势与实时画面）";
                return;
            }
#if HAS_MEDIAPIPE_UNITY_PLUGIN
            byte[] modelBytes = LoadModelBytes(out string resolvedSource, out bool isMulticlass);
            if (modelBytes == null || modelBytes.Length == 0)
            {
                FallbackWithWarning($"未找到 {MulticlassModelFileName} 或 {LandscapeModelFileName}，已自动降级柔和椭圆蒙版。");
                return;
            }

            try
            {
                var baseOptions = new BaseOptions(
                    delegateCase: BaseOptions.Delegate.CPU,
                    modelAssetBuffer: modelBytes);

                var options = new ImageSegmenterOptions(
                    baseOptions: baseOptions,
                    runningMode: RunningMode.VIDEO,
                    outputConfidenceMasks: true,
                    outputCategoryMask: false);

                _segmenter = ImageSegmenter.CreateFromOptions(options);
                _result = ImageSegmenterResult.Alloc(outputConfidenceMasks: true);
                _isMediaPipeActive = true;
                _isMulticlassLoaded = isMulticlass;
                _loadedModelLabel = resolvedSource;

                _statusText = useFallbackMask
                    ? "兜底椭圆蒙版（已手动切换）"
                    : $"MediaPipe CPU 已就绪 ({resolvedSource})";
                Debug.Log($"[MediaPipeSelfieSegmenter] Initialized MediaPipe CPU ImageSegmenter from {resolvedSource} ({modelBytes.Length} bytes, multiclass={isMulticlass}).");
            }
            catch (Exception ex)
            {
                DisposeSegmenter();
                FallbackWithWarning($"MediaPipe 初始化失败，已降级柔和椭圆蒙版: {ex.Message}");
            }
#else
            FallbackWithWarning("未定义 HAS_MEDIAPIPE_UNITY_PLUGIN（缺少 com.github.homuler.mediapipe 包），已降级柔和椭圆蒙版。");
#endif
        }

        private byte[] LoadModelBytes(out string sourceLabel, out bool isMulticlass)
        {
            // Priority 1: Inspector override TextAsset
            if (modelAssetOverride != null && modelAssetOverride.bytes != null && modelAssetOverride.bytes.Length > 0)
            {
                isMulticlass = modelAssetOverride.name.IndexOf("multiclass", StringComparison.OrdinalIgnoreCase) >= 0 ||
                               modelAssetOverride.bytes.Length > 4 * 1024 * 1024;
                sourceLabel = $"Inspector:{modelAssetOverride.name}";
                return modelAssetOverride.bytes;
            }

            // Priority 2: High-precision 16.37MB multiclass model when enabled
            if (useHighPrecisionMulticlassModel)
            {
                byte[] multiBytes = TryLoadNamedModelFromKnownLocations(MulticlassModelFileName, out string multiLoc);
                if (multiBytes != null && multiBytes.Length > 0)
                {
                    isMulticlass = true;
                    sourceLabel = $"multiclass@{multiLoc}";
                    return multiBytes;
                }
            }

            // Priority 3: Fallback lightweight 250KB landscape model
            byte[] landscapeBytes = TryLoadNamedModelFromKnownLocations(LandscapeModelFileName, out string landLoc);
            if (landscapeBytes != null && landscapeBytes.Length > 0)
            {
                isMulticlass = false;
                sourceLabel = $"landscape@{landLoc}";
                return landscapeBytes;
            }

            isMulticlass = false;
            sourceLabel = "NotFound";
            return null;
        }

        private static byte[] TryLoadNamedModelFromKnownLocations(string fileName, out string locationTag)
        {
            // 1) StreamingAssets
            string streamingPath = Path.Combine(Application.streamingAssetsPath, fileName);
            if (TryReadFileBytes(streamingPath, out byte[] bytes))
            {
                locationTag = "StreamingAssets";
                return bytes;
            }

            // 2) Packages/com.github.homuler.mediapipe/PackageResources/MediaPipe/
            string packagesPath = Path.GetFullPath(Path.Combine(
                Application.dataPath,
                "../Packages/com.github.homuler.mediapipe/PackageResources/MediaPipe",
                fileName));
            if (TryReadFileBytes(packagesPath, out bytes))
            {
                locationTag = "Packages";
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
                        string cachedModelPath = Path.Combine(dirs[i], "PackageResources", "MediaPipe", fileName);
                        if (TryReadFileBytes(cachedModelPath, out bytes))
                        {
                            locationTag = "PackageCache";
                            return bytes;
                        }
                    }
                }
                catch (Exception ex)
                {
                    Debug.LogWarning($"[MediaPipeSelfieSegmenter] Failed scanning Library/PackageCache: {ex.Message}");
                }
            }

            locationTag = "NotFound";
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
                Debug.LogWarning($"[MediaPipeSelfieSegmenter] Failed reading model at '{path}': {ex.Message}");
                return false;
            }
        }

        private void EnsureFallbackOvalMask()
        {
            // The oval fallback carries no real person data, so interaction tracking stays idle.
            ResetPersonTracking();

            if (_maskTexture == null || _maskBytes == null)
            {
                EnsureMaskBuffers(inputWidth, inputHeight);
            }

            if (_fallbackTextureGenerated)
            {
                return;
            }

            int w = _maskTexture.width;
            int h = _maskTexture.height;

            // Soft feathered chest-up upper-body silhouette anchored to bottom edge
            for (int y = 0; y < h; y++)
            {
                float ny = (y + 0.5f) / h; // 0 = bottom, 1 = top
                for (int x = 0; x < w; x++)
                {
                    float nx = (x + 0.5f) / w;

                    // Shoulders/torso anchored near bottom
                    float dxBody = (nx - 0.5f) / 0.30f;
                    float dyBody = (ny - 0.22f) / 0.44f;
                    float dBody = Mathf.Sqrt(dxBody * dxBody + dyBody * dyBody);

                    // Head ellipse
                    float dxHead = (nx - 0.5f) / 0.14f;
                    float dyHead = (ny - 0.68f) / 0.19f;
                    float dHead = Mathf.Sqrt(dxHead * dxHead + dyHead * dyHead);

                    float dist = Mathf.Min(dBody, dHead);
                    float alpha = 1f - Mathf.SmoothStep(0.80f, 1.04f, dist);
                    _maskBytes[y * w + x] = (byte)Mathf.RoundToInt(Mathf.Clamp01(alpha) * 255f);
                }
            }

            _maskTexture.SetPixelData(_maskBytes, 0);
            _maskTexture.Apply(false, false);
            _fallbackTextureGenerated = true;
        }

        private void FallbackWithWarning(string message)
        {
            _isMediaPipeActive = false;
            _isMulticlassLoaded = false;
            _statusText = message;
            if (!_loggedFallbackWarning)
            {
                _loggedFallbackWarning = true;
                Debug.LogWarning($"[MediaPipeSelfieSegmenter] {message}");
            }
        }

#if HAS_MEDIAPIPE_UNITY_PLUGIN
        private void DisposeResultMasks()
        {
            if (_result.confidenceMasks != null)
            {
                for (int i = 0; i < _result.confidenceMasks.Count; i++)
                {
                    try
                    {
                        _result.confidenceMasks[i]?.Dispose();
                    }
                    catch (Exception)
                    {
                        // Ignore native dispose errors.
                    }
                }
                _result.confidenceMasks.Clear();
            }

            if (_result.categoryMask != null)
            {
                try
                {
                    _result.categoryMask.Dispose();
                }
                catch (Exception)
                {
                    // Ignore native dispose errors.
                }
            }
        }

        private void DisposeSegmenter()
        {
            _isMediaPipeActive = false;
            _isMulticlassLoaded = false;
            if (_segmenter != null)
            {
                try
                {
                    // BaseVisionTaskApi implements IDisposable.Dispose() explicitly.
                    ((IDisposable)_segmenter).Dispose();
                }
                catch (Exception ex)
                {
                    Debug.LogWarning($"[MediaPipeSelfieSegmenter] Error disposing ImageSegmenter: {ex.Message}");
                }
                _segmenter = null;
            }
        }
#endif
    }
}
