using System;
using UnityEngine;

#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace QingdaoDoorHouse
{
    public enum BoothState
    {
        Idle,
        Dialogue,
        PhotoReady,
        Generating,
        Result
    }

    /// <summary>
    /// Full-screen main state machine for QingdaoDoorHouse:
    /// Idle -> Dialogue -> PhotoReady -> Generating -> Result -> Idle.
    /// Includes hardware-free debug hotkeys (Space, 1-6, Tab, P, R) and per-state watchdog auto-reset.
    /// </summary>
    public class BoothStateMachine : MonoBehaviour
    {
        [Header("Core Component References (Auto-discovered if left empty)")]
        [SerializeField] private LocalAiClient localAiClient;
        [SerializeField] private WebcamAndMediaPipe webcamAndMediaPipe;
        [SerializeField] private CharacterController3D characterController;
        [SerializeField] private WaitingEffectUI waitingEffectUI;
        [SerializeField] private HardwareAndPrintBridge hardwareAndPrintBridge;
        [SerializeField] private Camera arCamera;

        [Header("Flow Timing")]
        [SerializeField] private int countdownSeconds = 3;
        [SerializeField] private float dialogueAutoAdvanceSeconds = 8.5f;
        [SerializeField] private float resultDisplaySeconds = 12.0f;

        [Header("Anti-Freeze Watchdog (500-Visitor Exhibition Safety)")]
        [SerializeField] private float dialogueWatchdogSeconds = 25.0f;
        [SerializeField] private float photoReadyWatchdogSeconds = 45.0f;
        [SerializeField] private float generatingWatchdogSeconds = 24.0f;
        [SerializeField] private float resultWatchdogSeconds = 20.0f;

        [Header("Default Session Config")]
        [SerializeField] private string currentStyle = LocalAiClient.StyleDoodle2D;
        [SerializeField] private bool enableDebugHotkeys = true;

        public event Action<BoothState> OnStateChanged;

        public BoothState CurrentState { get; private set; } = BoothState.Idle;
        public string CurrentIpId { get; private set; } = "azhu";
        public string CurrentStyle => LocalAiClient.NormalizeStyle(currentStyle);

        private int _sessionToken;
        private float _stateEnterRealtime;
        private float _dialogueReadyToAdvanceAt;
        private bool _dialogueAudioStarted;
        private string _currentQuote = string.Empty;
        private string _lastRandomIpId = string.Empty;
        private Texture2D _lastResultTexture;

        private void Awake()
        {
            AutoResolveReferences();
            currentStyle = LocalAiClient.NormalizeStyle(currentStyle);
        }

        private void OnEnable()
        {
            SubscribeEvents();
        }

        private void OnDisable()
        {
            UnsubscribeEvents();
        }

        private void Start()
        {
            ForceResetToIdle("Boot");
        }

        private void Update()
        {
            if (enableDebugHotkeys)
            {
                HandleDebugHotkeys();
            }

            UpdateStateTimers();
            UpdateWatchdog();
        }

        public void TriggerKnock(string forcedIpId = null, string source = "Manual")
        {
            if (CurrentState == BoothState.Generating)
            {
                Debug.Log($"[BoothStateMachine] 正在生成合影，忽略敲门触发 ({source})。");
                return;
            }

            if (CurrentState == BoothState.Idle || CurrentState == BoothState.Result || !string.IsNullOrEmpty(forcedIpId))
            {
                string nextIp = string.IsNullOrEmpty(forcedIpId)
                    ? PickNextRandomIpId()
                    : LocalAiClient.NormalizeIpId(forcedIpId);
                EnterDialogue(nextIp, source);
                return;
            }

            if (CurrentState == BoothState.Dialogue)
            {
                EnterPhotoReady();
                return;
            }

            if (CurrentState == BoothState.PhotoReady)
            {
                TriggerShutterCountdown();
            }
        }

        public void ToggleStyle()
        {
            currentStyle = CurrentStyle == LocalAiClient.StyleDoodle2D
                ? LocalAiClient.StylePlush3D
                : LocalAiClient.StyleDoodle2D;

            Debug.Log($"[BoothStateMachine] 切换破次元画风 -> {currentStyle}");
            waitingEffectUI?.UpdateStyleBadge(currentStyle);
        }

        public void TriggerShutterCountdown()
        {
            if (CurrentState == BoothState.Generating)
            {
                return;
            }

            if (CurrentState != BoothState.PhotoReady)
            {
                EnterPhotoReady();
            }

            if (waitingEffectUI != null && waitingEffectUI.IsCountdownRunning)
            {
                return;
            }

            int capturedToken = _sessionToken;
            webcamAndMediaPipe?.SetGestureDetectionEnabled(false);

            if (waitingEffectUI != null)
            {
                waitingEffectUI.StartCountdown(countdownSeconds, () =>
                {
                    if (capturedToken != _sessionToken || CurrentState != BoothState.PhotoReady)
                    {
                        return;
                    }

                    CaptureAndEnterGenerating();
                });
            }
            else
            {
                CaptureAndEnterGenerating();
            }
        }

        public void ForceResetToIdle(string reason = "ManualReset")
        {
            _sessionToken++;
            CurrentState = BoothState.Idle;
            _stateEnterRealtime = Time.realtimeSinceStartup;
            _currentQuote = string.Empty;

            webcamAndMediaPipe?.SetGestureDetectionEnabled(false);
            waitingEffectUI?.CancelCountdown();
            characterController?.StopVoice();
            characterController?.ResetArOffset();
            characterController?.PlayIdle();
            waitingEffectUI?.ShowIdle(CurrentStyle);

            Debug.Log($"[BoothStateMachine] 状态复位 -> Idle ({reason})");
            OnStateChanged?.Invoke(CurrentState);
        }

        private void EnterDialogue(string ipId, string source)
        {
            _sessionToken++;
            int capturedToken = _sessionToken;

            CurrentIpId = LocalAiClient.NormalizeIpId(ipId);
            CurrentState = BoothState.Dialogue;
            _stateEnterRealtime = Time.realtimeSinceStartup;
            _dialogueReadyToAdvanceAt = _stateEnterRealtime + dialogueAutoAdvanceSeconds;
            _dialogueAudioStarted = false;

            webcamAndMediaPipe?.SetGestureDetectionEnabled(false);
            waitingEffectUI?.CancelCountdown();
            characterController?.StopVoice();
            characterController?.ResetArOffset();
            characterController?.SelectIp(CurrentIpId);
            characterController?.PlayTalk();

            Debug.Log($"[BoothStateMachine] 进入 Dialogue | IP={CurrentIpId} | 触发源={source}");
            OnStateChanged?.Invoke(CurrentState);

            // Show immediate local greeting preview while /api/talk returns (hard 2.5s cap)
            OfflineIpProfile offline = localAiClient != null ? localAiClient.GetOfflineProfile(CurrentIpId) : null;
            if (offline != null)
            {
                _currentQuote = offline.fallbackQuote;
                waitingEffectUI?.ShowDialogue(new TalkResponse
                {
                    ip_id = offline.ipId,
                    ip_name = offline.ipName,
                    landmark = offline.landmark,
                    speech_text = $"{offline.ipName}正在开门探头……",
                    newspaper_quote = offline.fallbackQuote,
                    quote = offline.fallbackQuote,
                    disclaimer = LocalAiClient.DisclaimerText,
                    ai_label = LocalAiClient.AiLabelText,
                    safety_tip = offline.safetyTip
                }, CurrentStyle);
            }

            byte[] snapshotFrame = webcamAndMediaPipe != null ? webcamAndMediaPipe.CaptureCleanJpeg(75) : null;
            if (localAiClient != null)
            {
                localAiClient.RequestTalk(CurrentIpId, snapshotFrame, (talkResp, clip) =>
                {
                    if (capturedToken != _sessionToken || CurrentState != BoothState.Dialogue)
                    {
                        return;
                    }

                    if (talkResp != null)
                    {
                        _currentQuote = talkResp.EffectiveQuote;
                        waitingEffectUI?.ShowDialogue(talkResp, CurrentStyle);
                    }

                    if (clip != null)
                    {
                        _dialogueAudioStarted = true;
                        characterController?.PlayVoice(clip);
                        _dialogueReadyToAdvanceAt = Time.realtimeSinceStartup + Mathf.Clamp(clip.length + 1.2f, 3.0f, dialogueAutoAdvanceSeconds);
                    }
                    else
                    {
                        _dialogueReadyToAdvanceAt = Time.realtimeSinceStartup + Mathf.Min(6.0f, dialogueAutoAdvanceSeconds);
                    }
                });
            }
        }

        private void EnterPhotoReady()
        {
            if (CurrentState == BoothState.Generating)
            {
                return;
            }

            CurrentState = BoothState.PhotoReady;
            _stateEnterRealtime = Time.realtimeSinceStartup;

            characterController?.StopVoice();
            characterController?.SelectIp(CurrentIpId);
            characterController?.PlayWave();

            if (webcamAndMediaPipe != null)
            {
                if (!webcamAndMediaPipe.IsCameraRunning)
                {
                    webcamAndMediaPipe.StartWebcam();
                }

                webcamAndMediaPipe.SetGestureDetectionEnabled(true);
            }

            string ipName = localAiClient != null
                ? localAiClient.GetOfflineProfile(CurrentIpId).ipName
                : CurrentIpId;

            waitingEffectUI?.ShowPhotoReady(ipName, CurrentIpId, CurrentStyle);
            Debug.Log($"[BoothStateMachine] 进入 PhotoReady | IP={CurrentIpId} | Style={CurrentStyle}");
            OnStateChanged?.Invoke(CurrentState);
        }

        private void CaptureAndEnterGenerating()
        {
            int capturedToken = _sessionToken;
            CurrentState = BoothState.Generating;
            _stateEnterRealtime = Time.realtimeSinceStartup;

            webcamAndMediaPipe?.SetGestureDetectionEnabled(false);

            byte[] cleanJpeg = webcamAndMediaPipe != null
                ? webcamAndMediaPipe.CaptureCleanJpeg(88)
                : null;
            byte[] arFallbackPng = webcamAndMediaPipe != null
                ? webcamAndMediaPipe.CaptureArFallbackPng(arCamera)
                : null;

            string ipName = localAiClient != null
                ? localAiClient.GetOfflineProfile(CurrentIpId).ipName
                : CurrentIpId;

            waitingEffectUI?.ShowGenerating(cleanJpeg, ipName, CurrentIpId, CurrentStyle);
            Debug.Log($"[BoothStateMachine] 进入 Generating | IP={CurrentIpId} | Style={CurrentStyle} | CleanBytes={(cleanJpeg != null ? cleanJpeg.Length : 0)}");
            OnStateChanged?.Invoke(CurrentState);

            if (localAiClient == null)
            {
                Debug.LogError("[BoothStateMachine] 缺少 LocalAiClient 组件，复位到 Idle。");
                ForceResetToIdle("MissingLocalAiClient");
                return;
            }

            localAiClient.RequestPhoto(
                cleanJpeg,
                CurrentIpId,
                CurrentStyle,
                arFallbackPng,
                _currentQuote,
                photoResp =>
                {
                    if (capturedToken != _sessionToken || CurrentState != BoothState.Generating)
                    {
                        if (photoResp != null && photoResp.ResultTexture != null)
                        {
                            Destroy(photoResp.ResultTexture);
                        }

                        return;
                    }

                    EnterResult(photoResp);
                });
        }

        private void EnterResult(PhotoResponse photoResp)
        {
            CurrentState = BoothState.Result;
            _stateEnterRealtime = Time.realtimeSinceStartup;

            if (_lastResultTexture != null && (photoResp == null || photoResp.ResultTexture != _lastResultTexture))
            {
                Destroy(_lastResultTexture);
                _lastResultTexture = null;
            }

            if (photoResp != null)
            {
                _lastResultTexture = photoResp.ResultTexture;
            }

            characterController?.PlayCheer();
            waitingEffectUI?.ShowResult(photoResp);

            if (hardwareAndPrintBridge != null && photoResp != null)
            {
                hardwareAndPrintBridge.NotifyOrWritePrintJob(photoResp, out string photoPath, out string metaPath);
                Debug.Log($"[BoothStateMachine] 进入 Result | fallback={photoResp.is_fallback} | 06输出={photoPath}");
            }
            else
            {
                Debug.Log("[BoothStateMachine] 进入 Result");
            }

            OnStateChanged?.Invoke(CurrentState);
        }

        private void UpdateStateTimers()
        {
            float now = Time.realtimeSinceStartup;

            switch (CurrentState)
            {
                case BoothState.Dialogue:
                    if (_dialogueAudioStarted && characterController != null && !characterController.IsSpeaking && now >= _stateEnterRealtime + 2.0f)
                    {
                        _dialogueAudioStarted = false;
                        _dialogueReadyToAdvanceAt = Mathf.Min(_dialogueReadyToAdvanceAt, now + 0.8f);
                    }

                    if (now >= _dialogueReadyToAdvanceAt)
                    {
                        EnterPhotoReady();
                    }
                    break;

                case BoothState.PhotoReady:
                    if (webcamAndMediaPipe != null && waitingEffectUI != null && !waitingEffectUI.IsCountdownRunning)
                    {
                        waitingEffectUI.UpdateGestureProgress(webcamAndMediaPipe.GestureHoldProgress);
                    }
                    break;

                case BoothState.Result:
                    if (now - _stateEnterRealtime >= resultDisplaySeconds)
                    {
                        ForceResetToIdle("ResultTimeoutAutoReturn");
                    }
                    break;
            }
        }

        private void UpdateWatchdog()
        {
            if (CurrentState == BoothState.Idle)
            {
                return;
            }

            float elapsed = Time.realtimeSinceStartup - _stateEnterRealtime;
            float maxSeconds = GetWatchdogLimit(CurrentState);
            if (elapsed > maxSeconds)
            {
                Debug.LogWarning($"[BoothStateMachine] 看门狗触发：状态 {CurrentState} 停留 {elapsed:0.1f}s > {maxSeconds:0.1f}s，强制复位到 Idle。");
                ForceResetToIdle($"Watchdog:{CurrentState}");
            }
        }

        private float GetWatchdogLimit(BoothState state)
        {
            switch (state)
            {
                case BoothState.Dialogue: return Mathf.Max(10f, dialogueWatchdogSeconds);
                case BoothState.PhotoReady: return Mathf.Max(15f, photoReadyWatchdogSeconds);
                case BoothState.Generating: return Mathf.Max(20f, generatingWatchdogSeconds);
                case BoothState.Result: return Mathf.Max(10f, resultWatchdogSeconds);
                default: return 60f;
            }
        }

        private void HandleDebugHotkeys()
        {
            if (WasKeyPressedThisFrame(KeyCode.R))
            {
                ForceResetToIdle("Hotkey:R");
                return;
            }

            if (WasKeyPressedThisFrame(KeyCode.Tab))
            {
                ToggleStyle();
            }

            if (WasKeyPressedThisFrame(KeyCode.Space))
            {
                if (CurrentState == BoothState.Result)
                {
                    ForceResetToIdle("Hotkey:SpaceNext");
                }
                else
                {
                    TriggerKnock(null, "Hotkey:Space");
                }
            }

            if (WasKeyPressedThisFrame(KeyCode.P))
            {
                TriggerShutterCountdown();
            }

            for (int i = 0; i < LocalAiClient.DefaultIpIds.Length; i++)
            {
                KeyCode alphaKey = KeyCode.Alpha1 + i;
                KeyCode keypadKey = KeyCode.Keypad1 + i;
                if (WasKeyPressedThisFrame(alphaKey) || WasKeyPressedThisFrame(keypadKey))
                {
                    string chosenIp = LocalAiClient.DefaultIpIds[i];
                    if (CurrentState == BoothState.PhotoReady)
                    {
                        CurrentIpId = chosenIp;
                        EnterPhotoReady();
                    }
                    else
                    {
                        TriggerKnock(chosenIp, $"Hotkey:{i + 1}");
                    }

                    break;
                }
            }
        }

        private string PickNextRandomIpId()
        {
            string[] ids = LocalAiClient.DefaultIpIds;
            if (ids.Length <= 1)
            {
                return ids[0];
            }

            string picked = ids[UnityEngine.Random.Range(0, ids.Length)];
            if (picked == _lastRandomIpId)
            {
                int idx = Array.IndexOf(ids, picked);
                picked = ids[(idx + 1) % ids.Length];
            }

            _lastRandomIpId = picked;
            return picked;
        }

        private void SubscribeEvents()
        {
            if (hardwareAndPrintBridge != null)
            {
                hardwareAndPrintBridge.OnPhysicalKnock += HandlePhysicalKnock;
            }

            if (webcamAndMediaPipe != null)
            {
                webcamAndMediaPipe.OnShutterGestureConfirmed += HandleShutterGestureConfirmed;
                webcamAndMediaPipe.OnPrimarySubjectUpdated += HandlePrimarySubjectUpdated;
            }

            if (waitingEffectUI != null)
            {
                waitingEffectUI.OnStartPhotoClicked += HandleUiStartPhotoClicked;
                waitingEffectUI.OnNextVisitorClicked += HandleUiNextVisitorClicked;
            }
        }

        private void UnsubscribeEvents()
        {
            if (hardwareAndPrintBridge != null)
            {
                hardwareAndPrintBridge.OnPhysicalKnock -= HandlePhysicalKnock;
            }

            if (webcamAndMediaPipe != null)
            {
                webcamAndMediaPipe.OnShutterGestureConfirmed -= HandleShutterGestureConfirmed;
                webcamAndMediaPipe.OnPrimarySubjectUpdated -= HandlePrimarySubjectUpdated;
            }

            if (waitingEffectUI != null)
            {
                waitingEffectUI.OnStartPhotoClicked -= HandleUiStartPhotoClicked;
                waitingEffectUI.OnNextVisitorClicked -= HandleUiNextVisitorClicked;
            }
        }

        private void HandlePhysicalKnock(string source) => TriggerKnock(null, source);

        private void HandleShutterGestureConfirmed()
        {
            if (CurrentState == BoothState.PhotoReady)
            {
                TriggerShutterCountdown();
            }
        }

        private void HandlePrimarySubjectUpdated(TrackedSubject subject)
        {
            if (CurrentState == BoothState.PhotoReady && characterController != null)
            {
                characterController.FollowPrimarySubject(subject);
            }
        }

        private void HandleUiStartPhotoClicked()
        {
            if (CurrentState == BoothState.Dialogue)
            {
                EnterPhotoReady();
            }
        }

        private void HandleUiNextVisitorClicked()
        {
            ForceResetToIdle("UI:NextVisitor");
        }

        private void AutoResolveReferences()
        {
            if (localAiClient == null) localAiClient = FindComponent<LocalAiClient>();
            if (webcamAndMediaPipe == null) webcamAndMediaPipe = FindComponent<WebcamAndMediaPipe>();
            if (characterController == null) characterController = FindComponent<CharacterController3D>();
            if (waitingEffectUI == null) waitingEffectUI = FindComponent<WaitingEffectUI>();
            if (hardwareAndPrintBridge == null) hardwareAndPrintBridge = FindComponent<HardwareAndPrintBridge>();
            if (arCamera == null) arCamera = Camera.main;
        }

        private T FindComponent<T>() where T : Component
        {
            T local = GetComponent<T>();
            if (local != null)
            {
                return local;
            }

#if UNITY_2023_1_OR_NEWER
            return FindFirstObjectByType<T>();
#else
            return FindObjectOfType<T>();
#endif
        }

        /// <summary>
        /// Supports Unity 6 New Input System and Legacy Input Manager seamlessly without runtime exceptions.
        /// </summary>
        private static bool WasKeyPressedThisFrame(KeyCode keyCode)
        {
#if ENABLE_INPUT_SYSTEM
            Keyboard kb = Keyboard.current;
            if (kb != null)
            {
                switch (keyCode)
                {
                    case KeyCode.Space: return kb.spaceKey.wasPressedThisFrame;
                    case KeyCode.Tab: return kb.tabKey.wasPressedThisFrame;
                    case KeyCode.P: return kb.pKey.wasPressedThisFrame;
                    case KeyCode.R: return kb.rKey.wasPressedThisFrame;
                    case KeyCode.Alpha1: return kb.digit1Key.wasPressedThisFrame;
                    case KeyCode.Alpha2: return kb.digit2Key.wasPressedThisFrame;
                    case KeyCode.Alpha3: return kb.digit3Key.wasPressedThisFrame;
                    case KeyCode.Alpha4: return kb.digit4Key.wasPressedThisFrame;
                    case KeyCode.Alpha5: return kb.digit5Key.wasPressedThisFrame;
                    case KeyCode.Alpha6: return kb.digit6Key.wasPressedThisFrame;
                    case KeyCode.Keypad1: return kb.numpad1Key.wasPressedThisFrame;
                    case KeyCode.Keypad2: return kb.numpad2Key.wasPressedThisFrame;
                    case KeyCode.Keypad3: return kb.numpad3Key.wasPressedThisFrame;
                    case KeyCode.Keypad4: return kb.numpad4Key.wasPressedThisFrame;
                    case KeyCode.Keypad5: return kb.numpad5Key.wasPressedThisFrame;
                    case KeyCode.Keypad6: return kb.numpad6Key.wasPressedThisFrame;
                }
            }
#endif

#if ENABLE_LEGACY_INPUT_MANAGER
            return Input.GetKeyDown(keyCode);
#else
            return false;
#endif
        }
    }
}
