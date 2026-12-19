using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

#if MEDIAPIPE_UNITY_PLUGIN
// Uncomment or adapt to your installed homuler/MediaPipeUnityPlugin version (e.g. 0.16.3)
// using Mediapipe.Tasks.Vision.PoseLandmarker;
// using Mediapipe.Tasks.Vision.GestureRecognizer;
#endif

namespace QingdaoDoorHouse
{
    /// <summary>
    /// Normalized detection data for a single person candidate in the camera frame.
    /// Used to lock onto the closest visitor by shoulder width in crowded exhibitions.
    /// </summary>
    [Serializable]
    public struct TrackedSubject
    {
        public int SubjectId;
        public Vector2 NormalizedCenter;
        public float NormalizedShoulderWidth;
        public float NormalizedBoundingArea;
        public Vector2 LeftShoulder;
        public Vector2 RightShoulder;
        public Vector2 HeadTop;
        public bool IsRaisingHand;
        public bool IsVictorySign;
        public float Confidence;

        public bool IsShutterGestureActive => IsRaisingHand || IsVictorySign;
    }

    /// <summary>
    /// Manages USB webcam capture, closest-visitor lock by shoulder width,
    /// 0.8s raise-hand / victory-sign shutter gesture trigger,
    /// sandwich segmentation-mask layering, and clean/AR fallback frame capture.
    /// </summary>
    public class WebcamAndMediaPipe : MonoBehaviour
    {
        private static readonly string[] PreferredExternalKeywords =
        {
            "ugreen",
            "usb",
            "logitech",
            "c920",
            "c922",
            "brio",
            "elgato",
            "hd pro",
            "webcam"
        };

        private static readonly string[] BuiltInOrVirtualKeywords =
        {
            "integrated",
            "built-in",
            "facetime",
            "virtual",
            "obs"
        };

        [Header("Webcam Settings")]
        [SerializeField] private int requestedWidth = 1280;
        [SerializeField] private int requestedHeight = 720;
        [SerializeField] private int requestedFps = 30;
        [SerializeField] private bool startCameraOnStart = true;
        [SerializeField] private bool mirrorHorizontal = true;

        [Header("Primary Subject & Gesture Trigger")]
        [SerializeField] private float minShoulderWidthThreshold = 0.08f;
        [SerializeField] private float gestureHoldSeconds = 0.8f;
        [SerializeField] private float gestureCooldownSeconds = 3.0f;

        [Header("Sandwich Occlusion Layers (Optional Canvas Wiring)")]
        [Tooltip("Bottom layer: raw webcam background")]
        [SerializeField] private RawImage cameraBackgroundLayer;
        [Tooltip("Mid-front layer: segmented real person rendered over behind-person 3D IP")]
        [SerializeField] private RawImage foregroundPersonMaskLayer;
        [SerializeField] private Material segmentationMaskMaterial;
        [SerializeField] private string maskTexturePropertyName = "_MaskTex";

        public event Action OnShutterGestureConfirmed;
        public event Action<TrackedSubject> OnPrimarySubjectUpdated;

        public WebCamTexture ActiveWebcam { get; private set; }
        public string ActiveCameraName { get; private set; } = string.Empty;
        public string[] AvailableCameraNames { get; private set; } = Array.Empty<string>();
        public bool IsCameraRunning => ActiveWebcam != null && ActiveWebcam.isPlaying;

        public bool HasPrimarySubject { get; private set; }
        public TrackedSubject PrimarySubject { get; private set; }
        public float GestureHoldProgress => gestureHoldSeconds > 0.001f
            ? Mathf.Clamp01(_gestureHoldElapsed / gestureHoldSeconds)
            : 0f;
        public Texture CurrentSegmentationMask { get; private set; }

        private bool _gestureDetectionEnabled;
        private float _gestureHoldElapsed;
        private float _gestureCooldownUntil;

        private Texture2D _cleanCaptureBuffer;
        private Color32[] _pixelBuffer;

