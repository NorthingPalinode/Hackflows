using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace QingdaoDoorHouse.Sandwich
{
    public enum PhotoOutputPreset
    {
        Landscape_16x9_1920x1080 = 0,
        PhotoPrint_3x2_1800x1200 = 1
    }

    /// <summary>Per-IP visual fine-tuning (Inspector sliders, applied live without recompile).
    /// yawOffsetDeg: extra Y rotation deg; heightScaleMultiplier: 1.0 = authored size;
    /// localPosOffset: offset in FrontIPAnchor local space; idleBobAmplitude: idle bob metres (0 = 0.032 fallback).</summary>
    [Serializable]
    public struct IpTransformAdjustment
    {
        [Range(-180f, 180f)] public float yawOffsetDeg;
        [Range(0.3f, 2.5f)] public float heightScaleMultiplier;
        public Vector3 localPosOffset;
        [Range(0f, 0.2f)] public float idleBobAmplitude;
        public static IpTransformAdjustment Default => new IpTransformAdjustment
        {
            yawOffsetDeg = 0f, heightScaleMultiplier = 1f, localPosOffset = Vector3.zero, idleBobAmplitude = 0.032f
        };
    }

    /// <summary>
    /// Phase 2 Landscape Chest-Up Photo Booth Rig (URP 3-Camera 3-Layer Sandwich AR):
    /// - Layer 8 (IP_Behind): Full-bleed Hackflows hand-painted backdrop PNG (aspect-preserving Cover-Fit)
    ///                        + subtle atmospheric floating 3D light-dust particles matching current IP palette.
    /// - Layer 9 (IP_Person): Broadcast-grade edge-despilled, primary-person-isolated chest-up visitor portrait
    ///                        anchored flush to the bottom frame edge (no floating torso) and subtly shifted
    ///                        away from the foreground IP for balanced 16:9 composition.
    /// - Layer 10 (IP_Front): 4 real 3D .glb IP characters (Xuanqing / Maiya / Abai / Maywind) standing in front
    ///                        of the visitor with auto-normalized height (48% frame height), lively squash-and-stretch
    ///                        idle, real-time gaze tracking, sparkle bursts, speech bubbles, a soft glow halo underfoot,
    ///                        per-IP lighting from Hackflows lighting.json, and instant hotkeys (1-4/K/L/R/O/P/...).
    /// </summary>
    public class SandwichBoothRig : MonoBehaviour
    {
        public const string LayerNameBehind = "IP_Behind";
        public const string LayerNamePerson = "IP_Person";
        public const string LayerNameFront = "IP_Front";

        public const int FallbackLayerBehind = 8;
        public const int FallbackLayerPerson = 9;
        public const int FallbackLayerFront = 10;

        public const int IpCount = 4;
        public const int BackgroundCount = 6;

        private const string CutoutShaderName = "QingdaoDoorHouse/URP_PersonCutout";
        private const string ComplianceFooterText = "文旅互动纪念，非新闻报道 · AI 创意互动合影";

        private struct IpPreset
        {
            public string id;
            public string displayName;
            public string sceneLabel;
            public string greetingLine;
            public int defaultBgIndex;
            public Color keyColor;
            public float keyIntensity;
            public Vector3 keyFromDirThreeJs;
            public Color fillColor;
            public float fillIntensity;
            public Color rimColor;
            public float rimIntensity;
            public Vector3 rimFromDirThreeJs;
            public Color ambientColor;
            public Color warmTone;
            public Color moteColor;
            public string[] bubbleLines;
        }

        private static readonly string[] BackgroundLabels =
        {
            "道观清境 (bg_xuanqing)",
            "青岛麦香屋 (bg_maiya)",
            "栈桥碧海 (bg_abai)",
            "海滨日落 (bg_maywind)",
            "老街门廊 (bg_porch)",
            "开门迎客 (bg_facade_open)"
        };

        // Extracted directly from NorthingPalinode/Hackflows web/art/v7/lighting.json
        // Intensity calibrated for URP DirectionalLight so PBR .glb models stay crisp and vibrant without clipping.
        private static readonly IpPreset[] IpPresets =
        {
            // 0: taoist (海豹道士 · 玄清)
            new IpPreset
            {
                id = "xuanqing",
                displayName = "海豹道士 · 玄清",
                sceneLabel = "道观清境",
                greetingLine = "崂山云雾绕清茶，海风拂面迎远客",
                defaultBgIndex = 0,
                keyColor = HexColor(0xFF, 0xF1, 0xCF),
                keyIntensity = 1.46f,
                keyFromDirThreeJs = new Vector3(-0.55f, 0.74f, 0.39f),
                fillColor = HexColor(0xA8, 0xE5, 0xEE),
                fillIntensity = 0.56f,
                rimColor = HexColor(0xFF, 0xEB, 0xBC),
                rimIntensity = 0.95f,
                rimFromDirThreeJs = new Vector3(-0.57f, 0.54f, -0.62f),
                ambientColor = HexColor(0xCA, 0xE3, 0xE2),
                warmTone = HexColor(0xF9, 0xFF, 0xFA),
                moteColor = HexColor(0xFF, 0xEB, 0xBC),
                bubbleLines = new[]
                {
                    "道友挥手啦！摆个耶一起入画~",
                    "崂山清风正盛，来张仙气合影吧~",
                    "我在看你呢，按空格定格此刻！"
                }
            },
            // 1: brewer (麦芽师傅)
            new IpPreset
            {
                id = "maiya",
                displayName = "麦芽师傅",
                sceneLabel = "青岛麦香屋",
                greetingLine = "黄金麦芽鲜酿香，欢聚青岛老街坊",
                defaultBgIndex = 1,
                keyColor = HexColor(0xFF, 0xE1, 0xB7),
                keyIntensity = 1.58f,
                keyFromDirThreeJs = new Vector3(-0.68f, 0.63f, 0.38f),
                fillColor = HexColor(0xC5, 0xDC, 0xEC),
                fillIntensity = 0.42f,
                rimColor = HexColor(0xFF, 0xBB, 0x67),
                rimIntensity = 1.20f,
                rimFromDirThreeJs = new Vector3(-0.58f, 0.50f, -0.65f),
                ambientColor = HexColor(0xEF, 0xC9, 0x9F),
                warmTone = HexColor(0xFF, 0xF3, 0xE2),
                moteColor = HexColor(0xFF, 0xCC, 0x7A),
                bubbleLines = new[]
                {
                    "哈喽伙计！举起手来一起干杯拍一张~",
                    "登州路麦芽飘香，笑一个最上镜！",
                    "这动作真带劲，快按空格咔嚓！"
                }
            },
            // 2: gull (海鸥阿白)
            new IpPreset
            {
                id = "abai",
                displayName = "海鸥阿白",
                sceneLabel = "栈桥碧海",
                greetingLine = "栈桥海风伴飞鸥，温馨提示：请勿投喂油条哦",
                defaultBgIndex = 2,
                keyColor = HexColor(0xFF, 0xF1, 0xD9),
                keyIntensity = 1.52f,
                keyFromDirThreeJs = new Vector3(0.64f, 0.64f, 0.42f),
                fillColor = HexColor(0xA5, 0xDF, 0xFF),
                fillIntensity = 0.54f,
                rimColor = HexColor(0xFF, 0xDF, 0xA2),
                rimIntensity = 1.00f,
                rimFromDirThreeJs = new Vector3(0.65f, 0.38f, -0.67f),
                ambientColor = HexColor(0xC4, 0xDF, 0xEA),
                warmTone = HexColor(0xFF, 0xFA, 0xF3),
                moteColor = HexColor(0xD8, 0xF3, 0xFF),
                bubbleLines = new[]
                {
                    "嘎嘎！看到你挥手啦（文明观鸥，请勿投喂哦）~",
                    "栈桥海风正好，和我一起看镜头！",
                    "比个耶！今天我当你的合影搭子~"
                }
            },
            // 3: wind (五月的风)
            new IpPreset
            {
                id = "maywind",
                displayName = "五月的风",
                sceneLabel = "海滨日落",
                greetingLine = "橘色晚霞映海湾，留住青岛高光瞬间",
                defaultBgIndex = 3,
                keyColor = HexColor(0xFF, 0xDE, 0xC1),
                keyIntensity = 1.44f,
                keyFromDirThreeJs = new Vector3(0.74f, 0.44f, 0.50f),
                fillColor = HexColor(0xC7, 0xC7, 0xFF),
                fillIntensity = 0.58f,
                rimColor = HexColor(0xFF, 0xB5, 0x68),
                rimIntensity = 1.25f,
                rimFromDirThreeJs = new Vector3(0.76f, 0.21f, -0.61f),
                ambientColor = HexColor(0xDA, 0xC4, 0xE1),
                warmTone = HexColor(0xFF, 0xF0, 0xF2),
                moteColor = HexColor(0xFF, 0xC1, 0x86),
                bubbleLines = new[]
                {
                    "海风感应到你挥手啦！比个心拍一张~",
                    "五四广场晚霞正好，留住今日高光！",
                    "准备好没？按空格 3-2-1 咔嚓！"
                }
            }
        };

        [Header("Core Components")]
        [SerializeField] private SandwichCameraInput cameraInput;
        [SerializeField] private MediaPipeSelfieSegmenter segmenter;
        [Tooltip("Phase 4 two-hand gesture engine. Auto-added in Awake when missing (old scenes need no rebuild).")]
        [SerializeField] private MediaPipeGestureController gestureController;

        [Header("Phase 4 Live Reality Mode (pure real scene + foreground 3D IP)")]
        [Tooltip("True = fullscreen live camera on Layer 8, portrait cutout OFF, 3D IP floats on the real scene. Forced ON in Start so old scenes go pure-real without rebuild.")]
        [SerializeField] private bool liveCameraRealityMode = true;
        [Tooltip("False (default) = only first 3 IPs cycle (xuanqing/maiya/abai). True enables the reserved 4th slot (maywind) once its new .glb arrives.")]
        [SerializeField] private bool includeFourthIpInCycle = true;

        [Header("URP 3-Camera Stack")]
        [SerializeField] private Camera backCamera;
        [SerializeField] private Camera personCamera;
        [SerializeField] private Camera frontCamera;

        [Header("Scene Lighting (Driven by Hackflows lighting.json)")]
        [SerializeField] private Light keyLight;
        [SerializeField] private Light fillLight;
        [SerializeField] private Light rimLight;

        [Header("Phase 2 Assets (4 Foreground 3D .glb IPs + 6 Backdrop PNGs)")]
        [Tooltip("Order: 0=xuanqing, 1=maiya, 2=abai, 3=maywind")]
        [SerializeField] private GameObject[] ipModelPrefabs = new GameObject[IpCount];
        [Tooltip("Order: 0=bg_xuanqing, 1=bg_maiya, 2=bg_abai, 3=bg_maywind, 4=bg_porch, 5=bg_facade_open")]
        [SerializeField] private Texture2D[] backgroundTextures = new Texture2D[BackgroundCount];

        [Header("Scene Anchors & Renderers")]
        [SerializeField] private Renderer backdropRenderer;
        [SerializeField] private Material backdropMaterial;
        [SerializeField] private ParticleSystem ambientMotesParticles;
        [SerializeField] private Material ambientMotesMaterial;
        [SerializeField] private Transform customBack3DAnchor;
        [SerializeField] private Transform frontIpAnchor;
        [SerializeField] private Transform customFront3DAnchor;
        [SerializeField] private Renderer personCutoutRenderer;
        [SerializeField] private Material personCutoutMaterial;

        [Header("Landscape Chest-Up Framing & Output")]
        [SerializeField] private PhotoOutputPreset photoOutputPreset = PhotoOutputPreset.Landscape_16x9_1920x1080;
        [Tooltip("Default active IP index (0=Xuanqing, 1=Maiya, 2=Abai, 3=Maywind).")]
        [SerializeField, Range(0, IpCount - 1)] private int activeIpIndex = 0;
        [SerializeField, Range(0, BackgroundCount - 1)] private int activeBackgroundIndex = 0;
        [Tooltip("True = foreground 3D IP stands at lower-right; False = lower-left (hotkey L).")]
        [SerializeField] private bool ipOnRightSide = true;
        [Tooltip("Horizontal shift applied to the chest-up visitor portrait away from the foreground IP.")]
        [SerializeField, Range(0f, 0.45f)] private float personHorizontalShift = 0.18f;
        [Tooltip("Target foreground 3D IP height as a fraction of viewport height (0.45~0.52 recommended).")]
        [SerializeField, Range(0.30f, 0.65f)] private float ipViewportHeightRatio = 0.48f;
        [Tooltip("Horizontal placement of foreground 3D IP in half-width ratio (0.55 = pleasant right/left third).")]
        [SerializeField, Range(0.35f, 0.78f)] private float ipHorizontalEdgeRatio = 0.56f;

        [Header("Per-IP Visual Tuning (xuanqing/maiya/abai/maywind) - drag in Inspector, applies live")]
        [Tooltip("Order must match ipModelPrefabs: 0=xuanqing, 1=maiya, 2=abai, 3=maywind. R key adds 90deg to current yawOffsetDeg.")]
        [SerializeField] private IpTransformAdjustment[] ipAdjustments =
        {
            new IpTransformAdjustment { yawOffsetDeg = 0f, heightScaleMultiplier = 1f, localPosOffset = Vector3.zero, idleBobAmplitude = 0.032f },
            new IpTransformAdjustment { yawOffsetDeg = 0f, heightScaleMultiplier = 1f, localPosOffset = Vector3.zero, idleBobAmplitude = 0.032f },
            new IpTransformAdjustment { yawOffsetDeg = 0f, heightScaleMultiplier = 1f, localPosOffset = Vector3.zero, idleBobAmplitude = 0.032f },
            new IpTransformAdjustment { yawOffsetDeg = 0f, heightScaleMultiplier = 1f, localPosOffset = Vector3.zero, idleBobAmplitude = 0.032f }
        };

        [Header("Cutout Shader Controls (Broadcast Anti-Fringe)")]
        [SerializeField] private bool mirrorX = true;
        [SerializeField] private bool flipY = false;
        [SerializeField] private bool flipMaskY = false;
        [SerializeField, Range(0.05f, 0.95f)] private float maskThreshold = 0.54f;
        [SerializeField, Range(0.005f, 0.35f)] private float edgeFeather = 0.065f;
        [SerializeField, Range(0f, 80f)] private float colorGuideStrength = 28.0f;
        [SerializeField, Range(0f, 2f)] private float maskShrink = 0.65f;
        [SerializeField, Range(0f, 1f)] private float edgeDespill = 0.80f;
        [SerializeField] private Color warmTint = new Color(1.0f, 0.955f, 0.895f, 1.0f);
        [SerializeField, Range(0f, 1f)] private float warmStrength = 0.10f;
        [SerializeField] private bool debugMaskOnly = false;

        [Header("Backdrop & Segmentation")]
        [SerializeField] private Color backdropFallbackColor = new Color(0.055f, 0.105f, 0.175f, 1f);
        [SerializeField, Range(0f, 60f)] private float segmentationMaxFps = 24f;

        [Header("HUD & Snapshot")]
        [SerializeField] private bool showDebugHud = false;

        [Header("Live Interaction (Tracking / Reaction / Bubbles)")]
        [Tooltip("Wave/high-motion reaction trigger: UpperBodyMotionEnergy above this spawns the happy double-jump, sparkles and speech bubble.")]
        [SerializeField, Range(0.05f, 0.9f)] private float interactionMotionThreshold = 0.30f;
        [Tooltip("Minimum seconds between two interactive reactions so motion spikes cannot spam the animation.")]
        [SerializeField, Range(0.5f, 6f)] private float interactionCooldownSeconds = 2.5f;
        [SerializeField] private bool enableInteractionBubbles = true;
        [SerializeField] private bool enableSparkleBursts = true;
        [SerializeField] private bool enableGlowHalo = true;


        private static readonly int PropMainTex = Shader.PropertyToID("_MainTex");
        private static readonly int PropBaseMap = Shader.PropertyToID("_BaseMap");
        private static readonly int PropMaskTex = Shader.PropertyToID("_MaskTex");
        private static readonly int PropMirrorX = Shader.PropertyToID("_MirrorX");
        private static readonly int PropFlipY = Shader.PropertyToID("_FlipY");
        private static readonly int PropFlipMaskY = Shader.PropertyToID("_FlipMaskY");
        private static readonly int PropMaskThreshold = Shader.PropertyToID("_MaskThreshold");
        private static readonly int PropEdgeFeather = Shader.PropertyToID("_EdgeFeather");
        private static readonly int PropColorGuideStrength = Shader.PropertyToID("_ColorGuideStrength");
        private static readonly int PropMaskShrink = Shader.PropertyToID("_MaskShrink");
        private static readonly int PropEdgeDespill = Shader.PropertyToID("_EdgeDespill");
        private static readonly int PropWarmTint = Shader.PropertyToID("_WarmTint");
        private static readonly int PropWarmStrength = Shader.PropertyToID("_WarmStrength");
        private static readonly int PropDebugMaskOnly = Shader.PropertyToID("_DebugMaskOnly");
        private static readonly int PropBaseColor = Shader.PropertyToID("_BaseColor");
        private static readonly int PropLegacyColor = Shader.PropertyToID("_Color");

        private const float CameraZ = -4.5f;
        private const float CameraFov = 36f;
        private const float BackdropZ = 3.5f;
        private const float MotesZ = 1.4f;
        private const float FrontIpZ = -1.1f;

        private int _behindLayer = FallbackLayerBehind;
        private int _personLayer = FallbackLayerPerson;
        private int _frontLayer = FallbackLayerFront;

        private Material _runtimeCutoutMaterial;
        private Material _runtimeBackdropMaterial;
        private Material _runtimeMoteMaterial;
        private Texture2D _blackFallbackTex;
        private Texture2D _moteGlowTex;
        private bool _ownsCutoutMaterial;
        private bool _ownsBackdropMaterial;
        private bool _ownsMoteMaterial;
        private Material _runtimeSparkleMaterial;
        private bool _ownsSparkleMaterial;
        private ParticleSystem _ipSparkleBurst;
        private MeshRenderer _glowHaloRenderer;
        private Material _runtimeHaloMaterial;
        private bool _ownsHaloMaterial;

        private readonly Transform[] _ipSlotRoots = new Transform[IpCount];
        private readonly Transform[] _ipModelPivots = new Transform[IpCount];
        private readonly float[] _ipExtraYawDegrees = new float[IpCount];

        private float _lastSegTime;
        private int _lastProcessedCameraFrame = -1;
        private float _smoothedFps = 60f;
        private int _lastBackAnchorChildCount = -1;
        private int _lastFrontAnchorChildCount = -1;

        private bool _isCapturingSnapshot;
        private bool _externalHudSuppressed;
        private bool _hideFooterForCleanCapture;
        private float _celebrationStartTime = -100f;
        private float _celebrationDuration;
        private float _celebrationEndTime = -100f;
        private string _toastMessage = "";
        private float _toastExpireTime;

        // Live interaction state (real-time person tracking feedback)
        private bool _wasPrimaryPresent;
        private float _smoothedLookYaw;
        private float _smoothedLookPitch;
        private float _interactionStartTime = -100f;
        private float _interactionEndTime = -100f;
        private float _lastInteractionTime = -100f;
        private float _entranceStartTime = -100f;
        private float _entranceEndTime = -100f;
        private float _nextIdleHopTime = 4.5f;
        private float _idleHopStartTime = -100f;
        private float _idleHopEndTime = -100f;
        private float _bubbleStartTime = -100f;
        private float _bubbleEndTime = -100f;
        private string _bubbleText = "";
        private int _bubbleLineCursor;
        private float _haloPulse = 1f;
        private bool _cameraEventWired;

        // ---- Phase 4: GLB measured facing calibration (Python vertex/bone analysis 2026-12-19) ----
        // Tripo models (xuanqing/abai/maywind): face protrudes toward -X in glTF -> Unity front = -X.
        // Ry(-90)*(-1,0,0) = (0,0,-1) = straight at the audience/camera.
        // maiya (skinned): vertex analysis suggested Ry(+90), BUT the on-screen Play screenshot
        // (Phase 4C, 2026-12-19) proved the master facing away from the audience at +90, so the
        // measured-in-game value is -90 like the Tripo models. Trust the screenshot over the
        // offline bone-direction estimate; per-IP fine-tune stays in ipAdjustments.yawOffsetDeg (R key).
        // maywind (Phase 4B 8-anim GLB): MW_Lid_Lower/Upper_L/R eye nodes sit at glTF z=+0.256 -> after glTFast
        // (X flip only) the face points +Z; camera looks +Z from -Z, so Ry(180) turns the face to -Z (user).
        private static readonly float[] DefaultFacingYawDegrees = { -90f, -90f, -90f, 180f };

        // ---- Phase 4: palm-cradle flight state ----
        private enum PalmRigState { Standing = 0, FlyingToPalm = 1, OnPalm = 2, Returning = 3 }
        private PalmRigState _palmState = PalmRigState.Standing;
        private float _palmFlightStartTime = -100f;
        private float _palmFlightDuration = 0.35f;
        private Vector3 _palmFlightFromPos;
        private Vector3 _palmReturnFromPos;
        private Vector3 _standingAnchorPos;
        private bool _hasStandingAnchorPos;
        private float _palmScaleCurrent = 1f;
        private bool _photoCountdownLock;
        private Vector2 _lockedPalmViewport;
        private bool _hasLockedPalm;

        // ---- Phase 4: per-IP photo special effects (Layer 10) ----
        private readonly ParticleSystem[] _photoFxSystems = new ParticleSystem[IpCount];
        private readonly GameObject[] _photoFxGroups = new GameObject[IpCount];
        private readonly MeshRenderer[] _photoFxDiscs = new MeshRenderer[IpCount];
        // Phase 4C: per-IP additive materials + procedurally generated soft textures
        // (feathered aura/ring disc + star-glow / hollow bubble particle sprite).
        // Per-IP arrays so 玄清/阿白/五月的风 can tint/shape independently and 麦芽 gets bubbles.
        private readonly Material[] _runtimeFxDiscMaterials = new Material[IpCount];
        private readonly Material[] _runtimeFxParticleMaterials = new Material[IpCount];
        private readonly Texture2D[] _fxAuraTextures = new Texture2D[IpCount];
        private readonly Texture2D[] _fxParticleTextures = new Texture2D[IpCount];
        private float _fxStartTime = -100f;
        private float _fxDuration = 2.5f;
        private int _fxIpIndex = -1;
        private bool _fxOnPalm;

        // ---- Phase 4: live-reality fullscreen backdrop material ----
        private Material _runtimeLiveBackdropMaterial;
        private bool _ownsLiveBackdropMaterial;

        private GUIStyle _hudBoxStyle;
        private GUIStyle _hudTextStyle;
        private GUIStyle _footerBoxStyle;
        private GUIStyle _footerTextStyle;
        private GUIStyle _toastStyle;
        private GUIStyle _bubbleBoxStyle;
        private GUIStyle _bubbleTextStyle;
        private Texture2D _hudBgTex;
        private Texture2D _footerBgTex;
        private Texture2D _toastBgTex;
        private Texture2D _bubbleBgTex;

        public Transform CustomBack3DAnchor => customBack3DAnchor;
        public Transform FrontIpAnchor => frontIpAnchor;
        public Transform CustomFront3DAnchor => customFront3DAnchor;
        public Camera BackCamera => backCamera;
        public Camera PersonCamera => personCamera;
        public Camera FrontCamera => frontCamera;
        public PhotoOutputPreset CurrentPhotoOutputPreset
        {
            get => photoOutputPreset;
            set => photoOutputPreset = value;
        }

        // ---- Phase 3 Expo closed-loop public API (used by SandwichExpoFlow) ----
        public string CurrentIpId => IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)].id;
        public string CurrentIpDisplayName => IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)].displayName;
        public string CurrentIpGreetingLine => IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)].greetingLine;
        public int CurrentIpIndex => activeIpIndex;
        public IpTransformAdjustment[] IpAdjustments => GetIpAdjustments();
        public bool IsDebugHudVisible => showDebugHud && !_externalHudSuppressed && !_isCapturingSnapshot;
        public bool IsCleanCaptureInProgress => _isCapturingSnapshot;
        public PhotoOutputPreset PhotoOutputPresetValue
        {
            get => photoOutputPreset;
            set => photoOutputPreset = value;
        }
        public PhotoOutputPreset TogglePhotoOutputPreset()
        {
            photoOutputPreset = photoOutputPreset == PhotoOutputPreset.PhotoPrint_3x2_1800x1200
                ? PhotoOutputPreset.Landscape_16x9_1920x1080
                : PhotoOutputPreset.PhotoPrint_3x2_1800x1200;
            string label = photoOutputPreset == PhotoOutputPreset.PhotoPrint_3x2_1800x1200 ? "3:2 (1800x1200)" : "16:9 (1920x1080)";
            ShowToast($"输出尺寸已切换：{label}");
            return photoOutputPreset;
        }
        public void SetDebugHudSuppressed(bool suppressed) { _externalHudSuppressed = suppressed; }
        public void SetDebugHudVisible(bool visible) { showDebugHud = visible; }
        public bool IsInteractiveReactionActive => Time.time < _interactionEndTime;
        public string CurrentBubbleText => (Time.time < _bubbleEndTime) ? _bubbleText : "";
        /// <summary>Happy double-jump + squash &stretch + sparkle burst + speech bubble. Called by motion detection and on request.</summary>
        public void TriggerIpInteractiveReaction()
        {
            float now = Time.time;
            _interactionStartTime = now;
            _interactionEndTime = now + 1.4f;
            _lastInteractionTime = now;
            _haloPulse = 1.6f;
            BurstIpSparkles(20);
            ShowNextBubbleLine();
        }
        private void ShowNextBubbleLine()
        {
            if (!enableInteractionBubbles) return;
            IpPreset preset = IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)];
            string[] lines = preset.bubbleLines;
            if (lines == null || lines.Length == 0) return;
            _bubbleText = lines[_bubbleLineCursor % lines.Length];
            _bubbleLineCursor++;
            _bubbleStartTime = Time.time;
            _bubbleEndTime = Time.time + 3.2f;
        }
        private void TriggerEntrancePop()
        {
            _entranceStartTime = Time.time;
            _entranceEndTime = Time.time + 0.65f;
            BurstIpSparkles(16);
        }
        public bool DebugHudSuppressed => _externalHudSuppressed;
        public void TriggerIpCelebration(float durationSec = 2.5f)
        {
            float d = Mathf.Clamp(durationSec, 0.3f, 10f);
            _celebrationStartTime = Time.time;
            _celebrationDuration = d;
            _celebrationEndTime = Time.time + d;
        }
        public bool IsCelebrating => Time.time < _celebrationEndTime;

        // ---- Phase 4 public API ----
        public int ActiveIpCycleCount => includeFourthIpInCycle ? IpCount : 3;
        public bool IsOnPalm => _palmState == PalmRigState.OnPalm || _palmState == PalmRigState.FlyingToPalm;
        public MediaPipeGestureController GestureController => gestureController;
        public bool LiveCameraRealityMode => liveCameraRealityMode;
        public bool IncludeFourthIpInCycle => includeFourthIpInCycle;
        public bool IsPhotoCountdownLocked => _photoCountdownLock;

        /// <summary>Cycle to the next IP within the active cycle (0-1-2, or 0-3 when the 4th slot is enabled). Wired to the wave gesture.</summary>
        public void CycleToNextIp()
        {
            SelectIp(activeIpIndex + 1, syncBackground: true, showToast: true);
        }

        /// <summary>During the 3-2-1 countdown the IP stays locked on the palm even if tracking flickers for a moment.</summary>
        public void SetPhotoCountdownLock(bool locked)
        {
            _photoCountdownLock = locked;
            if (locked && gestureController != null && gestureController.IsPalmCradleActive)
            {
                _lockedPalmViewport = gestureController.PalmAnchorViewport;
                _hasLockedPalm = true;
            }
            if (!locked)
            {
                _hasLockedPalm = false;
            }
        }

        private IpTransformAdjustment[] GetIpAdjustments()
        {
            if (ipAdjustments == null || ipAdjustments.Length != IpCount)
            {
                IpTransformAdjustment[] arr = new IpTransformAdjustment[IpCount];
                for (int i = 0; i < IpCount; i++) arr[i] = IpTransformAdjustment.Default;
                ipAdjustments = arr;
            }
            return ipAdjustments;
        }
        private IpTransformAdjustment GetAdjustment(int idx)
        {
            IpTransformAdjustment[] arr = GetIpAdjustments();
            IpTransformAdjustment a = arr[Mathf.Clamp(idx, 0, IpCount - 1)];
            if (a.heightScaleMultiplier < 0.01f) a.heightScaleMultiplier = 1f;
            return a;
        }
        private void SetAdjustmentYaw(int idx, float yawDeg)
        {
            int clamped = Mathf.Clamp(idx, 0, IpCount - 1);
            IpTransformAdjustment[] arr = GetIpAdjustments();
            IpTransformAdjustment a = arr[clamped];
            a.yawOffsetDeg = ((yawDeg % 360f) + 360f) % 360f;
            if (a.yawOffsetDeg > 180f) a.yawOffsetDeg -= 360f;
            if (a.heightScaleMultiplier < 0.01f) a.heightScaleMultiplier = 1f;
            arr[clamped] = a;
            _ipExtraYawDegrees[clamped] = a.yawOffsetDeg;
        }
        private void ApplyAdjustmentScales()
        {
            for (int i = 0; i < IpCount; i++)
            {
                if (_ipModelPivots[i] != null)
                {
                    float m = Mathf.Clamp(GetAdjustment(i).heightScaleMultiplier, 0.3f, 2.5f);
                    _ipModelPivots[i].localScale = new Vector3(m, m, m);
                }
            }
        }
        public byte[] TryEncodeRawCameraJpg(int quality = 80)
        {
            Texture src = cameraInput != null ? cameraInput.CurrentTexture : null;
            if (src == null || src.width < 16 || src.height < 16) return null;
            Texture2D copy = null;
            try
            {
                copy = new Texture2D(src.width, src.height, TextureFormat.RGB24, false);
                RenderTexture rt = RenderTexture.GetTemporary(src.width, src.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                RenderTexture prev = RenderTexture.active;
                try { Graphics.Blit(src, rt); RenderTexture.active = rt; copy.ReadPixels(new UnityEngine.Rect(0, 0, src.width, src.height), 0, 0, false); copy.Apply(false, false); }
                finally { RenderTexture.active = prev; RenderTexture.ReleaseTemporary(rt); }
                return copy.EncodeToJPG(quality);
            }
            catch (Exception) { return null; }
            finally { if (copy != null) Destroy(copy); }
        }
        /// <summary>Capture one clean (no HUD) AR composite PNG + raw camera JPG.
        /// Callback: (cleanPngBytes, rawCameraJpgOrNull, width, height, ipId). Also saves PNG to UnityApp/Captures/.
        /// Never writes LocalAiServer/output/latest_photo.png.</summary>
        public void CaptureCleanSnapshotBytes(Action<byte[], byte[], int, int, string> onCaptured)
        {
            if (_isCapturingSnapshot)
            {
                if (onCaptured != null) onCaptured(null, null, 0, 0, CurrentIpId);
                return;
            }
            StartCoroutine(CaptureCleanSnapshotCoroutine(onCaptured));
        }
        private IEnumerator CaptureCleanSnapshotCoroutine(Action<byte[], byte[], int, int, string> onCaptured)
        {
            _isCapturingSnapshot = true;
            _hideFooterForCleanCapture = true;
            bool prevHud = showDebugHud;
            string prevToast = _toastMessage; float prevToastExp = _toastExpireTime;
            showDebugHud = false; _toastMessage = ""; _toastExpireTime = 0f;
            yield return new WaitForEndOfFrame();
            byte[] png = null; byte[] jpg = null; int tw = 0, th = 0; string ipId = CurrentIpId;
            Texture2D raw = null; Texture2D fmt = null;
            try
            {
                jpg = TryEncodeRawCameraJpg(80);
                raw = ScreenCapture.CaptureScreenshotAsTexture();
                if (raw != null)
                {
                    GetTargetPhotoDimensions(out tw, out th, out string tag);
                    fmt = CropAndResizeToPreset(raw, tw, th);
                    png = fmt.EncodeToPNG();
                    string fileName = $"sandwich_{ipId}_{tag}_{DateTime.Now:yyyyMMdd_HHmmss}.png";
                    string dir = Path.GetFullPath(Path.Combine(Application.dataPath, "../Captures"));
                    AtomicWritePng(dir, fileName, png);
                }
            }
            catch (Exception ex) { Debug.LogWarning($"[SandwichBoothRig] Clean snapshot failed: {ex.Message}"); png = null; }
            finally
            {
                if (fmt != null && fmt != raw) Destroy(fmt);
                if (raw != null) Destroy(raw);
                showDebugHud = prevHud; _toastMessage = prevToast; _toastExpireTime = prevToastExp;
                _hideFooterForCleanCapture = false; _isCapturingSnapshot = false;
            }
            if (onCaptured != null) onCaptured(png, jpg, tw, th, ipId);
        }

        private void Awake()
        {
            ResolveLayers();
            // Phase 4C: live-reality mode never runs portrait segmentation — disable the
            // segmenter as early as possible so its Awake/Start cannot load the 16 MB
            // multiclass model and burn CPU needed by hand gestures + 60 FPS live feed.
            // (MediaPipeSelfieSegmenter also self-guards via LiveCameraRealityMode,
            // because Awake order across components on one GameObject is undefined.)
            if (liveCameraRealityMode && segmenter != null)
            {
                segmenter.enabled = false;
            }
            EnsureRigSetup(personCutoutMaterial, backdropMaterial, ambientMotesMaterial);
            InitializeRuntimeMaterials();
            CacheOrBuildFrontIpSlots(forceRebuild: false);

            if (cameraInput != null)
            {
                cameraInput.EnableStandaloneHotkey = false;
            }
            EnsureCameraSourceEventWired();
            if (segmenter != null && segmentationMaxFps > 0f)
            {
                segmenter.MaxInferenceFps = segmentationMaxFps;
            }

            // Phase 4 no-rebuild rule: auto-attach the gesture engine on old scenes too.
            if (gestureController == null)
            {
                gestureController = GetComponent<MediaPipeGestureController>();
            }
            if (gestureController == null)
            {
                gestureController = gameObject.AddComponent<MediaPipeGestureController>();
            }
        }

        private void Start()
        {
            // Phase 4 no-rebuild rule: old scenes become pure live-reality on Play.
            liveCameraRealityMode = true;
            if (segmenter != null)
            {
                segmenter.enabled = false;
            }
            if (activeIpIndex < 0 || activeIpIndex >= ActiveIpCycleCount)
            {
                activeIpIndex = 0;
            }
            ApplyLiveRealityMode();
            ConfigureCameraStack();
            SelectIp(activeIpIndex, syncBackground: true, showToast: false);
            UpdateBackdropQuadTransform();
            UpdatePersonQuadTransform();
            UpdateFrontIpAnchorPlacement();
            SyncAnchorChildLayers(force: true);
            UpdateShaderProperties();
        }

        private void Update()
        {
            HandleHotkeys();

            if (Time.unscaledDeltaTime > 0.0001f)
            {
                float instantFps = 1f / Time.unscaledDeltaTime;
                _smoothedFps = Mathf.Lerp(_smoothedFps, instantFps, 0.1f);
            }

            SyncFrontCameraWithBack();
            UpdateBackdropQuadTransform();
            UpdatePersonQuadTransform();
            UpdateFrontIpAnchorPlacement();
            UpdateLiveInteraction();
            UpdatePalmRig();
            UpdatePhotoFx();
            if (liveCameraRealityMode && gestureController != null && cameraInput != null && cameraInput.IsReady)
            {
                gestureController.ProcessFrame(cameraInput.CurrentTexture);
            }
            UpdateLiveBackdropTexture();
            AnimateActiveFrontIp();
            SyncAnchorChildLayers(force: false);

            if (!liveCameraRealityMode && cameraInput != null && segmenter != null && cameraInput.IsReady)
            {
                bool hasNewFrame = cameraInput.FrameCount != _lastProcessedCameraFrame;
                float minInterval = segmentationMaxFps > 0.01f ? (1f / segmentationMaxFps) : 0f;
                if (hasNewFrame && (minInterval <= 0f || (Time.realtimeSinceStartup - _lastSegTime) >= minInterval))
                {
                    _lastSegTime = Time.realtimeSinceStartup;
                    _lastProcessedCameraFrame = cameraInput.FrameCount;
                    segmenter.ProcessFrame(cameraInput.CurrentTexture);
                }
            }

            UpdateShaderProperties();
        }

        private void OnDestroy()
        {
            if (_ownsCutoutMaterial && _runtimeCutoutMaterial != null)
            {
                Destroy(_runtimeCutoutMaterial);
                _runtimeCutoutMaterial = null;
            }

            if (_ownsBackdropMaterial && _runtimeBackdropMaterial != null)
            {
                Destroy(_runtimeBackdropMaterial);
                _runtimeBackdropMaterial = null;
            }

            if (_ownsMoteMaterial && _runtimeMoteMaterial != null)
            {
                Destroy(_runtimeMoteMaterial);
                _runtimeMoteMaterial = null;
            }

            if (_blackFallbackTex != null)
            {
                Destroy(_blackFallbackTex);
                _blackFallbackTex = null;
            }

            if (_moteGlowTex != null)
            {
                Destroy(_moteGlowTex);
                _moteGlowTex = null;
            }

            if (_hudBgTex != null)
            {
                Destroy(_hudBgTex);
                _hudBgTex = null;
            }

            if (_footerBgTex != null)
            {
                Destroy(_footerBgTex);
                _footerBgTex = null;
            }

            if (_toastBgTex != null)
            {
                Destroy(_toastBgTex);
                _toastBgTex = null;
            }

            if (_bubbleBgTex != null)
            {
                Destroy(_bubbleBgTex);
                _bubbleBgTex = null;
            }

            if (_ownsHaloMaterial && _runtimeHaloMaterial != null)
            {
                Destroy(_runtimeHaloMaterial);
                _runtimeHaloMaterial = null;
            }

            if (_ownsSparkleMaterial && _runtimeSparkleMaterial != null)
            {
                Destroy(_runtimeSparkleMaterial);
                _runtimeSparkleMaterial = null;
            }

            for (int i = 0; i < _runtimeFxDiscMaterials.Length; i++)
            {
                if (_runtimeFxDiscMaterials[i] != null)
                {
                    Destroy(_runtimeFxDiscMaterials[i]);
                    _runtimeFxDiscMaterials[i] = null;
                }
                if (_runtimeFxParticleMaterials[i] != null)
                {
                    Destroy(_runtimeFxParticleMaterials[i]);
                    _runtimeFxParticleMaterials[i] = null;
                }
                if (_fxAuraTextures[i] != null)
                {
                    Destroy(_fxAuraTextures[i]);
                    _fxAuraTextures[i] = null;
                }
                if (_fxParticleTextures[i] != null)
                {
                    Destroy(_fxParticleTextures[i]);
                    _fxParticleTextures[i] = null;
                }
            }

            if (_ownsLiveBackdropMaterial && _runtimeLiveBackdropMaterial != null)
            {
                Destroy(_runtimeLiveBackdropMaterial);
                _runtimeLiveBackdropMaterial = null;
            }

            if (cameraInput != null && _cameraEventWired)
            {
                cameraInput.OnCameraSourceChanged -= HandleCameraSourceChanged;
                _cameraEventWired = false;
            }
        }

        private void EnsureCameraSourceEventWired()
        {
            if (cameraInput != null && !_cameraEventWired)
            {
                cameraInput.OnCameraSourceChanged += HandleCameraSourceChanged;
                _cameraEventWired = true;
            }
        }

        private void HandleCameraSourceChanged(bool usingPineaCam, string message)
        {
            if (!string.IsNullOrEmpty(message))
            {
                ShowToast(message);
            }
        }

        /// <summary>
        /// Assigns the 4 foreground 3D .glb IP prefabs, 6 background PNG textures, and 3-point lights.
        /// Used by SandwichDemoMenu for one-click scene generation.
        /// </summary>
        public void ConfigurePhase2Assets(
            GameObject[] prefabs,
            Texture2D[] backgrounds,
            Light key,
            Light fill,
            Light rim)
        {
            if (prefabs != null)
            {
                ipModelPrefabs = new GameObject[IpCount];
                for (int i = 0; i < IpCount && i < prefabs.Length; i++)
                {
                    ipModelPrefabs[i] = prefabs[i];
                }
            }

            if (backgrounds != null)
            {
                backgroundTextures = new Texture2D[BackgroundCount];
                for (int i = 0; i < BackgroundCount && i < backgrounds.Length; i++)
                {
                    backgroundTextures[i] = backgrounds[i];
                }
            }

            if (key != null) keyLight = key;
            if (fill != null) fillLight = fill;
            if (rim != null) rimLight = rim;
        }

        /// <summary>
        /// Ensures cameras, backdrop, ambient light-dust particles, chest-up person quad,
        /// and 4 normalized foreground 3D IP slots exist. Safe in both Edit Mode and Play Mode.
        /// </summary>
        public void EnsureRigSetup(
            Material cutoutMaterialOverride = null,
            Material backdropMaterialOverride = null,
            Material moteMaterialOverride = null)
        {
            ResolveLayers();
            EnsureAssetArraysSized();

            if (cameraInput == null)
            {
                cameraInput = GetComponent<SandwichCameraInput>();
                if (cameraInput == null)
                {
                    cameraInput = gameObject.AddComponent<SandwichCameraInput>();
                }
            }

            if (segmenter == null)
            {
                segmenter = GetComponent<MediaPipeSelfieSegmenter>();
                if (segmenter == null)
                {
                    segmenter = gameObject.AddComponent<MediaPipeSelfieSegmenter>();
                }
            }

            if (cutoutMaterialOverride != null) personCutoutMaterial = cutoutMaterialOverride;
            if (backdropMaterialOverride != null) backdropMaterial = backdropMaterialOverride;
            if (moteMaterialOverride != null) ambientMotesMaterial = moteMaterialOverride;

            CleanupLegacyPhase1Placeholders();
            EnsureSceneLights();
            EnsureCameras();
            EnsureBackLayerSetup();
            EnsurePersonCutoutQuad();
            EnsureFrontLayerSetup();

            ConfigureCameraStack();
            CacheOrBuildFrontIpSlots(forceRebuild: !Application.isPlaying);
            ApplyIpLightingAndBackdrop(Mathf.Clamp(activeIpIndex, 0, IpCount - 1), Mathf.Clamp(activeBackgroundIndex, 0, BackgroundCount - 1));
            UpdateBackdropQuadTransform();
            UpdatePersonQuadTransform();
            UpdateFrontIpAnchorPlacement();
            SyncAnchorChildLayers(force: true);
        }

        private void EnsureAssetArraysSized()
        {
            if (ipModelPrefabs == null || ipModelPrefabs.Length != IpCount)
            {
                GameObject[] resized = new GameObject[IpCount];
                if (ipModelPrefabs != null)
                {
                    int copyLen = Mathf.Min(ipModelPrefabs.Length, IpCount);
                    Array.Copy(ipModelPrefabs, resized, copyLen);
                }
                ipModelPrefabs = resized;
            }

            if (ipAdjustments == null || ipAdjustments.Length != IpCount)
            {
                IpTransformAdjustment[] resizedAdj = new IpTransformAdjustment[IpCount];
                for (int i = 0; i < IpCount; i++)
                {
                    resizedAdj[i] = (ipAdjustments != null && i < ipAdjustments.Length) ? ipAdjustments[i] : IpTransformAdjustment.Default;
                    if (resizedAdj[i].heightScaleMultiplier < 0.01f) resizedAdj[i].heightScaleMultiplier = 1f;
                }
                ipAdjustments = resizedAdj;
            }

            if (backgroundTextures == null || backgroundTextures.Length != BackgroundCount)
            {
                Texture2D[] resized = new Texture2D[BackgroundCount];
                if (backgroundTextures != null)
                {
                    int copyLen = Mathf.Min(backgroundTextures.Length, BackgroundCount);
                    Array.Copy(backgroundTextures, resized, copyLen);
                }
                backgroundTextures = resized;
            }
        }

        private void CleanupLegacyPhase1Placeholders()
        {
            Transform oldDoor = transform.Find("Back3D_Layer8/QingdaoDoorFrame_Placeholder");
            if (oldDoor != null)
            {
                DestroyImmediateSafe(oldDoor.gameObject);
            }

            Transform oldProps = transform.Find("Front3D_Layer10/FloatingProps_Placeholder");
            if (oldProps != null)
            {
                DestroyImmediateSafe(oldProps.gameObject);
            }
        }

        private void EnsureSceneLights()
        {
            Transform lightsRoot = transform.Find("BoothLights");
            if (keyLight == null && lightsRoot != null)
            {
                Transform t = lightsRoot.Find("KeyLight_IP");
                if (t != null) keyLight = t.GetComponent<Light>();
            }
            if (fillLight == null && lightsRoot != null)
            {
                Transform t = lightsRoot.Find("FillLight_IP");
                if (t != null) fillLight = t.GetComponent<Light>();
            }
            if (rimLight == null && lightsRoot != null)
            {
                Transform t = lightsRoot.Find("RimLight_IP");
                if (t != null) rimLight = t.GetComponent<Light>();
            }

            if (keyLight == null || fillLight == null || rimLight == null)
            {
                if (lightsRoot == null)
                {
                    GameObject lr = new GameObject("BoothLights");
                    lr.transform.SetParent(transform, false);
                    lightsRoot = lr.transform;
                }

                if (keyLight == null)
                {
                    keyLight = CreateDirectionalLightChild(lightsRoot, "KeyLight_IP", LightShadows.Soft);
                }
                if (fillLight == null)
                {
                    fillLight = CreateDirectionalLightChild(lightsRoot, "FillLight_IP", LightShadows.None);
                }
                if (rimLight == null)
                {
                    rimLight = CreateDirectionalLightChild(lightsRoot, "RimLight_IP", LightShadows.None);
                }
            }
        }

        private static Light CreateDirectionalLightChild(Transform parent, string name, LightShadows shadows)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            Light l = go.AddComponent<Light>();
            l.type = LightType.Directional;
            l.shadows = shadows;
            return l;
        }

        private void ResolveLayers()
        {
            _behindLayer = ResolveLayer(LayerNameBehind, FallbackLayerBehind);
            _personLayer = ResolveLayer(LayerNamePerson, FallbackLayerPerson);
            _frontLayer = ResolveLayer(LayerNameFront, FallbackLayerFront);
        }

        private static int ResolveLayer(string layerName, int fallbackIndex)
        {
            int idx = LayerMask.NameToLayer(layerName);
            return idx >= 0 ? idx : fallbackIndex;
        }

        private void EnsureCameras()
        {
            if (backCamera == null)
            {
                Transform existing = transform.Find("BackCamera");
                GameObject camGo = existing != null ? existing.gameObject : new GameObject("BackCamera");
                camGo.transform.SetParent(transform, false);
                camGo.tag = "MainCamera";

                backCamera = camGo.GetComponent<Camera>();
                if (backCamera == null)
                {
                    backCamera = camGo.AddComponent<Camera>();
                }
                if (camGo.GetComponent<AudioListener>() == null)
                {
                    camGo.AddComponent<AudioListener>();
                }
            }

            // Flat eye-level 36deg portrait lens for clean 16:9 landscape chest-up framing
            backCamera.transform.localPosition = new Vector3(0f, 0f, CameraZ);
            backCamera.transform.localRotation = Quaternion.identity;
            backCamera.orthographic = false;
            backCamera.fieldOfView = CameraFov;
            backCamera.nearClipPlane = 0.1f;
            backCamera.farClipPlane = 40f;
            backCamera.clearFlags = CameraClearFlags.SolidColor;
            backCamera.backgroundColor = backdropFallbackColor;
            backCamera.depth = 0f;
            backCamera.cullingMask = (1 << 0) | (1 << _behindLayer);

            if (personCamera == null)
            {
                Transform existing = transform.Find("PersonCamera");
                GameObject camGo = existing != null ? existing.gameObject : new GameObject("PersonCamera");
                camGo.transform.SetParent(transform, false);
                camGo.transform.localPosition = new Vector3(0f, 0f, -20f);
                camGo.transform.localRotation = Quaternion.identity;

                personCamera = camGo.GetComponent<Camera>();
                if (personCamera == null)
                {
                    personCamera = camGo.AddComponent<Camera>();
                }
            }

            personCamera.orthographic = true;
            personCamera.orthographicSize = 1f;
            personCamera.nearClipPlane = 0.1f;
            personCamera.farClipPlane = 10f;
            personCamera.cullingMask = 1 << _personLayer;

            if (frontCamera == null)
            {
                Transform existing = transform.Find("FrontCamera");
                GameObject camGo = existing != null ? existing.gameObject : new GameObject("FrontCamera");
                camGo.transform.SetParent(transform, false);

                frontCamera = camGo.GetComponent<Camera>();
                if (frontCamera == null)
                {
                    frontCamera = camGo.AddComponent<Camera>();
                }
            }

            frontCamera.orthographic = false;
            frontCamera.cullingMask = 1 << _frontLayer;
            SyncFrontCameraWithBack();
        }

        private void ConfigureCameraStack()
        {
            if (backCamera == null || personCamera == null || frontCamera == null)
            {
                return;
            }

            UniversalAdditionalCameraData backData = backCamera.GetUniversalAdditionalCameraData();
            UniversalAdditionalCameraData personData = personCamera.GetUniversalAdditionalCameraData();
            UniversalAdditionalCameraData frontData = frontCamera.GetUniversalAdditionalCameraData();

            backData.renderType = CameraRenderType.Base;
            personData.renderType = CameraRenderType.Overlay;
            frontData.renderType = CameraRenderType.Overlay;

            // Exact URP 3-Layer Sandwich order: Backdrop+Particles (Layer 8) -> Cutout Person (Layer 9) -> 3D IP (Layer 10)
            List<Camera> stack = backData.cameraStack;
            if (stack != null)
            {
                stack.RemoveAll(c => c == null || c == personCamera || c == frontCamera);
                stack.Add(personCamera);
                stack.Add(frontCamera);
            }
        }

        private void SyncFrontCameraWithBack()
        {
            if (backCamera == null || frontCamera == null)
            {
                return;
            }

            frontCamera.transform.SetPositionAndRotation(backCamera.transform.position, backCamera.transform.rotation);
            frontCamera.fieldOfView = backCamera.fieldOfView;
            frontCamera.nearClipPlane = backCamera.nearClipPlane;
            frontCamera.farClipPlane = backCamera.farClipPlane;
        }

        private void EnsureBackLayerSetup()
        {
            Transform backRoot = transform.Find("Back3D_Layer8");
            if (backRoot == null)
            {
                GameObject rootGo = new GameObject("Back3D_Layer8");
                rootGo.transform.SetParent(transform, false);
                backRoot = rootGo.transform;
            }
            backRoot.gameObject.layer = _behindLayer;

            // 1) Full-bleed Hackflows hand-painted BackdropQuad
            if (backdropRenderer == null)
            {
                Transform existing = backRoot.Find("BackdropQuad");
                GameObject quadGo;
                if (existing != null)
                {
                    quadGo = existing.gameObject;
                }
                else
                {
                    quadGo = GameObject.CreatePrimitive(PrimitiveType.Quad);
                    quadGo.name = "BackdropQuad";
                    quadGo.transform.SetParent(backRoot, false);
                    Collider col = quadGo.GetComponent<Collider>();
                    if (col != null)
                    {
                        DestroyImmediateSafe(col);
                    }
                }

                quadGo.transform.localPosition = new Vector3(0f, 0f, BackdropZ);
                quadGo.transform.localRotation = Quaternion.identity;
                backdropRenderer = quadGo.GetComponent<Renderer>();
            }

            if (backdropRenderer != null)
            {
                backdropRenderer.gameObject.layer = _behindLayer;
                backdropRenderer.shadowCastingMode = ShadowCastingMode.Off;
                backdropRenderer.receiveShadows = false;
                if (backdropMaterial != null)
                {
                    backdropRenderer.sharedMaterial = backdropMaterial;
                }
            }

            // 2) Subtle atmospheric floating light-dust motes behind the visitor
            if (ambientMotesParticles == null)
            {
                Transform existing = backRoot.Find("AmbientMotes_Particles");
                GameObject psGo = existing != null ? existing.gameObject : new GameObject("AmbientMotes_Particles");
                psGo.transform.SetParent(backRoot, false);
                psGo.transform.localPosition = new Vector3(0f, 0f, MotesZ);
                psGo.transform.localRotation = Quaternion.identity;

                ambientMotesParticles = psGo.GetComponent<ParticleSystem>();
                if (ambientMotesParticles == null)
                {
                    ambientMotesParticles = psGo.AddComponent<ParticleSystem>();
                }
            }

            ConfigureAmbientMotesParticleSystem();
            ambientMotesParticles.gameObject.layer = _behindLayer;

            // 3) Optional CustomBack3DAnchor for future background accents
            if (customBack3DAnchor == null)
            {
                Transform anchor = backRoot.Find("CustomBack3DAnchor");
                if (anchor == null)
                {
                    GameObject anchorGo = new GameObject("CustomBack3DAnchor");
                    anchorGo.transform.SetParent(backRoot, false);
                    anchorGo.transform.localPosition = new Vector3(0f, 0f, 1.8f);
                    anchorGo.transform.localRotation = Quaternion.identity;
                    anchor = anchorGo.transform;
                }
                customBack3DAnchor = anchor;
            }
            customBack3DAnchor.gameObject.layer = _behindLayer;
        }

        private void ConfigureAmbientMotesParticleSystem()
        {
            if (ambientMotesParticles == null)
            {
                return;
            }

            // main.duration cannot be changed while the system is playing; stop and clear first.
            ambientMotesParticles.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

            var main = ambientMotesParticles.main;
            main.loop = true;
            main.prewarm = true;
            main.duration = 8f;
            main.startLifetime = new ParticleSystem.MinMaxCurve(5.0f, 9.0f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(0.05f, 0.16f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.045f, 0.145f);
            main.maxParticles = 36;
            main.simulationSpace = ParticleSystemSimulationSpace.Local;
            main.startColor = new ParticleSystem.MinMaxGradient(
                new Color(1f, 0.94f, 0.78f, 0.22f),
                new Color(1f, 0.98f, 0.90f, 0.42f));

            var emission = ambientMotesParticles.emission;
            emission.enabled = true;
            emission.rateOverTime = 4.5f;

            var shape = ambientMotesParticles.shape;
            shape.enabled = true;
            shape.shapeType = ParticleSystemShapeType.Box;
            shape.scale = new Vector3(6.8f, 3.6f, 0.8f);

            var velocity = ambientMotesParticles.velocityOverLifetime;
            velocity.enabled = true;
            // Phase 4C: every curve (linear, orbital, offsets, radial) shares one mode
            // (TwoConstants via MinMaxCurve(min,max)) — mixed modes spam 220 red errors.
            velocity.x = new ParticleSystem.MinMaxCurve(-0.08f, 0.08f);
            velocity.y = new ParticleSystem.MinMaxCurve(0.04f, 0.14f);
            velocity.z = new ParticleSystem.MinMaxCurve(-0.02f, 0.02f);
            velocity.orbitalX = new ParticleSystem.MinMaxCurve(0f, 0f);
            velocity.orbitalY = new ParticleSystem.MinMaxCurve(0f, 0f);
            velocity.orbitalZ = new ParticleSystem.MinMaxCurve(0f, 0f);
            velocity.orbitalOffsetX = new ParticleSystem.MinMaxCurve(0f, 0f);
            velocity.orbitalOffsetY = new ParticleSystem.MinMaxCurve(0f, 0f);
            velocity.orbitalOffsetZ = new ParticleSystem.MinMaxCurve(0f, 0f);
            velocity.radial = new ParticleSystem.MinMaxCurve(0f, 0f);

            var colorOverLife = ambientMotesParticles.colorOverLifetime;
            colorOverLife.enabled = true;
            Gradient grad = new Gradient();
            grad.SetKeys(
                new[]
                {
                    new GradientColorKey(Color.white, 0f),
                    new GradientColorKey(Color.white, 1f)
                },
                new[]
                {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(0.85f, 0.25f),
                    new GradientAlphaKey(0.75f, 0.75f),
                    new GradientAlphaKey(0f, 1f)
                });
            colorOverLife.color = new ParticleSystem.MinMaxGradient(grad);

            var sizeOverLife = ambientMotesParticles.sizeOverLifetime;
            sizeOverLife.enabled = true;
            AnimationCurve sizeCurve = new AnimationCurve(
                new Keyframe(0f, 0.4f),
                new Keyframe(0.5f, 1.0f),
                new Keyframe(1f, 0.35f));
            sizeOverLife.size = new ParticleSystem.MinMaxCurve(1f, sizeCurve);

            ParticleSystemRenderer psr = ambientMotesParticles.GetComponent<ParticleSystemRenderer>();
            if (psr != null)
            {
                psr.renderMode = ParticleSystemRenderMode.Billboard;
                psr.shadowCastingMode = ShadowCastingMode.Off;
                psr.receiveShadows = false;
                if (ambientMotesMaterial != null)
                {
                    psr.sharedMaterial = ambientMotesMaterial;
                }
            }

            // Only restart in play mode; never trigger playback in edit mode / batch scene build.
            if (Application.isPlaying)
            {
                ambientMotesParticles.Play(true);
            }
        }

        private void EnsurePersonCutoutQuad()
        {
            if (personCamera == null)
            {
                return;
            }

            if (personCutoutRenderer == null)
            {
                Transform existing = personCamera.transform.Find("PersonCutoutQuad");
                GameObject quadGo;
                if (existing != null)
                {
                    quadGo = existing.gameObject;
                }
                else
                {
                    quadGo = GameObject.CreatePrimitive(PrimitiveType.Quad);
                    quadGo.name = "PersonCutoutQuad";
                    quadGo.transform.SetParent(personCamera.transform, false);
                    Collider col = quadGo.GetComponent<Collider>();
                    if (col != null)
                    {
                        DestroyImmediateSafe(col);
                    }
                }

                quadGo.transform.localPosition = new Vector3(0f, 0f, 2f);
                quadGo.transform.localRotation = Quaternion.identity;
                quadGo.layer = _personLayer;
                personCutoutRenderer = quadGo.GetComponent<Renderer>();
            }
            else
            {
                personCutoutRenderer.gameObject.layer = _personLayer;
            }

            if (personCutoutRenderer != null)
            {
                personCutoutRenderer.shadowCastingMode = ShadowCastingMode.Off;
                personCutoutRenderer.receiveShadows = false;
                if (personCutoutMaterial != null)
                {
                    personCutoutRenderer.sharedMaterial = personCutoutMaterial;
                }
            }
        }

        private void EnsureFrontLayerSetup()
        {
            Transform frontRoot = transform.Find("Front3D_Layer10");
            if (frontRoot == null)
            {
                GameObject rootGo = new GameObject("Front3D_Layer10");
                rootGo.transform.SetParent(transform, false);
                frontRoot = rootGo.transform;
            }
            frontRoot.gameObject.layer = _frontLayer;

            if (frontIpAnchor == null)
            {
                Transform anchor = frontRoot.Find("FrontIPAnchor");
                if (anchor == null)
                {
                    GameObject anchorGo = new GameObject("FrontIPAnchor");
                    anchorGo.transform.SetParent(frontRoot, false);
                    anchorGo.transform.localPosition = new Vector3(1.10f, -1.04f, FrontIpZ);
                    anchorGo.transform.localRotation = Quaternion.identity;
                    anchor = anchorGo.transform;
                }
                frontIpAnchor = anchor;
            }
            frontIpAnchor.gameObject.layer = _frontLayer;

            if (customFront3DAnchor == null)
            {
                Transform anchor = frontRoot.Find("CustomFront3DAnchor");
                if (anchor == null)
                {
                    GameObject anchorGo = new GameObject("CustomFront3DAnchor");
                    anchorGo.transform.SetParent(frontRoot, false);
                    anchorGo.transform.localPosition = new Vector3(0f, -0.8f, FrontIpZ);
                    anchorGo.transform.localRotation = Quaternion.identity;
                    anchor = anchorGo.transform;
                }
                customFront3DAnchor = anchor;
            }
            customFront3DAnchor.gameObject.layer = _frontLayer;

            EnsureIpSparkleBurst(frontRoot);
            EnsureGlowHalo();
            EnsurePhotoEffectRig(frontRoot);
        }

        private void EnsureIpSparkleBurst(Transform frontRoot)
        {
            if (frontRoot == null) return;
            Transform existing = frontRoot.Find("IpSparkleBurst");
            GameObject go = existing != null ? existing.gameObject : new GameObject("IpSparkleBurst");
            if (existing == null) go.transform.SetParent(frontRoot, false);
            go.layer = _frontLayer;
            go.transform.localPosition = Vector3.zero;
            go.transform.localRotation = Quaternion.identity;
            go.transform.localScale = Vector3.one;

            ParticleSystem ps = go.GetComponent<ParticleSystem>();
            if (ps == null) ps = go.AddComponent<ParticleSystem>();
            _ipSparkleBurst = ps;

            ParticleSystemRenderer psr = go.GetComponent<ParticleSystemRenderer>();
            if (psr == null) psr = go.AddComponent<ParticleSystemRenderer>();
            psr.shadowCastingMode = ShadowCastingMode.Off;
            psr.receiveShadows = false;
            psr.renderMode = ParticleSystemRenderMode.Billboard;
            if (_runtimeSparkleMaterial != null) psr.sharedMaterial = _runtimeSparkleMaterial;

            // Guard: never touch `main` on a playing system (also protects Edit Mode).
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.loop = false;
            main.playOnAwake = false;
            main.duration = 0.9f;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.55f, 0.95f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(0.7f, 1.6f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.05f, 0.13f);
            main.maxParticles = 64;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.startColor = new ParticleSystem.MinMaxGradient(ThemeColorWithAlpha(1f));
            main.gravityModifier = 0.15f;

            var emission = ps.emission;
            emission.enabled = true;
            emission.rateOverTime = 0f;
            emission.SetBursts(new[] { new ParticleSystem.Burst(0f, 20) });

            var shape = ps.shape;
            shape.enabled = true;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = 0.35f;

            var velocity = ps.velocityOverLifetime;
            velocity.enabled = false;

            var colorOverLife = ps.colorOverLifetime;
            colorOverLife.enabled = true;
            Gradient grad = new Gradient();
            grad.SetKeys(
                new[]
                {
                    new GradientColorKey(Color.white, 0f),
                    new GradientColorKey(Color.white, 0.7f),
                    new GradientColorKey(Color.white, 1f)
                },
                new[]
                {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(1f, 0.25f),
                    new GradientAlphaKey(0.85f, 0.7f),
                    new GradientAlphaKey(0f, 1f)
                });
            colorOverLife.color = new ParticleSystem.MinMaxGradient(grad);

            var sizeOverLife = ps.sizeOverLifetime;
            sizeOverLife.enabled = true;
            AnimationCurve sizeCurve = new AnimationCurve(
                new Keyframe(0f, 0.4f),
                new Keyframe(0.45f, 1.15f),
                new Keyframe(1f, 0.3f));
            sizeOverLife.size = new ParticleSystem.MinMaxCurve(1f, sizeCurve);
            // Stays stopped until the first interactive burst; never Play() in Edit Mode.
        }

        private Color ThemeColorWithAlpha(float alpha)
        {
            IpPreset preset = IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)];
            Color c = preset.moteColor;
            return new Color(c.r, c.g, c.b, alpha);
        }

        private void BurstIpSparkles(int count)
        {
            if (!enableSparkleBursts || _ipSparkleBurst == null) return;
            if (frontIpAnchor != null)
            {
                _ipSparkleBurst.transform.position = frontIpAnchor.position + Vector3.up * 1.1f;
            }
            _ipSparkleBurst.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = _ipSparkleBurst.main;
            main.startColor = new ParticleSystem.MinMaxGradient(ThemeColorWithAlpha(1f));
            var emission = _ipSparkleBurst.emission;
            emission.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)Mathf.Clamp(count, 8, 32)) });
            if (Application.isPlaying) _ipSparkleBurst.Play(true);
        }

        private void EnsureGlowHalo()
        {
            if (frontIpAnchor == null) return;
            Transform existing = frontIpAnchor.Find("GlowHalo");
            GameObject go = null;
            if (existing == null)
            {
                go = GameObject.CreatePrimitive(PrimitiveType.Quad);
                go.name = "GlowHalo";
                go.transform.SetParent(frontIpAnchor, false);
                go.transform.localPosition = new Vector3(0f, 0.06f, 0.28f);
                go.transform.localRotation = Quaternion.identity;
                go.transform.localScale = new Vector3(0.62f, 0.16f, 1f);
                go.layer = _frontLayer;
                Collider col = go.GetComponent<Collider>();
                if (col != null) DestroyImmediateSafe(col);
            }
            else
            {
                go = existing.gameObject;
            }
            MeshRenderer mr = go.GetComponent<MeshRenderer>();
            _glowHaloRenderer = mr;
            if (mr != null)
            {
                mr.shadowCastingMode = ShadowCastingMode.Off;
                mr.receiveShadows = false;
                if (_runtimeHaloMaterial != null) mr.sharedMaterial = _runtimeHaloMaterial;
            }
        }

        private void CacheOrBuildFrontIpSlots(bool forceRebuild)
        {
            if (frontIpAnchor == null)
            {
                return;
            }

            EnsureAssetArraysSized();
            float targetHeight = ComputeForegroundIpTargetHeight();

            for (int i = 0; i < IpCount; i++)
            {
                string slotName = $"IPSlot_{IpPresets[i].id}";
                Transform existingSlot = frontIpAnchor.Find(slotName);

                if (forceRebuild && existingSlot != null)
                {
                    DestroyImmediateSafe(existingSlot.gameObject);
                    existingSlot = null;
                }

                if (existingSlot != null)
                {
                    _ipSlotRoots[i] = existingSlot;
                    _ipModelPivots[i] = existingSlot.Find("ModelPivot");
                    SetLayerRecursively(existingSlot.gameObject, _frontLayer);
                    continue;
                }

                GameObject slotGo = new GameObject(slotName);
                slotGo.transform.SetParent(frontIpAnchor, false);
                slotGo.transform.localPosition = Vector3.zero;
                slotGo.transform.localRotation = Quaternion.identity;
                slotGo.transform.localScale = Vector3.one;

                GameObject pivotGo = new GameObject("ModelPivot");
                pivotGo.transform.SetParent(slotGo.transform, false);
                pivotGo.transform.localPosition = Vector3.zero;
                pivotGo.transform.localRotation = Quaternion.identity;
                pivotGo.transform.localScale = Vector3.one;

                GameObject prefab = ipModelPrefabs[i];
                if (prefab != null)
                {
                    GameObject instance = Instantiate(prefab, pivotGo.transform, false);
                    instance.name = $"{IpPresets[i].id}_Model";
                    instance.transform.localPosition = Vector3.zero;
                    instance.transform.localRotation = Quaternion.identity;
                    instance.transform.localScale = Vector3.one;

                    // Phase 4B: stop baked-in GLB root animation (e.g. MayWind_Ctrl x/rotation tracks)
                    // from fighting the rig for position/rotation. Rig drives all IP motion itself.
                    DisableEmbeddedModelAnimation(instance);

                    NormalizeModelToPivotBottom(instance, pivotGo.transform, targetHeight);
                }
                else
                {
                    Debug.LogWarning($"[SandwichBoothRig] IP prefab slot [{i}] ({IpPresets[i].id}) is not assigned. Run 'QingdaoDoorHouse -> Create Sandwich AR Demo Scene' after importing Assets/Models/IP_Characters/*.glb.");
                }

                SetLayerRecursively(slotGo, _frontLayer);
                _ipSlotRoots[i] = slotGo.transform;
                _ipModelPivots[i] = pivotGo.transform;
            }

            UpdateVisibleIpSlot();
        }

        private static void DisableEmbeddedModelAnimation(GameObject modelInstance)
        {
            if (modelInstance == null)
            {
                return;
            }

            Animation[] legacyAnims = modelInstance.GetComponentsInChildren<Animation>(true);
            for (int i = 0; i < legacyAnims.Length; i++)
            {
                Animation anim = legacyAnims[i];
                if (anim == null)
                {
                    continue;
                }
                anim.playAutomatically = false;
                anim.Stop();
                anim.enabled = false;
            }

            Animator[] animators = modelInstance.GetComponentsInChildren<Animator>(true);
            for (int i = 0; i < animators.Length; i++)
            {
                if (animators[i] != null)
                {
                    animators[i].enabled = false;
                }
            }
        }

        /// <summary>
        /// Computes combined Renderer bounds across all meshes/skinned meshes in a .glb instance,
        /// uniformly scales it to targetHeight, and aligns its bottom-center cleanly to the pivot origin.
        /// </summary>
        private static void NormalizeModelToPivotBottom(GameObject modelInstance, Transform pivot, float targetHeight)
        {
            if (modelInstance == null || pivot == null)
            {
                return;
            }

            // Ensure active during bounds calculation
            bool wasActive = modelInstance.activeSelf;
            modelInstance.SetActive(true);

            // Reset pivot temporarily to world identity so bounds are purely in model local space
            Vector3 savedPivotPos = pivot.position;
            Quaternion savedPivotRot = pivot.rotation;
            Vector3 savedPivotScale = pivot.localScale;
            Transform savedParent = pivot.parent;

            pivot.SetParent(null, false);
            pivot.position = Vector3.zero;
            pivot.rotation = Quaternion.identity;
            pivot.localScale = Vector3.one;

            Renderer[] renderers = modelInstance.GetComponentsInChildren<Renderer>(true);
            bool hasBounds = false;
            Bounds combined = new Bounds(Vector3.zero, Vector3.zero);

            for (int i = 0; i < renderers.Length; i++)
            {
                Renderer r = renderers[i];
                if (r == null)
                {
                    continue;
                }
                if (!hasBounds)
                {
                    combined = r.bounds;
                    hasBounds = true;
                }
                else
                {
                    combined.Encapsulate(r.bounds);
                }
            }

            if (hasBounds)
            {
                float rawHeight = combined.size.y;
                if (rawHeight < 0.0001f)
                {
                    rawHeight = Mathf.Max(combined.size.x, combined.size.z, 1f);
                }

                float scaleFactor = Mathf.Clamp(targetHeight / rawHeight, 0.001f, 500f);
                modelInstance.transform.localScale = Vector3.one * scaleFactor;

                Vector3 bottomCenterOffset = new Vector3(
                    combined.center.x,
                    combined.min.y,
                    combined.center.z);
                modelInstance.transform.localPosition = -bottomCenterOffset * scaleFactor;
            }

            // Restore pivot hierarchy
            pivot.SetParent(savedParent, false);
            pivot.localPosition = Vector3.zero;
            pivot.localRotation = Quaternion.identity;
            pivot.localScale = savedPivotScale;
            if (savedParent == null)
            {
                pivot.position = savedPivotPos;
                pivot.rotation = savedPivotRot;
            }

            modelInstance.SetActive(wasActive);
        }

        private float ComputeForegroundIpTargetHeight()
        {
            float dist = Mathf.Abs(FrontIpZ - CameraZ);
            float viewHeight = 2f * dist * Mathf.Tan(CameraFov * 0.5f * Mathf.Deg2Rad);
            return viewHeight * Mathf.Clamp(ipViewportHeightRatio, 0.30f, 0.65f);
        }

        private void InitializeRuntimeMaterials()
        {
            _blackFallbackTex = new Texture2D(2, 2, TextureFormat.RGBA32, false)
            {
                name = "Sandwich_BlackFallback"
            };
            Color32[] pixels = new Color32[4];
            for (int i = 0; i < pixels.Length; i++)
            {
                pixels[i] = new Color32(18, 28, 42, 255);
            }
            _blackFallbackTex.SetPixels32(pixels);
            _blackFallbackTex.Apply(false, true);

            // 1) Person Cutout runtime clone (so hotkey tweaks don't dirty M_PersonCutout.mat)
            if (personCutoutMaterial != null)
            {
                _runtimeCutoutMaterial = new Material(personCutoutMaterial)
                {
                    name = "M_PersonCutout_Runtime"
                };
                _ownsCutoutMaterial = true;
            }
            else
            {
                Shader cutoutShader = Shader.Find(CutoutShaderName);
                if (cutoutShader != null)
                {
                    _runtimeCutoutMaterial = new Material(cutoutShader)
                    {
                        name = "M_PersonCutout_Runtime"
                    };
                    _ownsCutoutMaterial = true;
                }
                else
                {
                    Debug.LogError($"[SandwichBoothRig] Shader '{CutoutShaderName}' not found!");
                }
            }

            if (personCutoutRenderer != null && _runtimeCutoutMaterial != null)
            {
                personCutoutRenderer.sharedMaterial = _runtimeCutoutMaterial;
            }

            // 2) Backdrop runtime Unlit material
            if (backdropMaterial != null)
            {
                _runtimeBackdropMaterial = new Material(backdropMaterial)
                {
                    name = "M_Backdrop_Runtime"
                };
                _ownsBackdropMaterial = true;
            }
            else
            {
                Shader unlitShader = Shader.Find("Universal Render Pipeline/Unlit");
                if (unlitShader == null) unlitShader = Shader.Find("Unlit/Texture");
                if (unlitShader != null)
                {
                    _runtimeBackdropMaterial = new Material(unlitShader)
                    {
                        name = "M_Backdrop_Runtime"
                    };
                    _ownsBackdropMaterial = true;
                }
            }

            if (backdropRenderer != null && _runtimeBackdropMaterial != null)
            {
                backdropRenderer.sharedMaterial = _runtimeBackdropMaterial;
            }

            // 3) Soft radial glow particle material for background atmospheric motes
            _moteGlowTex = CreateSoftGlowTexture(64);
            if (ambientMotesMaterial != null)
            {
                _runtimeMoteMaterial = new Material(ambientMotesMaterial)
                {
                    name = "M_AmbientMotes_Runtime"
                };
                _ownsMoteMaterial = true;
            }
            else
            {
                Shader particleShader = Shader.Find("Universal Render Pipeline/Particles/Unlit");
                if (particleShader == null) particleShader = Shader.Find("Particles/Standard Unlit");
                if (particleShader == null) particleShader = Shader.Find("Universal Render Pipeline/Unlit");
                if (particleShader != null)
                {
                    _runtimeMoteMaterial = new Material(particleShader)
                    {
                        name = "M_AmbientMotes_Runtime"
                    };
                    ConfigureAdditiveParticleMaterial(_runtimeMoteMaterial);
                    _ownsMoteMaterial = true;
                }
            }

            if (_runtimeMoteMaterial != null)
            {
                _runtimeMoteMaterial.SetTexture(PropBaseMap, _moteGlowTex);
                _runtimeMoteMaterial.SetTexture(PropMainTex, _moteGlowTex);
                if (ambientMotesParticles != null)
                {
                    ParticleSystemRenderer psr = ambientMotesParticles.GetComponent<ParticleSystemRenderer>();
                    if (psr != null)
                    {
                        psr.sharedMaterial = _runtimeMoteMaterial;
                    }
                }
            }

            // 4) Sparkle burst material: same additive soft-glow family as the ambient motes.
            if (_runtimeSparkleMaterial == null)
            {
                if (_runtimeMoteMaterial != null)
                {
                    _runtimeSparkleMaterial = new Material(_runtimeMoteMaterial) { name = "M_IpSparkle_Runtime" };
                }
                else
                {
                    Shader sparkleShader = Shader.Find("Universal Render Pipeline/Particles/Unlit");
                    if (sparkleShader == null) sparkleShader = Shader.Find("Particles/Standard Unlit");
                    if (sparkleShader == null) sparkleShader = Shader.Find("Universal Render Pipeline/Unlit");
                    if (sparkleShader != null)
                    {
                        _runtimeSparkleMaterial = new Material(sparkleShader) { name = "M_IpSparkle_Runtime" };
                        ConfigureAdditiveParticleMaterial(_runtimeSparkleMaterial);
                    }
                }
                if (_runtimeSparkleMaterial != null)
                {
                    _ownsSparkleMaterial = true;
                    _runtimeSparkleMaterial.SetTexture(PropBaseMap, _moteGlowTex);
                    _runtimeSparkleMaterial.SetTexture(PropMainTex, _moteGlowTex);
                }
            }

            // 5) Glow halo material: additive soft glow quad under the active IP.
            if (_runtimeHaloMaterial == null)
            {
                if (_runtimeSparkleMaterial != null)
                {
                    _runtimeHaloMaterial = new Material(_runtimeSparkleMaterial) { name = "M_GlowHalo_Runtime" };
                }
                else
                {
                    Shader haloShader = Shader.Find("Universal Render Pipeline/Unlit");
                    if (haloShader == null) haloShader = Shader.Find("Unlit/Texture");
                    if (haloShader != null)
                    {
                        _runtimeHaloMaterial = new Material(haloShader) { name = "M_GlowHalo_Runtime" };
                        ConfigureAdditiveParticleMaterial(_runtimeHaloMaterial);
                    }
                }
                if (_runtimeHaloMaterial != null)
                {
                    _ownsHaloMaterial = true;
                    _runtimeHaloMaterial.SetTexture(PropBaseMap, _moteGlowTex);
                    _runtimeHaloMaterial.SetTexture(PropMainTex, _moteGlowTex);
                    _runtimeHaloMaterial.SetColor(PropBaseColor, ThemeColorWithAlpha(0.30f));
                    _runtimeHaloMaterial.SetColor(PropLegacyColor, ThemeColorWithAlpha(0.30f));
                }
            }

            if (_ipSparkleBurst != null && _runtimeSparkleMaterial != null)
            {
                ParticleSystemRenderer spsr = _ipSparkleBurst.GetComponent<ParticleSystemRenderer>();
                if (spsr != null) spsr.sharedMaterial = _runtimeSparkleMaterial;
            }

            // 6) Phase 4 live-reality fullscreen material (reuses the backdrop quad, live texture fed per-frame).
            if (_runtimeLiveBackdropMaterial == null)
            {
                if (_runtimeBackdropMaterial != null)
                {
                    _runtimeLiveBackdropMaterial = new Material(_runtimeBackdropMaterial) { name = "M_LiveBackdrop_Runtime" };
                }
                else
                {
                    Shader liveShader = Shader.Find("Universal Render Pipeline/Unlit");
                    if (liveShader == null) liveShader = Shader.Find("Unlit/Texture");
                    if (liveShader != null)
                    {
                        _runtimeLiveBackdropMaterial = new Material(liveShader) { name = "M_LiveBackdrop_Runtime" };
                    }
                }
                if (_runtimeLiveBackdropMaterial != null)
                {
                    _ownsLiveBackdropMaterial = true;
                }
            }

            // 7) Phase 4C photo-FX materials (per-IP additive aura disc + particle sprite).
            // Root cause of the magenta squares / grey bar: EnsurePhotoEffectRig ran before
            // these materials existed and nothing ever bound them to the particle renderers
            // or disc renderers afterwards. EnsurePhotoFxMaterials + RebindPhotoFxMaterials
            // at the end of this method fix the binding regardless of construction order.
            EnsurePhotoFxMaterials();

            if (_glowHaloRenderer != null && _runtimeHaloMaterial != null)
            {
                _glowHaloRenderer.sharedMaterial = _runtimeHaloMaterial;
            }

            RebindPhotoFxMaterials();
        }

        /// <summary>True when a material is missing or fell back to Unity's magenta error shader.</summary>
        private static bool IsBadFxMaterial(Material mat)
        {
            if (mat == null) return true;
            Shader sh = mat.shader;
            if (sh == null) return true;
            string n = sh.name;
            return n == "Standard" || n.IndexOf("InternalErrorShader", StringComparison.Ordinal) >= 0;
        }

        /// <summary>
        /// Creates (once) the per-IP additive transparent materials used by the photo-FX
        /// aura discs and particle systems, with procedurally generated soft textures
        /// (feathered edges — never a hard rectangle, never a square particle).
        /// </summary>
        private void EnsurePhotoFxMaterials()
        {
            for (int i = 0; i < IpCount; i++)
            {
                if (_fxAuraTextures[i] == null) _fxAuraTextures[i] = CreateFxAuraTexture(i, 256);
                if (_fxParticleTextures[i] == null) _fxParticleTextures[i] = CreateFxParticleTexture(i, 128);

                Color c1, c2;
                GetFxColors(i, out c1, out c2);
                Color mix = Color.Lerp(c1, c2, 0.5f);

                if (IsBadFxMaterial(_runtimeFxDiscMaterials[i]))
                {
                    if (_runtimeFxDiscMaterials[i] != null) Destroy(_runtimeFxDiscMaterials[i]);
                    _runtimeFxDiscMaterials[i] = CreateAdditiveTransparentMaterial(
                        "M_PhotoFxDisc_" + IpPresets[i].id + "_Runtime",
                        _fxAuraTextures[i],
                        new Color(mix.r, mix.g, mix.b, 0.55f));
                }
                if (IsBadFxMaterial(_runtimeFxParticleMaterials[i]))
                {
                    if (_runtimeFxParticleMaterials[i] != null) Destroy(_runtimeFxParticleMaterials[i]);
                    _runtimeFxParticleMaterials[i] = CreateAdditiveTransparentMaterial(
                        "M_PhotoFxParticles_" + IpPresets[i].id + "_Runtime",
                        _fxParticleTextures[i],
                        Color.white);
                }
            }
        }

        /// <summary>
        /// Force-binds the valid per-IP materials back to every photo-FX particle system,
        /// aura disc, the IP sparkle burst and the glow halo. Called at the end of
        /// InitializeRuntimeMaterials and again before each trigger as a safety net,
        /// so construction order can never leave a renderer on the default magenta material.
        /// </summary>
        private void RebindPhotoFxMaterials()
        {
            EnsurePhotoFxMaterials();
            for (int i = 0; i < IpCount; i++)
            {
                if (_photoFxSystems[i] != null && !IsBadFxMaterial(_runtimeFxParticleMaterials[i]))
                {
                    ParticleSystemRenderer psr = _photoFxSystems[i].GetComponent<ParticleSystemRenderer>();
                    if (psr == null) psr = _photoFxSystems[i].gameObject.AddComponent<ParticleSystemRenderer>();
                    if (psr.sharedMaterial != _runtimeFxParticleMaterials[i])
                    {
                        psr.sharedMaterial = _runtimeFxParticleMaterials[i];
                    }
                }
                if (_photoFxDiscs[i] != null && !IsBadFxMaterial(_runtimeFxDiscMaterials[i]))
                {
                    if (_photoFxDiscs[i].sharedMaterial != _runtimeFxDiscMaterials[i])
                    {
                        _photoFxDiscs[i].sharedMaterial = _runtimeFxDiscMaterials[i];
                    }
                }
            }
            if (_ipSparkleBurst != null && !IsBadFxMaterial(_runtimeSparkleMaterial))
            {
                ParticleSystemRenderer spsr = _ipSparkleBurst.GetComponent<ParticleSystemRenderer>();
                if (spsr != null && spsr.sharedMaterial != _runtimeSparkleMaterial)
                {
                    spsr.sharedMaterial = _runtimeSparkleMaterial;
                }
            }
            if (_glowHaloRenderer != null && !IsBadFxMaterial(_runtimeHaloMaterial))
            {
                if (_glowHaloRenderer.sharedMaterial != _runtimeHaloMaterial)
                {
                    _glowHaloRenderer.sharedMaterial = _runtimeHaloMaterial;
                }
            }
        }

        /// <summary>
        /// Unified URP-safe additive transparent material factory. Tries the URP particle
        /// shader first, then URP Unlit, then Sprites/Default. Never uses `??` on
        /// UnityEngine.Object: Shader.Find results are checked with `== null` because
        /// Unity's overloaded == means a destroyed/missing shader compares equal to null
        /// in ways the C# null-coalescing operator cannot see correctly.
        /// </summary>
        private static Material CreateAdditiveTransparentMaterial(string matName, Texture2D tex, Color tint)
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Particles/Unlit");
            if (shader == null) shader = Shader.Find("Universal Render Pipeline/Unlit");
            if (shader == null) shader = Shader.Find("Sprites/Default");
            if (shader == null)
            {
                Debug.LogError("[SandwichBoothRig] No additive transparent shader found for " + matName);
                return null;
            }
            Material mat = new Material(shader) { name = matName };
            ConfigureAdditiveParticleMaterial(mat);
            mat.SetFloat("_Surface", 1f);
            mat.SetFloat("_Blend", 2f);
            mat.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            mat.SetFloat("_DstBlend", (float)BlendMode.One);
            mat.SetFloat("_ZWrite", 0f);
            mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            mat.EnableKeyword("_ALPHAPREMULTIPLY_ON");
            if (mat.HasProperty("_BLENDMODE_ADD")) mat.SetFloat("_BlendMode", 2f);
            mat.renderQueue = 3000;
            if (tex != null)
            {
                mat.SetTexture(PropBaseMap, tex);
                mat.SetTexture(PropMainTex, tex);
            }
            mat.SetColor(PropBaseColor, tint);
            mat.SetColor(PropLegacyColor, tint);
            return mat;
        }

        /// <summary>
        /// 256x256 feathered aura texture per IP. Alpha is 0 at every edge/corner so the
        /// quad silhouette can never show as a hard rectangle:
        /// 0 玄清 double immortal rings, 1 麦芽 warm amber glow disc,
        /// 2 阿白 expanding ripple rings, 3 五月的风 sunset sun disc + ring.
        /// </summary>
        private static Texture2D CreateFxAuraTexture(int ipIndex, int size)
        {
            Texture2D tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = "Sandwich_FxAura_" + ipIndex,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            Color32[] cols = new Color32[size * size];
            float half = (size - 1) * 0.5f;
            for (int y = 0; y < size; y++)
            {
                float dy = (y - half) / half;
                for (int x = 0; x < size; x++)
                {
                    float dx = (x - half) / half;
                    float r = Mathf.Sqrt(dx * dx + dy * dy);
                    float a = 0f;
                    if (r < 1f)
                    {
                        float falloff = (1f - r) * (1f - r);
                        switch (ipIndex)
                        {
                            case 0: // double ring halo
                                a = Mathf.Exp(-Mathf.Pow((r - 0.62f) / 0.09f, 2f))
                                    + 0.65f * Mathf.Exp(-Mathf.Pow((r - 0.36f) / 0.06f, 2f))
                                    + 0.20f * falloff;
                                break;
                            case 1: // warm amber glow disc
                                a = Mathf.Pow(falloff, 1.4f) * 0.9f + 0.25f * Mathf.Exp(-Mathf.Pow(r / 0.35f, 2f));
                                break;
                            case 2: // ripple rings fading outward
                                a = (0.5f + 0.5f * Mathf.Sin(r * 34f)) * Mathf.Exp(-r * 2.6f) * 0.9f
                                    + 0.18f * falloff;
                                break;
                            default: // sunset sun disc + halo ring
                                a = Mathf.Exp(-Mathf.Pow(r / 0.34f, 2f)) * 0.85f
                                    + 0.7f * Mathf.Exp(-Mathf.Pow((r - 0.58f) / 0.10f, 2f))
                                    + 0.15f * falloff;
                                break;
                        }
                    }
                    a = Mathf.Clamp01(a) * Mathf.Clamp01((1f - r) * 3f);
                    cols[y * size + x] = new Color32(255, 255, 255, (byte)Mathf.RoundToInt(a * 255f));
                }
            }
            tex.SetPixels32(cols);
            tex.Apply(false, true);
            return tex;
        }

        /// <summary>
        /// Particle sprite per IP. 麦芽师傅 gets a hollow highlighted foam bubble ring;
        /// everyone else gets a soft 4-point star glow. Alpha reaches 0 well inside the
        /// quad corners (radial falloff), so particles can never render as squares.
        /// </summary>
        private static Texture2D CreateFxParticleTexture(int ipIndex, int size)
        {
            Texture2D tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = "Sandwich_FxParticle_" + ipIndex,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            Color32[] cols = new Color32[size * size];
            float half = (size - 1) * 0.5f;
            for (int y = 0; y < size; y++)
            {
                float dy = (y - half) / half;
                for (int x = 0; x < size; x++)
                {
                    float dx = (x - half) / half;
                    float r = Mathf.Sqrt(dx * dx + dy * dy);
                    float a = 0f;
                    if (r < 1f)
                    {
                        if (ipIndex == 1)
                        {
                            // Hollow bubble: bright rim ring + small specular highlight.
                            float rim = Mathf.Exp(-Mathf.Pow((r - 0.72f) / 0.13f, 2f));
                            float hx = dx + 0.30f, hy = dy - 0.34f;
                            float hl = Mathf.Exp(-(hx * hx + hy * hy) / 0.03f);
                            a = rim * 0.95f + hl * 0.8f + 0.10f * Mathf.Exp(-r * r * 3f);
                        }
                        else
                        {
                            // Soft star: gaussian core + 4-point cross spikes.
                            float theta = Mathf.Atan2(dy, dx);
                            float spike = Mathf.Pow(Mathf.Abs(Mathf.Cos(2f * theta)), 6f) * Mathf.Exp(-r * 3.2f);
                            a = Mathf.Exp(-r * r * 7f) + spike * 0.85f;
                        }
                    }
                    a = Mathf.Clamp01(a) * Mathf.Clamp01((1f - r) * 2.5f);
                    cols[y * size + x] = new Color32(255, 255, 255, (byte)Mathf.RoundToInt(a * 255f));
                }
            }
            tex.SetPixels32(cols);
            tex.Apply(false, true);
            return tex;
        }

        public static void ConfigureAdditiveParticleMaterial(Material mat)
        {
            if (mat == null) return;
            // URP Particles/Unlit transparent additive properties
            mat.SetFloat("_Surface", 1f); // Transparent
            mat.SetFloat("_Blend", 2f);   // Additive
            mat.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            mat.SetFloat("_DstBlend", (float)BlendMode.One);
            mat.SetFloat("_ZWrite", 0f);
            mat.SetColor(PropBaseColor, Color.white);
            mat.SetColor(PropLegacyColor, Color.white);
            mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            mat.renderQueue = (int)RenderQueue.Transparent;
        }

        private static Texture2D CreateSoftGlowTexture(int size)
        {
            Texture2D tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = "Sandwich_SoftMoteGlow",
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            Color32[] cols = new Color32[size * size];
            float half = (size - 1) * 0.5f;
            for (int y = 0; y < size; y++)
            {
                float dy = (y - half) / half;
                for (int x = 0; x < size; x++)
                {
                    float dx = (x - half) / half;
                    float r = Mathf.Sqrt(dx * dx + dy * dy);
                    float a = Mathf.Clamp01(1f - r);
                    a = a * a * (3f - 2f * a); // smooth falloff
                    a = Mathf.Pow(a, 1.5f);
                    cols[y * size + x] = new Color32(255, 255, 255, (byte)Mathf.RoundToInt(a * 255f));
                }
            }
            tex.SetPixels32(cols);
            tex.Apply(false, true);
            return tex;
        }

        public void SelectIp(int index, bool syncBackground = true, bool showToast = true)
        {
            int cycle = Mathf.Max(1, ActiveIpCycleCount);
            activeIpIndex = ((index % cycle) + cycle) % cycle;
            if (syncBackground)
            {
                activeBackgroundIndex = IpPresets[activeIpIndex].defaultBgIndex;
            }

            UpdateVisibleIpSlot();
            ApplyIpLightingAndBackdrop(activeIpIndex, activeBackgroundIndex);
            _smoothedLookYaw = 0f;
            _smoothedLookPitch = 0f;
            _bubbleEndTime = -100f;
            _bubbleText = "";
            ApplyAdjustmentScales();
            TriggerEntrancePop();

            if (showToast)
            {
                IpPreset p = IpPresets[activeIpIndex];
                ShowToast($"已切换：{p.displayName}（{p.sceneLabel}）· {p.greetingLine}");
            }
        }

        public void CycleBackground(bool showToast = true)
        {
            activeBackgroundIndex = (activeBackgroundIndex + 1) % BackgroundCount;
            ApplyBackdropTexture(activeBackgroundIndex);
            if (showToast)
            {
                string label = activeBackgroundIndex < BackgroundLabels.Length
                    ? BackgroundLabels[activeBackgroundIndex]
                    : $"背景 #{activeBackgroundIndex + 1}";
                ShowToast($"背景图已切换：{label}");
            }
        }

        private void UpdateVisibleIpSlot()
        {
            for (int i = 0; i < IpCount; i++)
            {
                if (_ipSlotRoots[i] != null)
                {
                    _ipSlotRoots[i].gameObject.SetActive(i == activeIpIndex);
                }
            }
        }

        private void ApplyIpLightingAndBackdrop(int ipIdx, int bgIdx)
        {
            IpPreset preset = IpPresets[Mathf.Clamp(ipIdx, 0, IpCount - 1)];

            // Convert Three.js light position vector (x, y, z where +z faces camera) to Unity directional light forward
            // Unity camera is at -Z looking +Z, so light source in front is at (x, y, -z) shining toward (-x, -y, z).
            if (keyLight != null)
            {
                Vector3 keyDir = new Vector3(-preset.keyFromDirThreeJs.x, -preset.keyFromDirThreeJs.y, preset.keyFromDirThreeJs.z);
                if (keyDir.sqrMagnitude > 0.001f)
                {
                    keyLight.transform.rotation = Quaternion.LookRotation(keyDir.normalized, Vector3.up);
                }
                keyLight.color = preset.keyColor;
                keyLight.intensity = preset.keyIntensity;
            }

            if (fillLight != null)
            {
                // Opposite soft fill from camera front-side
                Vector3 fillDir = new Vector3(preset.keyFromDirThreeJs.x * 0.8f, -0.35f, 0.75f);
                fillLight.transform.rotation = Quaternion.LookRotation(fillDir.normalized, Vector3.up);
                fillLight.color = preset.fillColor;
                fillLight.intensity = preset.fillIntensity;
            }

            if (rimLight != null)
            {
                Vector3 rimDir = new Vector3(-preset.rimFromDirThreeJs.x, -preset.rimFromDirThreeJs.y, preset.rimFromDirThreeJs.z);
                if (rimDir.sqrMagnitude > 0.001f)
                {
                    rimLight.transform.rotation = Quaternion.LookRotation(rimDir.normalized, Vector3.up);
                }
                rimLight.color = preset.rimColor;
                rimLight.intensity = preset.rimIntensity;
            }

            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = preset.ambientColor * 0.62f;

            warmTint = Color.Lerp(preset.warmTone, preset.keyColor, 0.25f);

            // Sync subtle background light-dust particle tint
            if (ambientMotesParticles != null)
            {
                var main = ambientMotesParticles.main;
                Color cLow = new Color(preset.moteColor.r, preset.moteColor.g, preset.moteColor.b, 0.20f);
                Color cHigh = new Color(
                    Mathf.Lerp(preset.moteColor.r, 1f, 0.35f),
                    Mathf.Lerp(preset.moteColor.g, 1f, 0.35f),
                    Mathf.Lerp(preset.moteColor.b, 1f, 0.35f),
                    0.42f);
                main.startColor = new ParticleSystem.MinMaxGradient(cLow, cHigh);
            }

            ApplyBackdropTexture(bgIdx);
        }

        private void ApplyBackdropTexture(int bgIdx)
        {
            // Phase 4 live-reality mode: Layer 8 shows the live camera, never the painted backdrop PNG.
            if (liveCameraRealityMode)
            {
                return;
            }

            Material mat = _runtimeBackdropMaterial != null ? _runtimeBackdropMaterial : backdropMaterial;
            if (mat == null)
            {
                return;
            }

            Texture2D tex = GetBackgroundTexture(bgIdx);
            if (tex != null)
            {
                mat.SetTexture(PropBaseMap, tex);
                mat.SetTexture(PropMainTex, tex);
                mat.SetColor(PropBaseColor, Color.white);
                mat.SetColor(PropLegacyColor, Color.white);
            }
            else
            {
                mat.SetTexture(PropBaseMap, _blackFallbackTex);
                mat.SetTexture(PropMainTex, _blackFallbackTex);
                mat.SetColor(PropBaseColor, backdropFallbackColor);
                mat.SetColor(PropLegacyColor, backdropFallbackColor);
            }
        }

        private Texture2D GetBackgroundTexture(int bgIdx)
        {
            if (backgroundTextures == null || backgroundTextures.Length == 0)
            {
                return null;
            }
            int idx = Mathf.Clamp(bgIdx, 0, backgroundTextures.Length - 1);
            if (backgroundTextures[idx] != null)
            {
                return backgroundTextures[idx];
            }
            for (int i = 0; i < backgroundTextures.Length; i++)
            {
                if (backgroundTextures[i] != null)
                {
                    return backgroundTextures[i];
                }
            }
            return null;
        }

        /// <summary>
        /// Scales BackdropQuad to Cover-Fit the BackCamera viewport without stretching any PNG aspect ratio.
        /// </summary>
        private void UpdateBackdropQuadTransform()
        {
            if (backCamera == null || backdropRenderer == null)
            {
                return;
            }

            float dist = Mathf.Abs(BackdropZ - backCamera.transform.localPosition.z);
            float viewH = 2f * dist * Mathf.Tan(backCamera.fieldOfView * 0.5f * Mathf.Deg2Rad);
            float screenAspect = Mathf.Max(0.25f, backCamera.aspect);
            float viewW = viewH * screenAspect;

            float quadW = viewW;
            float quadH = viewH;

            Texture2D bgTex = null;
            if (!liveCameraRealityMode)
            {
                bgTex = GetBackgroundTexture(activeBackgroundIndex);
            }
            else if (cameraInput != null && cameraInput.CurrentTexture != null)
            {
                // Cover-Fit against the live camera aspect (mirrored via negative X scale below).
                Texture liveTex = cameraInput.CurrentTexture;
                if (liveTex.width > 16 && liveTex.height > 16)
                {
                    float texAspect = (float)liveTex.width / liveTex.height;
                    if (texAspect > screenAspect)
                    {
                        quadH = viewH * 1.01f;
                        quadW = quadH * texAspect;
                    }
                    else
                    {
                        quadW = viewW * 1.01f;
                        quadH = quadW / texAspect;
                    }
                }
            }
            if (bgTex != null && bgTex.width > 16 && bgTex.height > 16)
            {
                float texAspect = (float)bgTex.width / bgTex.height;
                if (texAspect > screenAspect)
                {
                    // Image is wider than viewport: match height, crop left/right cleanly
                    quadH = viewH * 1.01f;
                    quadW = quadH * texAspect;
                }
                else
                {
                    // Image is taller than viewport (e.g. 16:10 on 16:9): match width, crop top/bottom cleanly
                    quadW = viewW * 1.01f;
                    quadH = quadW / texAspect;
                }
            }

            backdropRenderer.transform.localPosition = new Vector3(0f, 0f, BackdropZ);
            float mirrorSign = (liveCameraRealityMode && cameraInput != null && cameraInput.IsMirrored) ? -1f : 1f;
            backdropRenderer.transform.localScale = new Vector3(quadW * mirrorSign, quadH, 1f);
        }

        /// <summary>
        /// Landscape chest-up framing: anchors PersonCutoutQuad flush to bottom edge (y = -1)
        /// and offsets horizontally opposite the foreground 3D IP (default x = -0.18 when IP is on the right).
        /// </summary>
        private void UpdatePersonQuadTransform()
        {
            if (personCamera == null || personCutoutRenderer == null)
            {
                return;
            }

            float screenAspect = Mathf.Max(0.25f, personCamera.aspect);
            float quadHeight = 2.02f; // slight 1% overscan so bottom edge never leaks a seam
            float quadWidth = quadHeight * screenAspect;

            Texture camTex = cameraInput != null ? cameraInput.CurrentTexture : null;
            if (camTex != null && camTex.width > 16 && camTex.height > 16)
            {
                float texAspect = (float)camTex.width / camTex.height;
                if (texAspect >= screenAspect)
                {
                    quadHeight = 2.02f;
                    quadWidth = quadHeight * texAspect;
                }
                else
                {
                    // Keep chest-up scale filling full height without stretching
                    quadHeight = 2.02f;
                    quadWidth = quadHeight * texAspect;
                }
            }

            // Anchor bottom edge flush at y = -1.0 (chest-up portrait seated on bottom edge)
            float posY = -1.0f + quadHeight * 0.5f;
            float posX = ipOnRightSide ? -personHorizontalShift : personHorizontalShift;

            personCutoutRenderer.transform.localPosition = new Vector3(posX, posY, 2f);
            personCutoutRenderer.transform.localScale = new Vector3(quadWidth, quadHeight, 1f);
        }

        /// <summary>
        /// Positions FrontIPAnchor at lower-right (or lower-left via hotkey L) in front of the visitor,
        /// staying cleanly inside the viewport on any landscape resolution.
        /// </summary>
        private void UpdateFrontIpAnchorPlacement()
        {
            if (frontCamera == null || frontIpAnchor == null)
            {
                return;
            }

            // Phase 4: while flying / cradled on the palm, the palm state machine owns the anchor.
            if (_palmState != PalmRigState.Standing)
            {
                return;
            }

            float dist = Mathf.Abs(FrontIpZ - frontCamera.transform.localPosition.z);
            float halfH = dist * Mathf.Tan(frontCamera.fieldOfView * 0.5f * Mathf.Deg2Rad);
            float screenAspect = Mathf.Max(0.25f, frontCamera.aspect);
            float halfW = halfH * screenAspect;

            // Keep base slightly above compliance footer bar (~4.5% of frame height)
            float bottomY = -halfH + (2f * halfH * 0.035f);
            float sideSign = ipOnRightSide ? 1f : -1f;
            float posX = sideSign * halfW * Mathf.Clamp(ipHorizontalEdgeRatio, 0.35f, 0.78f);

            frontIpAnchor.localPosition = new Vector3(posX, bottomY, FrontIpZ);

            if (_palmState == PalmRigState.Standing)
            {
                _standingAnchorPos = frontIpAnchor.position;
                _hasStandingAnchorPos = true;
            }
        }

        private void UpdateLiveInteraction()
        {
            EnsureCameraSourceEventWired();
            // Phase 4 live-reality mode: portrait segmentation is OFF, IP faces the screen dead-on.
            bool present = !liveCameraRealityMode && segmenter != null && segmenter.HasPrimaryPerson;
            float latchedYaw = 0f;
            float latchedPitch = 0f;
            if (segmenter != null && present)
            {
                // Segmenter centroid: x 0 left -> 1 right (unmirrored camera space), y 0 bottom -> 1 top.
                float cx = segmenter.PrimaryPersonCentroid.x;
                float cy = segmenter.PrimaryPersonCentroid.y;
                if (mirrorX) cx = 1f - cx;
                float dx = Mathf.Clamp(cx - 0.5f, -0.5f, 0.5f);
                float dy = Mathf.Clamp(cy - 0.45f, -0.45f, 0.55f);
                // Unity +Y rotation turns the (-Z) front toward -X (screen-left).
                latchedYaw = -dx * 36f;
                latchedPitch = dy * 13f;
            }
            float dt = Mathf.Max(0.0001f, Time.deltaTime);
            float yawK = 1f - Mathf.Exp(-dt * 7f);
            float pitchK = 1f - Mathf.Exp(-dt * 6f);
            _smoothedLookYaw = Mathf.Clamp(Mathf.Lerp(_smoothedLookYaw, latchedYaw, yawK), -18f, 18f);
            _smoothedLookPitch = Mathf.Clamp(Mathf.Lerp(_smoothedLookPitch, latchedPitch, pitchK), -7f, 7f);
            _haloPulse = Mathf.Lerp(_haloPulse, 1f, 1f - Mathf.Exp(-dt * 3f));
            if (present && !_wasPrimaryPresent) TriggerEntrancePop();
            _wasPrimaryPresent = present;
            if (segmenter != null && present)
            {
                float motion = Mathf.Max(segmenter.PrimaryPersonMotionEnergy, segmenter.UpperBodyMotionEnergy);
                if (motion >= interactionMotionThreshold && Time.time - _lastInteractionTime >= interactionCooldownSeconds)
                    TriggerIpInteractiveReaction();
            }
            if (Time.time >= _nextIdleHopTime)
            {
                _idleHopStartTime = Time.time;
                _idleHopEndTime = Time.time + 0.65f;
                _nextIdleHopTime = Time.time + 4.5f;
            }
            UpdateGlowHalo();
        }

        private void UpdateGlowHalo()
        {
            if (_glowHaloRenderer == null) return;
            bool on = enableGlowHalo && (_ipSlotRoots[Mathf.Clamp(activeIpIndex,0,IpCount-1)] != null && _ipSlotRoots[Mathf.Clamp(activeIpIndex,0,IpCount-1)].gameObject.activeSelf);
            if (_glowHaloRenderer.gameObject.activeSelf != on) _glowHaloRenderer.gameObject.SetActive(on);
            if (!on) return;
            IpPreset preset = IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)];
            float breathe = 0.5f + 0.5f * Mathf.Sin(Time.time * 1.8f);
            float pulse = Mathf.Lerp(1f, _haloPulse, 0.65f);
            float alpha = Mathf.Clamp((0.16f + 0.10f * breathe) * pulse, 0.05f, 0.55f);
            Color c = new Color(preset.moteColor.r, preset.moteColor.g, preset.moteColor.b, alpha);
            if (_runtimeHaloMaterial != null)
            {
                _runtimeHaloMaterial.SetColor(PropBaseColor, c);
                _runtimeHaloMaterial.SetColor(PropLegacyColor, c);
            }
            float sc = 0.55f + 0.18f * breathe + 0.10f * (pulse - 1f);
            _glowHaloRenderer.transform.localScale = new Vector3(sc, sc * 0.26f, 1f);
        }

        private static float EaseOutBack(float t)
        {
            t = Mathf.Clamp01(t);
            float c1 = 1.70158f; float c3 = c1 + 1f; float u = t - 1f;
            return 1f + c3 * u * u * u + c1 * u * u;
        }
        private static float EaseOutCubic(float t)
        {
            t = Mathf.Clamp01(t); float u = 1f - t; return 1f - u * u * u;
        }

        /// <summary>
        /// Cartoon idle (squash & stretch breathing, bouncy bob, playful head tilt, periodic cute hop),
        /// real-time gaze/body tracking toward the visitor, entrance pop and interactive reaction.
        /// Hackflows .glb models face the camera (-Z) at local yaw 0, so NO +180deg base yaw is applied.
        /// </summary>
        private void AnimateActiveFrontIp()
        {
            if (activeIpIndex < 0 || activeIpIndex >= IpCount) return;
            Transform slot = _ipSlotRoots[activeIpIndex];
            Transform pivot = _ipModelPivots[activeIpIndex];
            if (slot == null) return;
            IpTransformAdjustment adj = GetAdjustment(activeIpIndex);
            float bobAmp = adj.idleBobAmplitude > 0.0001f ? adj.idleBobAmplitude : 0.032f;
            float t = Time.time;
            bool celebrating = Time.time < _celebrationEndTime;
            float breathePhase = t * 2.15f;
            float squash = Mathf.Sin(breathePhase);
            float bobY = Mathf.Sin(t * 1.9f) * bobAmp * 0.85f;
            float swayX = Mathf.Sin(t * 0.95f) * 0.015f;
            float swayYaw = Mathf.Sin(t * 1.15f) * 3.5f;
            float tiltZ = Mathf.Sin(t * 1.35f + 0.7f) * 2.6f;
            float scaleY = 1f + squash * 0.030f;
            float scaleXZ = 1f - squash * 0.018f;
            if (t < _idleHopEndTime)
            {
                float ht = Mathf.Clamp01((t - _idleHopStartTime) / Mathf.Max(0.01f, _idleHopEndTime - _idleHopStartTime));
                bobY += Mathf.Sin(ht * Mathf.PI) * bobAmp * 2.4f;
                tiltZ += Mathf.Sin(ht * Mathf.PI * 2f) * 5f;
                float hopSquash = 1f - Mathf.Sin(ht * Mathf.PI * 2f) * 0.05f;
                scaleY *= hopSquash;
                scaleXZ *= 1f / Mathf.Max(0.7f, hopSquash);
            }
            if (celebrating)
            {
                float ct = t - _celebrationStartTime;
                bobY = Mathf.Abs(Mathf.Sin(ct * 9f)) * bobAmp * 3.2f;
                swayX = Mathf.Sin(ct * 7f) * 0.04f;
                swayYaw = Mathf.Sin(ct * 8f) * 4f;
                tiltZ = Mathf.Sin(ct * 9.5f) * 5f;
                scaleY = 1f + Mathf.Sin(ct * 11f) * 0.045f;
                scaleXZ = 1f - Mathf.Sin(ct * 11f) * 0.028f;
            }
            if (t < _interactionEndTime)
            {
                float rt = Mathf.Clamp01((t - _interactionStartTime) / Mathf.Max(0.05f, _interactionEndTime - _interactionStartTime));
                bobY += Mathf.Abs(Mathf.Sin(rt * Mathf.PI * 2f)) * bobAmp * 4.2f;
                swayX += Mathf.Sin(rt * Mathf.PI * 4f) * 0.045f;
                swayYaw += Mathf.Sin(rt * Mathf.PI * 4f) * 4f;
                tiltZ += Mathf.Sin(rt * Mathf.PI * 4f) * 6f;
                float rs = Mathf.Sin(rt * Mathf.PI * 4f);
                scaleY *= 1f + rs * 0.06f;
                scaleXZ *= 1f - rs * 0.038f;
            }
            float entranceRot = 0f;
            if (t < _entranceEndTime)
            {
                float et = Mathf.Clamp01((t - _entranceStartTime) / Mathf.Max(0.01f, _entranceEndTime - _entranceStartTime));
                float popScale = Mathf.Lerp(0.35f, 1f, Mathf.Clamp01(EaseOutBack(et)));
                scaleY *= popScale; scaleXZ *= popScale;
                entranceRot = (1f - EaseOutCubic(et)) * 40f;
            }
            slot.localPosition = new Vector3(swayX + adj.localPosOffset.x, bobY + adj.localPosOffset.y, adj.localPosOffset.z);
            Transform rotTarget = pivot != null ? pivot : slot;
            float m = Mathf.Clamp(GetAdjustment(activeIpIndex).heightScaleMultiplier, 0.3f, 2.5f) * _palmScaleCurrent;
            if (pivot != null) pivot.localScale = new Vector3(m * scaleXZ, m * scaleY, m * scaleXZ);
            else slot.localScale = new Vector3(scaleXZ * _palmScaleCurrent, scaleY * _palmScaleCurrent, scaleXZ * _palmScaleCurrent);
            // Phase 4: 100% front-facing. Measured GLB facing (see DefaultFacingYawDegrees) + user fine-tune.
            // Inward bias removed (0): the IP presents to the screen/audience, never side-on to the visitor.
            float facingYaw = DefaultFacingYawDegrees[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)];
            float baseYaw = facingYaw + adj.yawOffsetDeg + _smoothedLookYaw;
            float leanZ = _smoothedLookYaw * 0.12f;
            // Abai photo-FX flavor: one joyful airborne loop right after the shutter effect fires.
            float fxSpin = 0f;
            if (_fxIpIndex == 2 && t < _fxStartTime + 0.85f && t >= _fxStartTime)
            {
                float st = Mathf.Clamp01((t - _fxStartTime) / 0.85f);
                fxSpin = (1f - EaseOutCubic(st)) * 360f;
            }
            rotTarget.localRotation = Quaternion.Euler(_smoothedLookPitch, baseYaw + swayYaw + entranceRot + fxSpin, tiltZ + leanZ);
        }

        private void UpdateShaderProperties()
        {
            // Phase 4 live-reality mode: no portrait cutout shader work at all.
            if (liveCameraRealityMode)
            {
                return;
            }

            Material mat = _runtimeCutoutMaterial != null ? _runtimeCutoutMaterial : personCutoutMaterial;
            if (mat == null)
            {
                return;
            }

            Texture camTex = (cameraInput != null && cameraInput.IsReady && cameraInput.CurrentTexture != null)
                ? cameraInput.CurrentTexture
                : _blackFallbackTex;
            Texture maskTex = (segmenter != null && segmenter.MaskTexture != null)
                ? (Texture)segmenter.MaskTexture
                : Texture2D.whiteTexture;

            bool effectiveFlipY = flipY ^ (cameraInput != null && cameraInput.IsVerticallyMirrored);

            mat.SetTexture(PropMainTex, camTex);
            mat.SetTexture(PropMaskTex, maskTex);
            mat.SetFloat(PropMirrorX, mirrorX ? 1f : 0f);
            mat.SetFloat(PropFlipY, effectiveFlipY ? 1f : 0f);
            mat.SetFloat(PropFlipMaskY, flipMaskY ? 1f : 0f);
            mat.SetFloat(PropMaskThreshold, Mathf.Clamp(maskThreshold, 0.05f, 0.95f));
            mat.SetFloat(PropEdgeFeather, Mathf.Clamp(edgeFeather, 0.005f, 0.35f));
            mat.SetFloat(PropColorGuideStrength, Mathf.Clamp(colorGuideStrength, 0f, 80f));
            mat.SetFloat(PropMaskShrink, Mathf.Clamp(maskShrink, 0f, 2f));
            mat.SetFloat(PropEdgeDespill, Mathf.Clamp01(edgeDespill));
            mat.SetColor(PropWarmTint, warmTint);
            mat.SetFloat(PropWarmStrength, Mathf.Clamp01(warmStrength));
            mat.SetFloat(PropDebugMaskOnly, debugMaskOnly ? 1f : 0f);
        }

        private void SyncAnchorChildLayers(bool force)
        {
            if (customBack3DAnchor != null)
            {
                int count = customBack3DAnchor.childCount;
                if (force || count != _lastBackAnchorChildCount)
                {
                    _lastBackAnchorChildCount = count;
                    SetLayerRecursively(customBack3DAnchor.gameObject, _behindLayer);
                }
            }

            if (customFront3DAnchor != null)
            {
                int count = customFront3DAnchor.childCount;
                if (force || count != _lastFrontAnchorChildCount)
                {
                    _lastFrontAnchorChildCount = count;
                    SetLayerRecursively(customFront3DAnchor.gameObject, _frontLayer);
                }
            }
        }

        private static void SetLayerRecursively(GameObject go, int layer)
        {
            if (go == null)
            {
                return;
            }

            go.layer = layer;
            Transform t = go.transform;
            for (int i = 0; i < t.childCount; i++)
            {
                SetLayerRecursively(t.GetChild(i).gameObject, layer);
            }
        }

        // ---- Phase 4: live-reality mode ----

        private void ApplyLiveRealityMode()
        {
            if (backdropRenderer != null)
            {
                Material live = _runtimeLiveBackdropMaterial != null ? _runtimeLiveBackdropMaterial : backdropMaterial;
                if (live != null)
                {
                    backdropRenderer.sharedMaterial = live;
                }
                backdropRenderer.gameObject.SetActive(true);
            }
            if (personCutoutRenderer != null)
            {
                personCutoutRenderer.gameObject.SetActive(!liveCameraRealityMode);
            }
            if (ambientMotesParticles != null)
            {
                ambientMotesParticles.gameObject.SetActive(!liveCameraRealityMode);
            }
            UpdateBackdropQuadTransform();
        }

        private void UpdateLiveBackdropTexture()
        {
            if (!liveCameraRealityMode || _runtimeLiveBackdropMaterial == null)
            {
                return;
            }
            Texture tex = cameraInput != null ? cameraInput.CurrentTexture : null;
            if (tex != null)
            {
                _runtimeLiveBackdropMaterial.SetTexture(PropBaseMap, tex);
                _runtimeLiveBackdropMaterial.SetTexture(PropMainTex, tex);
                _runtimeLiveBackdropMaterial.SetColor(PropBaseColor, Color.white);
                _runtimeLiveBackdropMaterial.SetColor(PropLegacyColor, Color.white);
                if (backdropRenderer != null && backdropRenderer.sharedMaterial != _runtimeLiveBackdropMaterial)
                {
                    backdropRenderer.sharedMaterial = _runtimeLiveBackdropMaterial;
                }
            }
        }

        // ---- Phase 4: palm-cradle flight ----

        private Vector3 GetPalmWorldPosition()
        {
            Vector2 vp;
            if (_photoCountdownLock && _hasLockedPalm)
            {
                vp = _lockedPalmViewport;
            }
            else if (gestureController != null)
            {
                vp = gestureController.PalmAnchorViewport;
            }
            else
            {
                vp = new Vector2(0.5f, 0.35f);
            }
            Camera cam = frontCamera != null ? frontCamera : backCamera;
            if (cam == null)
            {
                return _standingAnchorPos;
            }
            float dist = Mathf.Abs(FrontIpZ - cam.transform.position.z);
            Vector3 world = cam.ViewportToWorldPoint(new Vector3(Mathf.Clamp01(vp.x), Mathf.Clamp01(vp.y), dist));
            world.z = FrontIpZ;
            return world;
        }

        private void ShowBubbleText(string text, float durationSec = 3f)
        {
            if (!enableInteractionBubbles) return;
            _bubbleText = text;
            _bubbleStartTime = Time.time;
            _bubbleEndTime = Time.time + Mathf.Max(0.5f, durationSec);
        }

        private void UpdatePalmRig()
        {
            if (frontIpAnchor == null || gestureController == null)
            {
                _palmScaleCurrent = Mathf.Lerp(_palmScaleCurrent, 1f, 1f - Mathf.Exp(-Time.deltaTime * 6f));
                return;
            }

            bool cradle = gestureController.IsPalmCradleActive;
            float targetScale = 1f;

            switch (_palmState)
            {
                case PalmRigState.Standing:
                    if (cradle)
                    {
                        _palmState = PalmRigState.FlyingToPalm;
                        _palmFlightStartTime = Time.time;
                        _palmFlightDuration = 0.35f;
                        _palmFlightFromPos = frontIpAnchor.position;
                    }
                    break;

                case PalmRigState.FlyingToPalm:
                    {
                        float t = Mathf.Clamp01((Time.time - _palmFlightStartTime) / Mathf.Max(0.01f, _palmFlightDuration));
                        Vector3 to = GetPalmWorldPosition();
                        Vector3 pos = Vector3.Lerp(_palmFlightFromPos, to, EaseOutCubic(t));
                        pos.y += Mathf.Sin(t * Mathf.PI) * 0.35f;
                        frontIpAnchor.position = pos;
                        targetScale = Mathf.Lerp(1f, 0.48f * gestureController.PalmScaleFactor, EaseOutCubic(t));
                        if (t >= 1f)
                        {
                            _palmState = PalmRigState.OnPalm;
                            BurstIpSparkles(18);
                            ShowBubbleText("稳稳落你手心啦！另一只手比 ✌️ 拍一张！", 3.2f);
                        }
                        else
                        {
                            targetScale *= 1f;
                        }
                    }
                    break;

                case PalmRigState.OnPalm:
                    if (cradle || _photoCountdownLock)
                    {
                        Vector3 to = GetPalmWorldPosition();
                        float k = 1f - Mathf.Exp(-Time.deltaTime * 14f);
                        frontIpAnchor.position = Vector3.Lerp(frontIpAnchor.position, to, k);
                        targetScale = 0.48f * gestureController.PalmScaleFactor;
                    }
                    else
                    {
                        _palmState = PalmRigState.Returning;
                        _palmFlightStartTime = Time.time;
                        _palmFlightDuration = 0.35f;
                        _palmReturnFromPos = frontIpAnchor.position;
                    }
                    break;

                case PalmRigState.Returning:
                    {
                        float t = Mathf.Clamp01((Time.time - _palmFlightStartTime) / Mathf.Max(0.01f, _palmFlightDuration));
                        Vector3 to = _hasStandingAnchorPos ? _standingAnchorPos : frontIpAnchor.position;
                        Vector3 pos = Vector3.Lerp(_palmReturnFromPos, to, EaseOutCubic(t));
                        pos.y += Mathf.Sin(t * Mathf.PI) * 0.28f;
                        frontIpAnchor.position = pos;
                        targetScale = Mathf.Lerp(0.48f * gestureController.PalmScaleFactor, 1f, EaseOutCubic(t));
                        if (t >= 1f)
                        {
                            _palmState = PalmRigState.Standing;
                        }
                    }
                    break;
            }

            _palmScaleCurrent = Mathf.Lerp(_palmScaleCurrent, targetScale, 1f - Mathf.Exp(-Time.deltaTime * 8f));
        }

        // ---- Phase 4: per-IP photo special effects (Layer 10) ----

        private static void GetFxColors(int ipIndex, out Color c1, out Color c2)
        {
            switch (Mathf.Clamp(ipIndex, 0, IpCount - 1))
            {
                case 0: // xuanqing: gold + teal immortal aura (never fortune-telling)
                    c1 = new Color(1f, 0.82f, 0.35f, 1f);
                    c2 = new Color(0.35f, 0.92f, 0.85f, 1f);
                    break;
                case 1: // maiya: amber bubble gold
                    c1 = new Color(1f, 0.72f, 0.22f, 1f);
                    c2 = new Color(1f, 0.90f, 0.45f, 1f);
                    break;
                case 2: // abai: sea blue + white
                    c1 = new Color(0.35f, 0.75f, 1f, 1f);
                    c2 = Color.white;
                    break;
                default: // maywind reserved: sunset spiral
                    c1 = new Color(1f, 0.45f, 0.18f, 1f);
                    c2 = new Color(1f, 0.78f, 0.28f, 1f);
                    break;
            }
        }

        private void EnsurePhotoEffectRig(Transform frontRoot)
        {
            if (frontRoot == null) return;
            EnsurePhotoFxMaterials();
            for (int i = 0; i < IpCount; i++)
            {
                // Phase 4C: pure empty root (Vector3.one, NO MeshRenderer). The old Quad
                // root carried the flattened (1.05,0.28,1) scale that squashed child
                // particles and rendered as the grey bar; the visual lives on FxAuraQuad.
                Transform grp = frontRoot.Find("PhotoFx_" + IpPresets[i].id);
                GameObject groupGo;
                if (grp != null)
                {
                    groupGo = grp.gameObject;
                }
                else
                {
                    groupGo = new GameObject("PhotoFx_" + IpPresets[i].id);
                    groupGo.transform.SetParent(frontRoot, false);
                    groupGo.transform.localPosition = Vector3.zero;
                    groupGo.transform.localRotation = Quaternion.identity;
                    groupGo.transform.localScale = Vector3.one;
                }
                groupGo.layer = _frontLayer;
                groupGo.transform.localScale = Vector3.one;
                MeshRenderer legacyMr = groupGo.GetComponent<MeshRenderer>();
                if (legacyMr != null) DestroyImmediateSafe(legacyMr);
                _photoFxGroups[i] = groupGo;

                // Child 1: FxAuraQuad — equal-ratio square, feathered per-IP aura texture.
                Transform discT = groupGo.transform.Find("FxAuraQuad");
                GameObject discGo;
                if (discT != null)
                {
                    discGo = discT.gameObject;
                }
                else
                {
                    // Migrate legacy scene graphs where the root itself was the Quad.
                    if (legacyMr != null) { /* renderer just destroyed; fall through to create */ }
                    discGo = GameObject.CreatePrimitive(PrimitiveType.Quad);
                    discGo.name = "FxAuraQuad";
                    discGo.transform.SetParent(groupGo.transform, false);
                    discGo.transform.localPosition = Vector3.zero;
                    discGo.transform.localRotation = Quaternion.identity;
                    discGo.transform.localScale = Vector3.one * 0.9f;
                    Collider col = discGo.GetComponent<Collider>();
                    if (col != null) DestroyImmediateSafe(col);
                }
                discGo.layer = _frontLayer;
                MeshRenderer mr = discGo.GetComponent<MeshRenderer>();
                if (mr == null) mr = discGo.AddComponent<MeshRenderer>();
                mr.shadowCastingMode = ShadowCastingMode.Off;
                mr.receiveShadows = false;
                if (!IsBadFxMaterial(_runtimeFxDiscMaterials[i])) mr.sharedMaterial = _runtimeFxDiscMaterials[i];
                _photoFxDiscs[i] = mr;

                // Child 2: FxParticles — soft star / hollow bubble sprite, never a square.
                Transform psT = groupGo.transform.Find("FxParticles");
                if (psT == null) psT = groupGo.transform.Find("PhotoFxParticles");
                GameObject psGo;
                if (psT != null)
                {
                    psGo = psT.gameObject;
                    psGo.name = "FxParticles";
                }
                else
                {
                    psGo = new GameObject("FxParticles");
                    psGo.transform.SetParent(groupGo.transform, false);
                    psGo.transform.localPosition = Vector3.zero;
                    psGo.transform.localRotation = Quaternion.identity;
                    psGo.transform.localScale = Vector3.one;
                }
                psGo.layer = _frontLayer;
                ParticleSystem ps = psGo.GetComponent<ParticleSystem>();
                if (ps == null) ps = psGo.AddComponent<ParticleSystem>();
                _photoFxSystems[i] = ps;
                ConfigurePhotoFxParticle(ps, i);
                if (groupGo.activeSelf) groupGo.SetActive(false);
            }
            RebindPhotoFxMaterials();
        }

        private void ConfigurePhotoFxParticle(ParticleSystem ps, int ipIndex)
        {
            if (ps == null) return;
            ParticleSystemRenderer psr = ps.GetComponent<ParticleSystemRenderer>();
            if (psr == null) psr = ps.gameObject.AddComponent<ParticleSystemRenderer>();
            psr.shadowCastingMode = ShadowCastingMode.Off;
            psr.receiveShadows = false;
            psr.renderMode = ParticleSystemRenderMode.Billboard;
            // Phase 4C: bind the per-IP soft-sprite material (star glow / hollow bubble),
            // falling back to the shared sparkle material only while per-IP mat is absent.
            if (!IsBadFxMaterial(_runtimeFxParticleMaterials[ipIndex])) psr.sharedMaterial = _runtimeFxParticleMaterials[ipIndex];
            else if (_runtimeSparkleMaterial != null) psr.sharedMaterial = _runtimeSparkleMaterial;

            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            Color c1, c2;
            GetFxColors(ipIndex, out c1, out c2);
            var main = ps.main;
            main.loop = false;
            main.playOnAwake = false;
            main.duration = 1.6f;
            main.maxParticles = 110;
            main.simulationSpace = ParticleSystemSimulationSpace.Local;
            main.startColor = new ParticleSystem.MinMaxGradient(c1, c2);
            main.gravityModifier = 0f;

            // Per-IP motion flavors.
            switch (ipIndex)
            {
                case 0: // spiral rising immortal dust
                    main.startLifetime = new ParticleSystem.MinMaxCurve(0.9f, 1.5f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(0.20f, 0.45f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.05f, 0.12f);
                    break;
                case 1: // bubbling upward amber burst
                    main.startLifetime = new ParticleSystem.MinMaxCurve(0.7f, 1.3f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(0.55f, 1.15f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.06f, 0.17f);
                    break;
                case 2: // sea-spray feathers arc outward
                    main.startLifetime = new ParticleSystem.MinMaxCurve(0.6f, 1.1f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(0.8f, 1.5f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.05f, 0.13f);
                    break;
                default: // sunset spiral light comets
                    main.startLifetime = new ParticleSystem.MinMaxCurve(0.8f, 1.4f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(0.35f, 0.75f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.05f, 0.14f);
                    break;
            }

            var emission = ps.emission;
            emission.enabled = true;
            emission.rateOverTime = 0f;
            emission.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)70) });

            var shape = ps.shape;
            shape.enabled = true;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = ipIndex == 1 ? 0.38f : 0.30f;

            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            // Phase 4C root cause of the 220 red errors: mixed MinMaxCurve modes across
            // x/y/z/orbital*/radial. Set ALL to TwoConstants (MinMaxCurve(min,max)).
            // orbitalY is rad/s around vertical Y — the old 120-260 was degrees (~40 rev/s).
            vel.x = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.y = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.z = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.orbitalX = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.orbitalY = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.orbitalZ = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.orbitalOffsetX = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.orbitalOffsetY = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.orbitalOffsetZ = new ParticleSystem.MinMaxCurve(0f, 0f);
            vel.radial = new ParticleSystem.MinMaxCurve(0f, 0f);
            if (ipIndex == 0 || ipIndex == 3)
            {
                // 仙气/日落: gentle spiral rise around vertical axis (orbitalY, rad/s).
                float orb = ipIndex == 0 ? 2.6f : 3.4f;
                vel.y = new ParticleSystem.MinMaxCurve(0.25f, 0.55f);
                vel.orbitalY = new ParticleSystem.MinMaxCurve(orb * 0.7f, orb);
                vel.radial = new ParticleSystem.MinMaxCurve(0.18f, 0.42f);
            }
            else if (ipIndex == 1)
            {
                // 麦芽气泡: buoyant rise, slight outward drift, no spin.
                vel.y = new ParticleSystem.MinMaxCurve(0.65f, 1.25f);
                vel.radial = new ParticleSystem.MinMaxCurve(0.04f, 0.16f);
            }
            else
            {
                // 阿白羽点: arc outward to both sides, gentle Y-orbit sway.
                vel.x = new ParticleSystem.MinMaxCurve(-0.55f, 0.55f);
                vel.y = new ParticleSystem.MinMaxCurve(0.35f, 0.8f);
                vel.orbitalY = new ParticleSystem.MinMaxCurve(1.2f, 2.0f);
                vel.radial = new ParticleSystem.MinMaxCurve(0.35f, 0.7f);
            }

            var colLife = ps.colorOverLifetime;
            colLife.enabled = true;
            Gradient grad = new Gradient();
            grad.SetKeys(
                new[]
                {
                    new GradientColorKey(Color.white, 0f),
                    new GradientColorKey(Color.white, 1f)
                },
                new[]
                {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(1f, 0.2f),
                    new GradientAlphaKey(0.9f, 0.7f),
                    new GradientAlphaKey(0f, 1f)
                });
            colLife.color = new ParticleSystem.MinMaxGradient(grad);

            var sizeLife = ps.sizeOverLifetime;
            sizeLife.enabled = true;
            sizeLife.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
                new Keyframe(0f, 0.5f),
                new Keyframe(0.4f, 1.15f),
                new Keyframe(1f, 0.35f)));
        }

        /// <summary>Fires the current IP's signature photo effect. Palm mode scales it to 0.55x around the palm.</summary>
        public void TriggerPhotoSpecialEffect(int ipIndex, bool onPalm)
        {
            int idx = Mathf.Clamp(ipIndex, 0, IpCount - 1);
            _fxIpIndex = idx;
            _fxOnPalm = onPalm;
            _fxStartTime = Time.time;
            _fxDuration = 2.5f;

            // Phase 4C safety net: rebind valid per-IP materials before firing so a
            // renderer can never be left on the default magenta material / grey disc.
            RebindPhotoFxMaterials();
            if (!IsBadFxMaterial(_runtimeFxDiscMaterials[idx]))
            {
                Color dc1, dc2;
                GetFxColors(idx, out dc1, out dc2);
                Color dmix = Color.Lerp(dc1, dc2, 0.5f);
                _runtimeFxDiscMaterials[idx].SetColor(PropBaseColor, new Color(dmix.r, dmix.g, dmix.b, 0.55f));
                _runtimeFxDiscMaterials[idx].SetColor(PropLegacyColor, new Color(dmix.r, dmix.g, dmix.b, 0.55f));
            }

            for (int i = 0; i < IpCount; i++)
            {
                if (_photoFxGroups[i] != null)
                {
                    _photoFxGroups[i].SetActive(i == idx);
                }
            }

            AlignPhotoFxToIp(idx, onPalm, 1f);

            ParticleSystem ps = _photoFxSystems[idx];
            if (ps != null)
            {
                ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                if (Application.isPlaying) ps.Play(true);
            }

            // Per-IP character flavor (+ celebrate so the jump reads in the frozen frame).
            TriggerIpCelebration(1.6f);
            switch (idx)
            {
                case 0:
                    ShowBubbleText("崂山仙气符光阵，起！", 2.2f);
                    break;
                case 1:
                    ShowBubbleText("麦香金泡满屏，干杯咔嚓！", 2.2f);
                    break;
                case 2:
                    ShowBubbleText("栈桥浪花羽光，出发！", 2.2f);
                    break;
                default:
                    ShowBubbleText("晚霞流光起势，定格高光！", 2.2f);
                    break;
            }
            _haloPulse = 1.8f;
        }

        // Phase 4C: park the FX root on the live IP (standing anchor or palm anchor),
        // uniformly scaled (never flattened). Called on trigger and every frame while
        // active so the effect blooms around the palm IP / standing IP, never at origin.
        private void AlignPhotoFxToIp(int idx, bool onPalm, float pulse)
        {
            GameObject grp = _photoFxGroups[idx];
            if (grp == null) return;
            Vector3 target;
            if (frontIpAnchor != null)
            {
                target = frontIpAnchor.position + Vector3.up * (onPalm ? 0.25f : 0.45f);
            }
            else if (_hasStandingAnchorPos)
            {
                target = _standingAnchorPos + Vector3.up * (onPalm ? 0.25f : 0.45f);
            }
            else
            {
                return;
            }
            // PhotoFx groups are parented to Front3D_Layer10 (identity at origin in this rig);
            // setting world position keeps the anchor correct even if that root ever moves.
            grp.transform.position = target;
            float s = (onPalm ? 0.55f : 1f) * pulse;
            grp.transform.localScale = Vector3.one * s;
            if (_photoFxSystems[idx] != null)
            {
                _photoFxSystems[idx].transform.localPosition = Vector3.zero;
            }
        }

        private void UpdatePhotoFx()
        {
            if (_fxIpIndex < 0) return;
            float t = Time.time;
            bool active = t < _fxStartTime + _fxDuration;
            GameObject grp = _photoFxGroups[_fxIpIndex];
            if (grp != null && grp.activeSelf != active)
            {
                grp.SetActive(active);
            }
            if (!active)
            {
                _fxIpIndex = -1;
                return;
            }
            float age = t - _fxStartTime;
            if (grp != null)
            {
                float pulse = 1f + Mathf.Sin(age * 9f) * 0.05f;
                AlignPhotoFxToIp(_fxIpIndex, _fxOnPalm, pulse);
                // Fade-in first 0.25 s, fade-out last 0.5 s so the frozen frame stays clean.
                float fadeIn = Mathf.Clamp01(age / 0.25f);
                float fadeOut = Mathf.Clamp01((_fxStartTime + _fxDuration - t) / 0.5f);
                float env = Mathf.Min(fadeIn, fadeOut);
                if (_photoFxDiscs[_fxIpIndex] != null)
                {
                    Transform discT = grp.transform.Find("FxAuraQuad");
                    if (discT != null) discT.localRotation = Quaternion.Euler(0f, 0f, age * 40f);
                }
                Material discMat = _runtimeFxDiscMaterials[_fxIpIndex];
                if (!IsBadFxMaterial(discMat))
                {
                    Color dc1, dc2;
                    GetFxColors(_fxIpIndex, out dc1, out dc2);
                    Color dmix = Color.Lerp(dc1, dc2, 0.5f);
                    float a = 0.55f * env * (0.85f + 0.15f * Mathf.Sin(age * 6f));
                    discMat.SetColor(PropBaseColor, new Color(dmix.r, dmix.g, dmix.b, a));
                    discMat.SetColor(PropLegacyColor, new Color(dmix.r, dmix.g, dmix.b, a));
                }
            }
        }

        private void HandleHotkeys()
        {
            // Phase 3: when SandwichExpoFlow is attached to the same object it owns M (photo mode)
            // and F (size preset) to avoid double-triggering the legacy mirror/flip toggles below.
            bool expoOwnsModeKeys = GetComponent<SandwichExpoFlow>() != null;

            // 1-4: Switch foreground 3D IP + matching backdrop + lighting.json palette
            if (WasKeyPressed(KeyCode.Alpha1)) SelectIp(0, syncBackground: true, showToast: true);
            if (WasKeyPressed(KeyCode.Alpha2)) SelectIp(1, syncBackground: true, showToast: true);
            if (WasKeyPressed(KeyCode.Alpha3)) SelectIp(2, syncBackground: true, showToast: true);
            if (WasKeyPressed(KeyCode.Alpha4))
            {
                if (includeFourthIpInCycle) SelectIp(3, syncBackground: true, showToast: true);
                else ShowToast("第 4 位 IP（五月的风）素材未送达，暂只循环前 3 位");
            }

            // K: Cycle all 6 backgrounds independently
            if (WasKeyPressed(KeyCode.K))
            {
                CycleBackground(showToast: true);
            }

            // L: Swap foreground 3D IP between lower-right and lower-left
            if (WasKeyPressed(KeyCode.L))
            {
                ipOnRightSide = !ipOnRightSide;
                ShowToast(ipOnRightSide ? "前景 3D IP 站位：右下前景（人物略偏左）" : "前景 3D IP 站位：左下前景（人物略偏右）");
            }

            // R: Rotate current 3D IP clockwise by 90 degrees
            if (WasKeyPressed(KeyCode.R))
            {
                float newYaw = GetAdjustment(activeIpIndex).yawOffsetDeg + 90f;
                SetAdjustmentYaw(activeIpIndex, newYaw);
                ShowToast($"{IpPresets[activeIpIndex].displayName} 朝向已顺时针旋转 90°（yawOffsetDeg {GetAdjustment(activeIpIndex).yawOffsetDeg:F0}°，Inspector 可微调）");
            }

            // O: Toggle primary-person isolation (passerby filter)
            if (WasKeyPressed(KeyCode.O) && segmenter != null)
            {
                segmenter.IsolatePrimaryPerson = !segmenter.IsolatePrimaryPerson;
                ShowToast(segmenter.IsolatePrimaryPerson
                    ? "仅锁定最近主角（去路人）：开启"
                    : "仅锁定最近主角（去路人）：关闭（多人模式）");
            }

            if (WasKeyPressed(KeyCode.C) && cameraInput != null)
            {
                bool wasPinea = cameraInput.IsUsingPineaCam || cameraInput.IsWarmingUpPineaCam;
                cameraInput.ToggleSource();
                ShowToast(wasPinea ? "已切换至本机摄像头" : "松果 CAM 预热中（约 4 秒），画面不黑屏…");
            }

            if (WasKeyPressed(KeyCode.B) && segmenter != null)
            {
                segmenter.UseFallbackMask = !segmenter.UseFallbackMask;
                ShowToast(segmenter.UseFallbackMask ? "已切换：兜底柔和椭圆蒙版" : "已切换：MediaPipe 高精度实时抠图");
            }

            if (!expoOwnsModeKeys && WasKeyPressed(KeyCode.M))
            {
                mirrorX = !mirrorX;
                ShowToast(mirrorX ? "水平镜像：开启" : "水平镜像：关闭");
            }

            if (!expoOwnsModeKeys && WasKeyPressed(KeyCode.F))
            {
                if (IsShiftHeld())
                {
                    flipMaskY = !flipMaskY;
                    ShowToast($"仅蒙版上下翻转：{(flipMaskY ? "开" : "关")}");
                }
                else
                {
                    flipY = !flipY;
                    flipMaskY = !flipMaskY;
                    ShowToast($"画面上下翻转：{(flipY ? "开" : "关")}");
                }
            }

            if (WasKeyPressed(KeyCode.G))
            {
                debugMaskOnly = !debugMaskOnly;
                ShowToast(debugMaskOnly ? "黑白蒙版调试：开启" : "黑白蒙版调试：关闭");
            }

            if (WasKeyPressed(KeyCode.LeftBracket))
            {
                maskThreshold = Mathf.Clamp(maskThreshold - 0.03f, 0.05f, 0.95f);
                ShowToast($"抠图阈值：{maskThreshold:F2}");
            }

            if (WasKeyPressed(KeyCode.RightBracket))
            {
                maskThreshold = Mathf.Clamp(maskThreshold + 0.03f, 0.05f, 0.95f);
                ShowToast($"抠图阈值：{maskThreshold:F2}");
            }

            // - / = : Tune broadcast edge despill strength
            if (WasKeyPressed(KeyCode.Minus))
            {
                edgeDespill = Mathf.Clamp01(edgeDespill - 0.05f);
                ShowToast($"去白边强度：{edgeDespill:F2}");
            }

            if (WasKeyPressed(KeyCode.Equals))
            {
                edgeDespill = Mathf.Clamp01(edgeDespill + 0.05f);
                ShowToast($"去白边强度：{edgeDespill:F2}");
            }

            if (WasKeyPressed(KeyCode.H))
            {
                showDebugHud = !showDebugHud;
            }

            if (WasKeyPressed(KeyCode.P) && !_isCapturingSnapshot)
            {
                StartCoroutine(CaptureSnapshotCoroutine());
            }
        }

        private IEnumerator CaptureSnapshotCoroutine()
        {
            _isCapturingSnapshot = true;
            bool previousHudState = showDebugHud;
            string previousToast = _toastMessage;
            float previousToastExpire = _toastExpireTime;

            // Pure souvenir photo: hide top debug HUD & toast, keep compliance footer visible
            showDebugHud = false;
            _toastMessage = "";
            _toastExpireTime = 0f;

            yield return new WaitForEndOfFrame();

            Texture2D rawCapture = null;
            Texture2D formattedPhoto = null;
            try
            {
                rawCapture = ScreenCapture.CaptureScreenshotAsTexture();
                if (rawCapture != null)
                {
                    GetTargetPhotoDimensions(out int targetW, out int targetH, out string presetTag);
                    formattedPhoto = CropAndResizeToPreset(rawCapture, targetW, targetH);
                    byte[] pngBytes = formattedPhoto.EncodeToPNG();

                    string ipId = IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)].id;
                    string fileName = $"sandwich_{ipId}_{presetTag}_{DateTime.Now:yyyyMMdd_HHmmss}.png";

                    // Save to both UnityApp/Captures and persistentDataPath/SandwichCaptures.
                    // Strictly NEVER touches LocalAiServer/output/latest_photo.png.
                    string projectCapturesDir = Path.GetFullPath(Path.Combine(Application.dataPath, "../Captures"));
                    string persistentCapturesDir = Path.Combine(Application.persistentDataPath, "SandwichCaptures");

                    string savedProjectPath = AtomicWritePng(projectCapturesDir, fileName, pngBytes);
                    string savedPersistentPath = AtomicWritePng(persistentCapturesDir, fileName, pngBytes);

                    Debug.Log($"[SandwichBoothRig] Clean {targetW}x{targetH} snapshot saved:\n  1) {savedProjectPath}\n  2) {savedPersistentPath}");
                    previousToast = $"咔嚓！已保存 {targetW}×{targetH} 纯净合影：{fileName}";
                    previousToastExpire = Time.realtimeSinceStartup + 3.5f;
                }
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"[SandwichBoothRig] Snapshot failed: {ex.Message}");
                previousToast = $"拍照保存失败：{ex.Message}";
                previousToastExpire = Time.realtimeSinceStartup + 3.5f;
            }
            finally
            {
                if (formattedPhoto != null && formattedPhoto != rawCapture)
                {
                    Destroy(formattedPhoto);
                }
                if (rawCapture != null)
                {
                    Destroy(rawCapture);
                }

                showDebugHud = previousHudState;
                _toastMessage = previousToast;
                _toastExpireTime = previousToastExpire;
                _isCapturingSnapshot = false;
            }
        }

        private void GetTargetPhotoDimensions(out int width, out int height, out string presetTag)
        {
            if (photoOutputPreset == PhotoOutputPreset.PhotoPrint_3x2_1800x1200)
            {
                width = 1800;
                height = 1200;
                presetTag = "3x2";
            }
            else
            {
                width = 1920;
                height = 1080;
                presetTag = "16x9";
            }
        }

        private static Texture2D CropAndResizeToPreset(Texture2D source, int targetW, int targetH)
        {
            if (source.width == targetW && source.height == targetH)
            {
                return source;
            }

            float srcAspect = (float)source.width / Mathf.Max(1, source.height);
            float dstAspect = (float)targetW / Mathf.Max(1, targetH);

            Vector2 uvScale = Vector2.one;
            Vector2 uvOffset = Vector2.zero;

            if (srcAspect > dstAspect)
            {
                // Center-crop horizontally (e.g., 16:9 viewport -> 3:2 1800x1200 print photo)
                float keepWidthRatio = dstAspect / srcAspect;
                uvScale = new Vector2(keepWidthRatio, 1f);
                uvOffset = new Vector2((1f - keepWidthRatio) * 0.5f, 0f);
            }
            else if (srcAspect < dstAspect)
            {
                // Center-crop vertically (anchored slightly toward bottom so chest-up subject stays grounded)
                float keepHeightRatio = srcAspect / dstAspect;
                uvScale = new Vector2(1f, keepHeightRatio);
                uvOffset = new Vector2(0f, (1f - keepHeightRatio) * 0.25f);
            }

            RenderTexture rt = RenderTexture.GetTemporary(targetW, targetH, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            rt.filterMode = FilterMode.Bilinear;
            RenderTexture prevActive = RenderTexture.active;

            try
            {
                Graphics.Blit(source, rt, uvScale, uvOffset);
                RenderTexture.active = rt;

                Texture2D result = new Texture2D(targetW, targetH, TextureFormat.RGB24, false);
                result.ReadPixels(new UnityEngine.Rect(0, 0, targetW, targetH), 0, 0, false);
                result.Apply(false, false);
                return result;
            }
            finally
            {
                RenderTexture.active = prevActive;
                RenderTexture.ReleaseTemporary(rt);
            }
        }

        private static string AtomicWritePng(string dir, string fileName, byte[] pngBytes)
        {
            Directory.CreateDirectory(dir);
            string finalPath = Path.Combine(dir, fileName);
            string tempPath = finalPath + ".tmp";

            File.WriteAllBytes(tempPath, pngBytes);
            if (File.Exists(finalPath))
            {
                File.Delete(finalPath);
            }
            File.Move(tempPath, finalPath);
            return finalPath;
        }

        private void ShowToast(string message)
        {
            _toastMessage = message;
            _toastExpireTime = Time.realtimeSinceStartup + 3.2f;
        }

        private void OnGUI()
        {
            EnsureGuiStyles();

            // 1. Top-left Debug HUD (toggle with H, auto-hidden during snapshot)
            if (showDebugHud && !_externalHudSuppressed && !_isCapturingSnapshot)
            {
                IpPreset curIp = IpPresets[Mathf.Clamp(activeIpIndex, 0, IpCount - 1)];
                string camStatus = cameraInput != null ? cameraInput.StatusText : "未挂载摄像头组件";
                string segStatus = segmenter != null ? segmenter.StatusText : "未挂载分割组件";
                string bgName = activeBackgroundIndex < BackgroundLabels.Length ? BackgroundLabels[activeBackgroundIndex] : $"背景#{activeBackgroundIndex}";
                string sideLabel = ipOnRightSide ? "右下前景" : "左下前景";
                string isoLabel = (segmenter != null && segmenter.IsolatePrimaryPerson) ? "开" : "关";
                string presetLabel = photoOutputPreset == PhotoOutputPreset.PhotoPrint_3x2_1800x1200 ? "3:2 (1800x1200)" : "16:9 (1920x1080)";

                float trackMotion = segmenter != null ? Mathf.Max(segmenter.PrimaryPersonMotionEnergy, segmenter.UpperBodyMotionEnergy) : 0f;
                string hudText =
                    $"<b>《城市IP敲门屋》横屏半身拍照棚 Phase 3 Expo</b>   |   FPS: {_smoothedFps:F0}   |   当前 IP: <b>{curIp.displayName}</b>（{sideLabel}）   |   画幅: {presetLabel}\n" +
                    $"视频源: {camStatus}   |   背景: {bgName}\n" +
                    $"人像抠图: {segStatus}   |   阈值:{maskThreshold:F2}  去白边:{edgeDespill:F2}  去路人:{isoLabel}  镜像:{(mirrorX ? "开" : "关")}\n" +
                    $"追踪: 有人:{(segmenter != null && segmenter.HasPrimaryPerson ? "是" : "否")}  能量:{trackMotion:F2}  互动中:{(IsInteractiveReactionActive ? "是" : "否")}   [C]松果预热(6s不黑屏) [Space]拍照 [H]开关此栏\n" +
                    $"IP热键: [1]玄清 [2]麦芽 [3]阿白 [4]五月的风  [K]换背景  [L]左右换位  [R]转90°  [O]去路人  [P]咔嚓合影\n" +
                    $"调校键: [C]切摄像头  [B]真抠图/椭圆  [M]镜像  [F]翻转  [G]蒙版视图  [ [ / ] ]阈值  [ - / = ]去白边  [H]隐藏此栏";

                float hudWidth = Mathf.Min(Mathf.Max(320f, Screen.width - 400f), 760f);
                UnityEngine.Rect hudRect = new UnityEngine.Rect(14f, 14f, hudWidth, 142f);
                GUI.Box(hudRect, GUIContent.none, _hudBoxStyle);
                GUI.Label(
                    new UnityEngine.Rect(hudRect.x + 12f, hudRect.y + 8f, hudRect.width - 24f, hudRect.height - 16f),
                    hudText,
                    _hudTextStyle);
            }

            // 2. Transient Toast Notification
            if (!_externalHudSuppressed && !_isCapturingSnapshot && !string.IsNullOrEmpty(_toastMessage) && Time.realtimeSinceStartup < _toastExpireTime)
            {
                // Phase 4C: left-aligned (x=14) instead of centred — the Expo nameplate
                // owns the top-right corner, so a centred toast overlapped it on
                // narrower screens. Width capped at 560 also keeps the gap to that card.
                float toastW = Mathf.Min(Screen.width - 40f, 560f);
                float toastY = showDebugHud ? 148f : 14f;
                UnityEngine.Rect toastRect = new UnityEngine.Rect(14f, toastY, toastW, 40f);
                GUI.Box(toastRect, _toastMessage, _toastStyle);
            }

            // 2b. Interactive speech bubble (hidden during clean capture; beside the IP, never over visitor face)
            if (!_externalHudSuppressed && !_isCapturingSnapshot && Time.time < _bubbleEndTime && !string.IsNullOrEmpty(_bubbleText))
            {
                float fade = 1f;
                float remain = _bubbleEndTime - Time.time;
                if (remain < 0.4f) fade = Mathf.Clamp01(remain / 0.4f);
                float age = Time.time - _bubbleStartTime;
                if (age < 0.18f) fade *= Mathf.Clamp01(age / 0.18f);
                float pop = EaseOutBack(Mathf.Clamp01(age / 0.35f));
                pop = Mathf.Clamp(pop, 0.01f, 1.15f);
                float bw = Mathf.Min(Screen.width * 0.36f, 430f) * pop;
                float bh = 64f * pop;
                float bx = ipOnRightSide ? Screen.width - bw - 24f : 24f;
                float by = Mathf.Clamp(Screen.height * 0.16f, 70f, Screen.height - bh - 90f);
                UnityEngine.Rect bubbleRect = new UnityEngine.Rect(bx, by, bw, bh);
                Color prevBg = GUI.color;
                GUI.color = new Color(1f, 1f, 1f, fade);
                GUI.Box(bubbleRect, GUIContent.none, _bubbleBoxStyle);
                GUI.Label(new UnityEngine.Rect(bubbleRect.x + 12f, bubbleRect.y + 8f, bubbleRect.width - 24f, bubbleRect.height - 16f), _bubbleText, _bubbleTextStyle);
                GUI.color = prevBg;
            }

            // 3. Permanent Compliance Footer Bar (hidden only for the clean backend capture frame)
            if (!_hideFooterForCleanCapture)
            {
            float footerHeight = Mathf.Clamp(Screen.height * 0.044f, 32f, 48f);
            UnityEngine.Rect footerRect = new UnityEngine.Rect(0f, Screen.height - footerHeight, Screen.width, footerHeight);
            GUI.Box(footerRect, GUIContent.none, _footerBoxStyle);
            GUI.Label(footerRect, ComplianceFooterText, _footerTextStyle);
            }
        }

        private void EnsureGuiStyles()
        {
            if (_hudBoxStyle != null)
            {
                return;
            }

            _hudBgTex = MakeSolidTex(new Color(0.05f, 0.08f, 0.14f, 0.78f));
            _footerBgTex = MakeSolidTex(new Color(0.04f, 0.06f, 0.10f, 0.80f));
            _toastBgTex = MakeSolidTex(new Color(0.10f, 0.34f, 0.46f, 0.90f));

            _hudBoxStyle = new GUIStyle(GUI.skin.box)
            {
                normal = { background = _hudBgTex }
            };

            _hudTextStyle = new GUIStyle(GUI.skin.label)
            {
                richText = true,
                wordWrap = true,
                fontSize = 14,
                normal = { textColor = new Color(0.95f, 0.97f, 1f, 1f) }
            };

            _footerBoxStyle = new GUIStyle(GUI.skin.box)
            {
                normal = { background = _footerBgTex }
            };

            _footerTextStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter,
                fontSize = 15,
                fontStyle = FontStyle.Bold,
                normal = { textColor = new Color(0.98f, 0.94f, 0.84f, 0.96f) }
            };

            _toastStyle = new GUIStyle(GUI.skin.box)
            {
                alignment = TextAnchor.MiddleCenter,
                fontSize = 15,
                fontStyle = FontStyle.Bold,
                normal = { background = _toastBgTex, textColor = Color.white }
            };

            _bubbleBgTex = MakeSolidTex(new Color(1f, 0.98f, 0.92f, 0.96f));
            _bubbleBoxStyle = new GUIStyle(GUI.skin.box) { normal = { background = _bubbleBgTex } };
            _bubbleTextStyle = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter, fontSize = 16, fontStyle = FontStyle.Bold, wordWrap = true,
                normal = { textColor = new Color(0.16f, 0.20f, 0.30f, 1f) }
            };
        }

        private static Texture2D MakeSolidTex(Color color)
        {
            Texture2D tex = new Texture2D(1, 1, TextureFormat.RGBA32, false);
            tex.SetPixel(0, 0, color);
            tex.Apply(false, true);
            return tex;
        }

        private static Color HexColor(byte r, byte g, byte b)
        {
            return new Color(r / 255f, g / 255f, b / 255f, 1f);
        }

        private static bool WasKeyPressed(KeyCode keyCode)
        {
#if ENABLE_INPUT_SYSTEM
            Keyboard kb = Keyboard.current;
            if (kb == null)
            {
                return false;
            }

            switch (keyCode)
            {
                case KeyCode.Alpha1: return kb.digit1Key.wasPressedThisFrame || kb.numpad1Key.wasPressedThisFrame;
                case KeyCode.Alpha2: return kb.digit2Key.wasPressedThisFrame || kb.numpad2Key.wasPressedThisFrame;
                case KeyCode.Alpha3: return kb.digit3Key.wasPressedThisFrame || kb.numpad3Key.wasPressedThisFrame;
                case KeyCode.Alpha4: return kb.digit4Key.wasPressedThisFrame || kb.numpad4Key.wasPressedThisFrame;
                case KeyCode.K: return kb.kKey.wasPressedThisFrame;
                case KeyCode.L: return kb.lKey.wasPressedThisFrame;
                case KeyCode.R: return kb.rKey.wasPressedThisFrame;
                case KeyCode.O: return kb.oKey.wasPressedThisFrame;
                case KeyCode.C: return kb.cKey.wasPressedThisFrame;
                case KeyCode.B: return kb.bKey.wasPressedThisFrame;
                case KeyCode.M: return kb.mKey.wasPressedThisFrame;
                case KeyCode.F: return kb.fKey.wasPressedThisFrame;
                case KeyCode.G: return kb.gKey.wasPressedThisFrame;
                case KeyCode.LeftBracket: return kb.leftBracketKey.wasPressedThisFrame;
                case KeyCode.RightBracket: return kb.rightBracketKey.wasPressedThisFrame;
                case KeyCode.Minus: return kb.minusKey.wasPressedThisFrame || kb.numpadMinusKey.wasPressedThisFrame;
                case KeyCode.Equals: return kb.equalsKey.wasPressedThisFrame || kb.numpadPlusKey.wasPressedThisFrame;
                case KeyCode.P: return kb.pKey.wasPressedThisFrame;
                case KeyCode.H: return kb.hKey.wasPressedThisFrame;
                default: return false;
            }
#else
            return Input.GetKeyDown(keyCode);
#endif
        }

        private static bool IsShiftHeld()
        {
#if ENABLE_INPUT_SYSTEM
            Keyboard kb = Keyboard.current;
            return kb != null && (kb.leftShiftKey.isPressed || kb.rightShiftKey.isPressed);
#else
            return Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
#endif
        }

        private static void DestroyImmediateSafe(UnityEngine.Object obj)
        {
            if (obj == null)
            {
                return;
            }

            if (Application.isPlaying)
            {
                Destroy(obj);
            }
            else
            {
                DestroyImmediate(obj);
            }
        }
    }
}