        private void Start()
        {
            RefreshCameraList();
            if (startCameraOnStart)
            {
                StartWebcam();
            }

            InitializeMediaPipeBridge();
        }

        private void Update()
        {
            if (IsCameraRunning && cameraBackgroundLayer != null && cameraBackgroundLayer.texture != ActiveWebcam)
            {
                BindPreviewLayers();
            }

            UpdateGestureHoldTimer(Time.deltaTime);
        }

        private void OnDestroy()
        {
            ShutdownMediaPipeBridge();
            StopWebcam();

            if (_cleanCaptureBuffer != null)
            {
                Destroy(_cleanCaptureBuffer);
                _cleanCaptureBuffer = null;
            }
        }

        public string[] RefreshCameraList()
        {
            WebCamDevice[] devices = WebCamTexture.devices;
            if (devices == null || devices.Length == 0)
            {
                AvailableCameraNames = Array.Empty<string>();
                return AvailableCameraNames;
            }

            AvailableCameraNames = new string[devices.Length];
            for (int i = 0; i < devices.Length; i++)
            {
                AvailableCameraNames[i] = devices[i].name;
            }

            return AvailableCameraNames;
        }

        public bool StartWebcam()
        {
            if (IsCameraRunning)
            {
                BindPreviewLayers();
                return true;
            }

            WebCamDevice[] devices = WebCamTexture.devices;
            RefreshCameraList();

            if (devices == null || devices.Length == 0)
            {
                Debug.LogWarning("[WebcamAndMediaPipe] 未检测到可用摄像头，将允许以离线占位帧继续调试流程。");
                return false;
            }

            string selectedName = ChoosePreferredCameraDevice(devices);
            ActiveCameraName = selectedName;

            try
            {
                ActiveWebcam = new WebCamTexture(selectedName, requestedWidth, requestedHeight, requestedFps);
                ActiveWebcam.Play();
                BindPreviewLayers();
                Debug.Log($"[WebcamAndMediaPipe] 摄像头已启动: {selectedName} ({requestedWidth}x{requestedHeight}@{requestedFps})");
                return true;
            }
            catch (Exception ex)
            {
                Debug.LogError($"[WebcamAndMediaPipe] 启动摄像头失败 ({selectedName}): {ex.Message}");
                StopWebcam();
                return false;
            }
        }

        public void StopWebcam()
        {
            if (ActiveWebcam != null)
            {
                if (ActiveWebcam.isPlaying)
                {
                    ActiveWebcam.Stop();
                }

                Destroy(ActiveWebcam);
                ActiveWebcam = null;
            }
        }

        public void SetGestureDetectionEnabled(bool enabled)
        {
            _gestureDetectionEnabled = enabled;
            if (!enabled)
            {
                _gestureHoldElapsed = 0f;
            }
        }

        /// <summary>
        /// Anti-crowd core algorithm: selects the single closest visitor with the largest shoulder width.
        /// Prevents passersby in a 500-person booth from hijacking AR tracking or shutter gestures.
        /// </summary>
        public static TrackedSubject? SelectPrimarySubjectByShoulderWidth(IReadOnlyList<TrackedSubject> candidates)
        {
            if (candidates == null || candidates.Count == 0)
            {
                return null;
            }

            int bestIndex = -1;
            float bestShoulderWidth = -1f;
            float bestArea = -1f;
            float bestConfidence = -1f;

            for (int i = 0; i < candidates.Count; i++)
            {
                TrackedSubject candidate = candidates[i];
                if (candidate.NormalizedShoulderWidth <= 0f)
                {
                    continue;
                }

                bool isBetter = false;
                if (candidate.NormalizedShoulderWidth > bestShoulderWidth + 0.0001f)
                {
                    isBetter = true;
                }
                else if (Mathf.Abs(candidate.NormalizedShoulderWidth - bestShoulderWidth) <= 0.0001f)
                {
                    if (candidate.NormalizedBoundingArea > bestArea + 0.0001f)
                    {
                        isBetter = true;
                    }
                    else if (Mathf.Abs(candidate.NormalizedBoundingArea - bestArea) <= 0.0001f &&
                             candidate.Confidence > bestConfidence)
                    {
                        isBetter = true;
                    }
                }

                if (isBetter)
                {
                    bestIndex = i;
                    bestShoulderWidth = candidate.NormalizedShoulderWidth;
                    bestArea = candidate.NormalizedBoundingArea;
                    bestConfidence = candidate.Confidence;
                }
            }

            if (bestIndex < 0)
            {
                return null;
            }

            return candidates[bestIndex];
        }

        /// <summary>
        /// Feeds multi-person detections for the current frame and locks onto the closest primary visitor.
        /// </summary>
        public void UpdateTrackedSubjects(IReadOnlyList<TrackedSubject> candidates)
        {
            TrackedSubject? selected = SelectPrimarySubjectByShoulderWidth(candidates);
            if (!selected.HasValue || selected.Value.NormalizedShoulderWidth < minShoulderWidthThreshold)
            {
                HasPrimarySubject = false;
                _gestureHoldElapsed = 0f;
                return;
            }

            HasPrimarySubject = true;
            PrimarySubject = selected.Value;
            OnPrimarySubjectUpdated?.Invoke(PrimarySubject);
        }

        /// <summary>
        /// Updates the real-time segmentation mask used for the 4-layer AR sandwich:
        /// Bottom: webcam background -> Mid-back: behind-person 3D IP -> Mid-front: masked real person -> Top: shoulder/head 3D IP.
        /// </summary>
        public void UpdateSegmentationMask(Texture maskTexture)
        {
            CurrentSegmentationMask = maskTexture;

            if (segmentationMaskMaterial != null && maskTexture != null && !string.IsNullOrEmpty(maskTexturePropertyName))
            {
                segmentationMaskMaterial.SetTexture(maskTexturePropertyName, maskTexture);
            }

            if (foregroundPersonMaskLayer != null)
            {
                foregroundPersonMaskLayer.enabled = maskTexture != null && IsCameraRunning;
                if (IsCameraRunning && foregroundPersonMaskLayer.texture != ActiveWebcam)
                {
                    foregroundPersonMaskLayer.texture = ActiveWebcam;
                }

                if (segmentationMaskMaterial != null && foregroundPersonMaskLayer.material != segmentationMaskMaterial)
                {
                    foregroundPersonMaskLayer.material = segmentationMaskMaterial;
                }
            }
        }

        /// <summary>
        /// Captures a clean real-world webcam JPEG (without AR stickers) to send to LocalAiServer /api/photo.
        /// Falls back to a clean placeholder JPEG when running on a dev PC with no camera attached.
        /// </summary>
        public byte[] CaptureCleanJpeg(int quality = 88)
        {
            int clampedQuality = Mathf.Clamp(quality, 1, 100);

            if (IsCameraRunning && ActiveWebcam.width > 16 && ActiveWebcam.height > 16)
            {
                int w = ActiveWebcam.width;
                int h = ActiveWebcam.height;

                if (_cleanCaptureBuffer == null || _cleanCaptureBuffer.width != w || _cleanCaptureBuffer.height != h)
                {
                    if (_cleanCaptureBuffer != null)
                    {
                        Destroy(_cleanCaptureBuffer);
                    }

                    _cleanCaptureBuffer = new Texture2D(w, h, TextureFormat.RGBA32, false);
                    _pixelBuffer = new Color32[w * h];
                }

                ActiveWebcam.GetPixels32(_pixelBuffer);
                if (mirrorHorizontal)
                {
                    FlipPixelsHorizontal(_pixelBuffer, w, h);
                }

                _cleanCaptureBuffer.SetPixels32(_pixelBuffer);
                _cleanCaptureBuffer.Apply(false, false);
                return ImageConversion.EncodeToJPG(_cleanCaptureBuffer, clampedQuality);
            }

            // Dev-machine fallback when no webcam is connected
            Texture2D placeholder = CreatePlaceholderCaptureTexture(768, 768);
            byte[] bytes = ImageConversion.EncodeToJPG(placeholder, clampedQuality);
            Destroy(placeholder);
            return bytes;
        }

        /// <summary>
        /// Captures the shutter-moment AR composite frame (real person + live 3D IP) as PNG
        /// for the 18s timeout / offline 0-second fallback guarantee.
        /// </summary>
        public byte[] CaptureArFallbackPng(Camera arCamera)
        {
            Camera targetCam = arCamera != null ? arCamera : Camera.main;
            if (targetCam != null)
            {
                int width = Mathf.Clamp(Screen.width > 0 ? Screen.width : 1080, 512, 1920);
                int height = Mathf.Clamp(Screen.height > 0 ? Screen.height : 1080, 512, 1920);

                RenderTexture rt = RenderTexture.GetTemporary(width, height, 24, RenderTextureFormat.ARGB32);
                RenderTexture prevTarget = targetCam.targetTexture;
                RenderTexture prevActive = RenderTexture.active;

                Texture2D readTex = null;
                try
                {
                    targetCam.targetTexture = rt;
                    targetCam.Render();
                    RenderTexture.active = rt;

                    readTex = new Texture2D(width, height, TextureFormat.RGB24, false);
                    readTex.ReadPixels(new Rect(0, 0, width, height), 0, 0, false);
                    readTex.Apply(false, false);
                    return ImageConversion.EncodeToPNG(readTex);
                }
                catch (Exception ex)
                {
                    Debug.LogWarning($"[WebcamAndMediaPipe] AR 相机抓拍失败，降级使用原始摄像头帧: {ex.Message}");
                }
                finally
                {
                    targetCam.targetTexture = prevTarget;
                    RenderTexture.active = prevActive;
                    RenderTexture.ReleaseTemporary(rt);
                    if (readTex != null)
                    {
                        Destroy(readTex);
                    }
                }
            }

            byte[] cleanJpeg = CaptureCleanJpeg(90);
            Texture2D fallbackTex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            try
            {
                if (ImageConversion.LoadImage(fallbackTex, cleanJpeg, false))
                {
                    return ImageConversion.EncodeToPNG(fallbackTex);
                }
            }
            finally
            {
                Destroy(fallbackTex);
            }

            return cleanJpeg;
        }

        private void UpdateGestureHoldTimer(float deltaTime)
        {
            if (!_gestureDetectionEnabled || !HasPrimarySubject)
            {
                _gestureHoldElapsed = 0f;
                return;
            }

            if (Time.realtimeSinceStartup < _gestureCooldownUntil)
            {
                _gestureHoldElapsed = 0f;
                return;
            }

            if (PrimarySubject.IsShutterGestureActive)
            {
                _gestureHoldElapsed += deltaTime;
                if (_gestureHoldElapsed >= gestureHoldSeconds)
                {
                    _gestureHoldElapsed = 0f;
                    _gestureCooldownUntil = Time.realtimeSinceStartup + gestureCooldownSeconds;
                    Debug.Log("[WebcamAndMediaPipe] 主角举手/比耶保持满 0.8s，触发自动快门倒计时！");
                    OnShutterGestureConfirmed?.Invoke();
                }
            }
            else
            {
                _gestureHoldElapsed = Mathf.Max(0f, _gestureHoldElapsed - deltaTime * 2f);
            }
        }

        private void BindPreviewLayers()
        {
            if (ActiveWebcam == null)
            {
                return;
            }

            if (cameraBackgroundLayer != null)
            {
                cameraBackgroundLayer.texture = ActiveWebcam;
                ApplyMirrorUv(cameraBackgroundLayer);
            }

            if (foregroundPersonMaskLayer != null)
            {
                foregroundPersonMaskLayer.texture = ActiveWebcam;
                ApplyMirrorUv(foregroundPersonMaskLayer);
            }
        }

        private void ApplyMirrorUv(RawImage rawImage)
        {
            if (rawImage == null)
            {
                return;
            }

            rawImage.uvRect = mirrorHorizontal
                ? new Rect(1f, 0f, -1f, 1f)
                : new Rect(0f, 0f, 1f, 1f);
        }

        private static string ChoosePreferredCameraDevice(WebCamDevice[] devices)
        {
            // Pass 1: Prefer external USB / UGREEN camera
            for (int i = 0; i < devices.Length; i++)
            {
                string lower = devices[i].name.ToLowerInvariant();
                if (ContainsAny(lower, PreferredExternalKeywords) && !ContainsAny(lower, BuiltInOrVirtualKeywords))
                {
                    return devices[i].name;
                }
            }

            // Pass 2: Any non-built-in, non-virtual camera
            for (int i = 0; i < devices.Length; i++)
            {
                string lower = devices[i].name.ToLowerInvariant();
                if (!ContainsAny(lower, BuiltInOrVirtualKeywords))
                {
                    return devices[i].name;
                }
            }

            // Pass 3: Auto-degrade to Integrated Camera or first available device
            return devices[0].name;
        }

        private static bool ContainsAny(string source, string[] keywords)
        {
            for (int i = 0; i < keywords.Length; i++)
            {
                if (source.Contains(keywords[i]))
                {
                    return true;
                }
            }

            return false;
        }

        private static void FlipPixelsHorizontal(Color32[] pixels, int width, int height)
        {
            for (int y = 0; y < height; y++)
            {
                int rowStart = y * width;
                for (int x = 0; x < width / 2; x++)
                {
                    int left = rowStart + x;
                    int right = rowStart + (width - 1 - x);
                    Color32 tmp = pixels[left];
                    pixels[left] = pixels[right];
                    pixels[right] = tmp;
                }
            }
        }

        private static Texture2D CreatePlaceholderCaptureTexture(int width, int height)
        {
            Texture2D tex = new Texture2D(width, height, TextureFormat.RGB24, false);
            Color32[] pixels = new Color32[width * height];
            Color32 top = new Color32(236, 242, 248, 255);
            Color32 bottom = new Color32(215, 228, 242, 255);

            for (int y = 0; y < height; y++)
            {
                float t = (float)y / Mathf.Max(1, height - 1);
                Color32 rowColor = Color32.Lerp(bottom, top, t);
                int rowOffset = y * width;
                for (int x = 0; x < width; x++)
                {
                    pixels[rowOffset + x] = rowColor;
                }
            }

            tex.SetPixels32(pixels);
            tex.Apply(false, false);
            return tex;
        }

        // -------------------------------------------------------------------
        // MediaPipeUnityPlugin Integration Hooks (zero hard compile dependency)
        // -------------------------------------------------------------------

        private void InitializeMediaPipeBridge()
        {
#if MEDIAPIPE_UNITY_PLUGIN
            Debug.Log("[WebcamAndMediaPipe] 检测到 MEDIAPIPE_UNITY_PLUGIN 编译宏，MediaPipe 桥接接口已就绪。");
#else
            Debug.Log("[WebcamAndMediaPipe] 未启用 MEDIAPIPE_UNITY_PLUGIN 宏：当前以原生 WebCamTexture 零依赖模式运行。");
#endif
        }

        private void ShutdownMediaPipeBridge()
        {
#if MEDIAPIPE_UNITY_PLUGIN
            // Release PoseLandmarker / GestureRecognizer / SelfieSegmenter native resources here.
#endif
        }

#if MEDIAPIPE_UNITY_PLUGIN
        /// <summary>
        /// Entry point for homuler/MediaPipeUnityPlugin Pose + Hand + Segmentation callbacks.
        /// Convert MediaPipe landmarks into TrackedSubject entries and feed UpdateTrackedSubjects().
        /// </summary>
        public void PushMediaPipeFrameResults(IReadOnlyList<TrackedSubject> subjects, Texture segmentationMask)
        {
            UpdateTrackedSubjects(subjects);
            if (segmentationMask != null)
            {
                UpdateSegmentationMask(segmentationMask);
            }
        }
#endif
    }
}
