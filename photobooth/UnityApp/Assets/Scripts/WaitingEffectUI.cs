using System;
using System.Collections;
using UnityEngine;
using UnityEngine.UI;

namespace QingdaoDoorHouse
{
    /// <summary>
    /// Full-screen booth UI controller:
    /// - Idle / Dialogue / PhotoReady (3-2-1 countdown) / Generating (black-line scan animation + witty subtitles) / Result (photo + QR slot + compliance footer)
    /// - Null-safe for rapid prototyping: works with full UGUI Canvas wiring AND includes a toggleable fallback HUD for instant verification.
    /// </summary>
    public class WaitingEffectUI : MonoBehaviour
    {
        [Header("State Panels (Optional Canvas Roots)")]
        [SerializeField] private GameObject idlePanel;
        [SerializeField] private GameObject dialoguePanel;
        [SerializeField] private GameObject photoReadyPanel;
        [SerializeField] private GameObject generatingPanel;
        [SerializeField] private GameObject resultPanel;

        [Header("Idle & Global Status UI")]
        [SerializeField] private Text idlePromptText;
        [SerializeField] private Text styleBadgeText;

        [Header("Dialogue UI")]
        [SerializeField] private Text dialogueIpTitleText;
        [SerializeField] private Text dialogueBubbleText;
        [SerializeField] private Text dialogueSafetyTipText;
        [SerializeField] private Button startPhotoButton;

        [Header("PhotoReady & 3-2-1 Countdown UI")]
        [SerializeField] private Text photoReadyHintText;
        [SerializeField] private Image gestureProgressFill;
        [SerializeField] private Text countdownText;

        [Header("Generating (8-12s Black-Line Scan + Subtitles, Never Plain Spinner)")]
        [SerializeField] private RawImage capturedPreviewImage;
        [SerializeField] private RawImage sketchOutlineOverlayImage;
        [SerializeField] private RectTransform scanLineBar;
        [SerializeField] private Text waitingSubtitleText;
        [SerializeField] private float scanCycleSeconds = 2.4f;
        [SerializeField] private float subtitleSwitchSeconds = 2.6f;
        [SerializeField] private string[] waitingSubtitles =
        {
            "号外号外！小纬正在连夜赶印你的专属头条……",
            "别眨眼，粗黑线漫画笔正在把青岛小 IP 画进你的照片里！",
            "热敏墨水就位，马上吐出你的《城市号外》——文旅互动纪念，非新闻报道！",
            "报童小纬提醒：站稳脚印，破次元合影马上送达大屏！"
        };

        [Header("Result & Compliance Footer UI")]
        [SerializeField] private RawImage resultPhotoImage;
        [SerializeField] private Text resultQuoteText;
        [SerializeField] private Text resultIpHeaderText;
        [SerializeField] private RawImage qrCodeImage;
        [SerializeField] private Text qrHintText;
        [SerializeField] private Text complianceFooterText;
        [SerializeField] private GameObject seagullSafetyBannerRoot;
        [SerializeField] private Text seagullSafetyBannerText;
        [SerializeField] private Button nextVisitorButton;

        [Header("Fallback OnGUI HUD (Great for Day-1 Testing Before Canvas Wiring)")]
        [SerializeField] private bool showFallbackHudWhenCanvasUnwired = true;
        [SerializeField] private bool alwaysShowMiniDebugBar = false;

        public event Action OnStartPhotoClicked;
        public event Action OnNextVisitorClicked;

        public bool IsCountdownRunning => _countdownCoroutine != null;
        public float ScanProgress01 => _scanProgress01;

        private Coroutine _countdownCoroutine;
        private bool _isGeneratingActive;
        private float _scanTimer;
        private float _scanProgress01;
        private float _subtitleTimer;
        private int _subtitleIndex;

        private Texture2D _capturedPreviewTexture;
        private Texture2D _proceduralOutlineTexture;
        private Texture2D _currentResultTexture;

        private string _hudStateLabel = "Idle";
        private string _hudStyleLabel = "2D 粗黑线涂鸦";
        private string _hudHeaderText = "青岛敲门屋 · 红砖门";
        private string _hudBodyText = "敲敲门，看看今天谁在家（按 Space 模拟敲门，1-6 选 IP，Tab 切画风）";
        private string _hudCountdownLabel = string.Empty;
        private string _hudSafetyTip = string.Empty;
        private string _hudFooterText = LocalAiClient.DisclaimerText + " · " + LocalAiClient.AiLabelText;
        private float _hudGestureProgress;

        private void Awake()
        {
            if (startPhotoButton != null)
            {
                startPhotoButton.onClick.AddListener(HandleStartPhotoButton);
            }

            if (nextVisitorButton != null)
            {
                nextVisitorButton.onClick.AddListener(HandleNextVisitorButton);
            }

            EnsureProceduralOutlineTexture();
            ApplyComplianceFooter(false, string.Empty);
        }

        private void Update()
        {
            if (!_isGeneratingActive)
            {
                return;
            }

            UpdateGeneratingAnimation(Time.deltaTime);
        }

        private void OnDestroy()
        {
            if (startPhotoButton != null)
            {
                startPhotoButton.onClick.RemoveListener(HandleStartPhotoButton);
            }

            if (nextVisitorButton != null)
            {
                nextVisitorButton.onClick.RemoveListener(HandleNextVisitorButton);
            }

            ReleaseRuntimeTexture(ref _capturedPreviewTexture);
            ReleaseRuntimeTexture(ref _proceduralOutlineTexture);
        }

        public void ShowIdle(string style)
        {
            CancelCountdown();
            _isGeneratingActive = false;
            SetActivePanel(idlePanel);
            UpdateStyleBadge(style);

            string prompt = "敲敲门，看看今天谁在家？（按 Space 敲门 / 1-6 指定青岛 IP / Tab 切换画风）";
            SetText(idlePromptText, prompt);
            ApplyComplianceFooter(false, string.Empty);

            _hudStateLabel = "Idle (待机)";
            _hudHeaderText = "青岛老城红砖门屋";
            _hudBodyText = prompt;
            _hudCountdownLabel = string.Empty;
            _hudGestureProgress = 0f;
        }

        public void ShowDialogue(TalkResponse talk, string style)
        {
            CancelCountdown();
            _isGeneratingActive = false;
            SetActivePanel(dialoguePanel);
            UpdateStyleBadge(style);

            string ipName = talk != null && !string.IsNullOrEmpty(talk.ip_name) ? talk.ip_name : "青岛小 IP";
            string landmark = talk != null && !string.IsNullOrEmpty(talk.landmark) ? talk.landmark : "青岛老城";
            string speech = talk != null && !string.IsNullOrEmpty(talk.speech_text) ? talk.speech_text : "欢迎来到青岛红砖门屋！";
            bool isAbai = talk != null && string.Equals(talk.ip_id, "abai", StringComparison.OrdinalIgnoreCase);
            string safetyTip = isAbai
                ? (!string.IsNullOrEmpty(talk.safety_tip) ? talk.safety_tip : LocalAiClient.SeagullSafetyTip)
                : (talk != null ? talk.safety_tip : string.Empty);

            SetText(dialogueIpTitleText, $"{ipName} · {landmark}");
            SetText(dialogueBubbleText, speech);

            if (dialogueSafetyTipText != null)
            {
                bool showTip = !string.IsNullOrEmpty(safetyTip);
                dialogueSafetyTipText.gameObject.SetActive(showTip);
                if (showTip)
                {
                    dialogueSafetyTipText.text = safetyTip;
                }
            }

            ApplyComplianceFooter(isAbai, safetyTip);

            _hudStateLabel = "Dialogue (开门对话)";
            _hudHeaderText = $"{ipName} · {landmark}";
            _hudBodyText = speech;
            _hudCountdownLabel = string.Empty;
        }

        public void ShowPhotoReady(string ipName, string ipId, string style)
        {
            CancelCountdown();
            _isGeneratingActive = false;
            SetActivePanel(photoReadyPanel);
            UpdateStyleBadge(style);

            string hint = $"和「{ipName}」破次元合影！站上脚印，举手或比耶保持 0.8 秒自动倒计时（或按 P / Space 快门）";
            SetText(photoReadyHintText, hint);
            SetText(countdownText, string.Empty);
            UpdateGestureProgress(0f);

            bool isAbai = string.Equals(ipId, "abai", StringComparison.OrdinalIgnoreCase);
            ApplyComplianceFooter(isAbai, isAbai ? LocalAiClient.SeagullSafetyTip : string.Empty);

            _hudStateLabel = "PhotoReady (AR 准备)";
            _hudHeaderText = $"AR 合影准备 · {ipName}";
            _hudBodyText = hint;
            _hudCountdownLabel = string.Empty;
        }

        public void UpdateGestureProgress(float progress01)
        {
            _hudGestureProgress = Mathf.Clamp01(progress01);
            if (gestureProgressFill != null)
            {
                gestureProgressFill.fillAmount = _hudGestureProgress;
            }
        }

        public void StartCountdown(int seconds, Action onCompleted)
        {
            CancelCountdown();
            _countdownCoroutine = StartCoroutine(CountdownRoutine(Mathf.Max(1, seconds), onCompleted));
        }

        public void CancelCountdown()
        {
            if (_countdownCoroutine != null)
            {
                StopCoroutine(_countdownCoroutine);
                _countdownCoroutine = null;
            }

            if (countdownText != null)
            {
                countdownText.text = string.Empty;
                countdownText.transform.localScale = Vector3.one;
            }

            _hudCountdownLabel = string.Empty;
        }

        public void ShowGenerating(byte[] capturedPhotoBytes, string ipName, string ipId, string style)
        {
            CancelCountdown();
            SetActivePanel(generatingPanel);
            UpdateStyleBadge(style);

            _isGeneratingActive = true;
            _scanTimer = 0f;
            _scanProgress01 = 0f;
            _subtitleTimer = 0f;
            _subtitleIndex = 0;

            LoadCapturedPreview(capturedPhotoBytes);
            EnsureProceduralOutlineTexture();

            if (sketchOutlineOverlayImage != null)
            {
                sketchOutlineOverlayImage.texture = _proceduralOutlineTexture;
                sketchOutlineOverlayImage.color = Color.white;
            }

            string initialSubtitle = GetCurrentWaitingSubtitle();
            SetText(waitingSubtitleText, initialSubtitle);

            bool isAbai = string.Equals(ipId, "abai", StringComparison.OrdinalIgnoreCase);
            ApplyComplianceFooter(isAbai, isAbai ? LocalAiClient.SeagullSafetyTip : string.Empty);

            _hudStateLabel = "Generating (粗黑线描边绘制中)";
            _hudHeaderText = $"正在把「{ipName}」画进你的照片…";
            _hudBodyText = initialSubtitle;
            _hudCountdownLabel = string.Empty;
        }

        public void ShowResult(PhotoResponse photoResult)
        {
            CancelCountdown();
            _isGeneratingActive = false;
            SetActivePanel(resultPanel);

            if (photoResult == null)
            {
                return;
            }

            UpdateStyleBadge(photoResult.style);

            _currentResultTexture = photoResult.ResultTexture;
            if (resultPhotoImage != null && _currentResultTexture != null)
            {
                resultPhotoImage.texture = _currentResultTexture;
            }

            string fallbackTag = photoResult.is_fallback ? " · 极速同框版" : string.Empty;
            string header = $"《城市号外》· {photoResult.ip_name}（{photoResult.landmark}）{fallbackTag}";
            SetText(resultIpHeaderText, header);
            SetText(resultQuoteText, string.IsNullOrEmpty(photoResult.quote) ? string.Empty : $"「{photoResult.quote}」");
            SetText(qrHintText, "右下角扫码保存彩图 · 拍报机同步印制黑白号外");

            bool isAbai = string.Equals(photoResult.ip_id, "abai", StringComparison.OrdinalIgnoreCase);
            string safetyTip = !string.IsNullOrEmpty(photoResult.safety_tip)
                ? photoResult.safety_tip
                : (isAbai ? LocalAiClient.SeagullSafetyTip : string.Empty);

            string disclaimer = !string.IsNullOrEmpty(photoResult.disclaimer)
                ? photoResult.disclaimer
                : LocalAiClient.DisclaimerText;
            string aiLabel = !string.IsNullOrEmpty(photoResult.ai_label)
                ? photoResult.ai_label
                : LocalAiClient.AiLabelText;

            ApplyComplianceFooter(isAbai, safetyTip, disclaimer, aiLabel);

            _hudStateLabel = "Result (成片展示与打印)";
            _hudHeaderText = header;
            _hudBodyText = $"金句：{photoResult.quote}";
            _hudCountdownLabel = string.Empty;
        }

        public void UpdateStyleBadge(string style)
        {
            bool is3D = string.Equals(style, LocalAiClient.StylePlush3D, StringComparison.OrdinalIgnoreCase);
            _hudStyleLabel = is3D ? "画风 B：3D 潮玩毛绒盲盒" : "画风 A：2D 粗黑线涂鸦";
            SetText(styleBadgeText, _hudStyleLabel);
        }

        public void SetQrCodeTexture(Texture2D qrTexture)
        {
            if (qrCodeImage != null)
            {
                qrCodeImage.texture = qrTexture;
                qrCodeImage.enabled = qrTexture != null;
            }
        }

        private IEnumerator CountdownRoutine(int seconds, Action onCompleted)
        {
            for (int current = seconds; current >= 1; current--)
            {
                string label = current.ToString();
                _hudCountdownLabel = label;
                SetText(countdownText, label);

                float elapsed = 0f;
                while (elapsed < 1f)
                {
                    elapsed += Time.deltaTime;
                    if (countdownText != null)
                    {
                        float pulse = Mathf.Lerp(1.45f, 1.0f, Mathf.Clamp01(elapsed * 2.5f));
                        countdownText.transform.localScale = Vector3.one * pulse;
                    }

                    yield return null;
                }
            }

            _hudCountdownLabel = "咔嚓!";
            SetText(countdownText, "咔嚓!");
            yield return new WaitForSeconds(0.12f);

            _countdownCoroutine = null;
            _hudCountdownLabel = string.Empty;
            SetText(countdownText, string.Empty);
            onCompleted?.Invoke();
        }

        private void UpdateGeneratingAnimation(float deltaTime)
        {
            float cycle = Mathf.Max(0.8f, scanCycleSeconds);
            _scanTimer += deltaTime;
            _scanProgress01 = Mathf.PingPong(_scanTimer / cycle, 1f);

            // Sweep black-ink scan line across the captured photo
            if (scanLineBar != null)
            {
                RectTransform parentRect = scanLineBar.parent as RectTransform;
                if (parentRect != null)
                {
                    float halfH = parentRect.rect.height * 0.5f;
                    float y = Mathf.Lerp(halfH, -halfH, _scanProgress01);
                    Vector2 anchored = scanLineBar.anchoredPosition;
                    anchored.y = y;
                    scanLineBar.anchoredPosition = anchored;
                }
            }

            // Reveal bold black-line comic border progressively
            if (sketchOutlineOverlayImage != null)
            {
                float alpha = Mathf.Lerp(0.45f, 1.0f, _scanProgress01);
                sketchOutlineOverlayImage.color = new Color(1f, 1f, 1f, alpha);
            }

            // Rotate witty subtitles from 报童小纬
            _subtitleTimer += deltaTime;
            if (_subtitleTimer >= Mathf.Max(1.0f, subtitleSwitchSeconds))
            {
                _subtitleTimer = 0f;
                if (waitingSubtitles != null && waitingSubtitles.Length > 0)
                {
                    _subtitleIndex = (_subtitleIndex + 1) % waitingSubtitles.Length;
                    string sub = GetCurrentWaitingSubtitle();
                    SetText(waitingSubtitleText, sub);
                    _hudBodyText = sub;
                }
            }
        }

        private string GetCurrentWaitingSubtitle()
        {
            if (waitingSubtitles == null || waitingSubtitles.Length == 0)
            {
                return "号外号外！小纬正在连夜赶印你的专属头条……";
            }

            return waitingSubtitles[_subtitleIndex % waitingSubtitles.Length];
        }

        private void ApplyComplianceFooter(
            bool isAbai,
            string safetyTip,
            string disclaimer = LocalAiClient.DisclaimerText,
            string aiLabel = LocalAiClient.AiLabelText)
        {
            string resolvedDisclaimer = string.IsNullOrWhiteSpace(disclaimer) ? LocalAiClient.DisclaimerText : disclaimer;
            string resolvedAiLabel = string.IsNullOrWhiteSpace(aiLabel) ? LocalAiClient.AiLabelText : aiLabel;
            string resolvedTip = !string.IsNullOrWhiteSpace(safetyTip)
                ? safetyTip
                : (isAbai ? LocalAiClient.SeagullSafetyTip : string.Empty);

            _hudSafetyTip = resolvedTip;
            _hudFooterText = string.IsNullOrEmpty(resolvedTip)
                ? $"{resolvedDisclaimer}  |  {resolvedAiLabel}"
                : $"{resolvedDisclaimer}  |  {resolvedAiLabel}  |  {resolvedTip}";

            SetText(complianceFooterText, _hudFooterText);

            if (seagullSafetyBannerRoot != null)
            {
                seagullSafetyBannerRoot.SetActive(!string.IsNullOrEmpty(resolvedTip));
            }

            SetText(seagullSafetyBannerText, resolvedTip);
        }

        private void LoadCapturedPreview(byte[] rawBytes)
        {
            ReleaseRuntimeTexture(ref _capturedPreviewTexture);

            if (rawBytes == null || rawBytes.Length == 0)
            {
                return;
            }

            _capturedPreviewTexture = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            if (!ImageConversion.LoadImage(_capturedPreviewTexture, rawBytes, false))
            {
                ReleaseRuntimeTexture(ref _capturedPreviewTexture);
                return;
            }

            if (capturedPreviewImage != null)
            {
                capturedPreviewImage.texture = _capturedPreviewTexture;
            }
        }

        /// <summary>
        /// Procedurally builds a crisp bold black-line comic frame + corner ink ticks overlay
        /// so the waiting scan effect works immediately without external shader/sprite assets.
        /// </summary>
        private void EnsureProceduralOutlineTexture()
        {
            if (_proceduralOutlineTexture != null)
            {
                return;
            }

            const int size = 256;
            _proceduralOutlineTexture = new Texture2D(size, size, TextureFormat.RGBA32, false);
            Color32[] pixels = new Color32[size * size];
            Color32 clear = new Color32(0, 0, 0, 0);
            Color32 ink = new Color32(20, 20, 20, 235);

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    bool outerBorder = x < 10 || x >= size - 10 || y < 10 || y >= size - 10;
                    bool innerTick =
                        (x >= 18 && x < 54 && (y >= 18 && y < 24 || y >= size - 24 && y < size - 18)) ||
                        (x >= size - 54 && x < size - 18 && (y >= 18 && y < 24 || y >= size - 24 && y < size - 18)) ||
                        (y >= 18 && y < 54 && (x >= 18 && x < 24 || x >= size - 24 && x < size - 18)) ||
                        (y >= size - 54 && y < size - 18 && (x >= 18 && x < 24 || x >= size - 24 && x < size - 18));
                    pixels[y * size + x] = (outerBorder || innerTick) ? ink : clear;
                }
            }

            _proceduralOutlineTexture.SetPixels32(pixels);
            _proceduralOutlineTexture.Apply(false, false);
        }

        private void SetActivePanel(GameObject target)
        {
            SetObjectActive(idlePanel, idlePanel != null && idlePanel == target);
            SetObjectActive(dialoguePanel, dialoguePanel != null && dialoguePanel == target);
            SetObjectActive(photoReadyPanel, photoReadyPanel != null && photoReadyPanel == target);
            SetObjectActive(generatingPanel, generatingPanel != null && generatingPanel == target);
            SetObjectActive(resultPanel, resultPanel != null && resultPanel == target);
        }

        private bool HasAnyWiredPanel()
        {
            return idlePanel != null ||
                   dialoguePanel != null ||
                   photoReadyPanel != null ||
                   generatingPanel != null ||
                   resultPanel != null;
        }

        private void HandleStartPhotoButton() => OnStartPhotoClicked?.Invoke();
        private void HandleNextVisitorButton() => OnNextVisitorClicked?.Invoke();

        private static void SetObjectActive(GameObject go, bool active)
        {
            if (go != null)
            {
                go.SetActive(active);
            }
        }

        private static void SetText(Text target, string value)
        {
            if (target != null)
            {
                target.text = value ?? string.Empty;
            }
        }

        private static void ReleaseRuntimeTexture(ref Texture2D tex)
        {
            if (tex != null)
            {
                Destroy(tex);
                tex = null;
            }
        }

        private void OnGUI()
        {
            bool shouldDraw = alwaysShowMiniDebugBar || (showFallbackHudWhenCanvasUnwired && !HasAnyWiredPanel());
            if (!shouldDraw)
            {
                return;
            }

            float w = Screen.width;
            float h = Screen.height;

            GUIStyle headerStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = Mathf.Clamp(Mathf.RoundToInt(h * 0.030f), 18, 36),
                fontStyle = FontStyle.Bold,
                alignment = TextAnchor.MiddleCenter,
                wordWrap = true
            };
            headerStyle.normal.textColor = Color.white;

            GUIStyle bodyStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = Mathf.Clamp(Mathf.RoundToInt(h * 0.024f), 15, 28),
                alignment = TextAnchor.MiddleCenter,
                wordWrap = true
            };
            bodyStyle.normal.textColor = Color.white;

            GUIStyle footerStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = Mathf.Clamp(Mathf.RoundToInt(h * 0.018f), 12, 22),
                alignment = TextAnchor.MiddleCenter,
                wordWrap = true
            };
            footerStyle.normal.textColor = new Color(1f, 0.96f, 0.82f, 1f);

            // Top status bar
            GUI.Box(new Rect(16, 12, w - 32, 48), string.Empty);
            GUI.Label(new Rect(24, 16, w - 48, 40), $"[{_hudStateLabel}]  {_hudStyleLabel}  |  热键: Space敲门/推进  1-6选IP  Tab切画风  P快门  R复位", bodyStyle);

            // Center preview (Generating or Result)
            if (_isGeneratingActive && _capturedPreviewTexture != null)
            {
                float boxSize = Mathf.Min(w * 0.65f, h * 0.52f);
                Rect imgRect = new Rect((w - boxSize) * 0.5f, h * 0.16f, boxSize, boxSize);
                GUI.DrawTexture(imgRect, _capturedPreviewTexture, ScaleMode.ScaleToFit);
                if (_proceduralOutlineTexture != null)
                {
                    GUI.DrawTexture(imgRect, _proceduralOutlineTexture, ScaleMode.StretchToFill);
                }

                float scanY = imgRect.y + imgRect.height * _scanProgress01;
                Color prevColor = GUI.color;
                GUI.color = new Color(0.08f, 0.08f, 0.08f, 0.92f);
                GUI.DrawTexture(new Rect(imgRect.x, scanY, imgRect.width, 8f), Texture2D.whiteTexture);
                GUI.color = prevColor;
            }
            else if (_hudStateLabel.StartsWith("Result", StringComparison.Ordinal) && _currentResultTexture != null)
            {
                float boxW = w * 0.72f;
                float boxH = h * 0.56f;
                GUI.DrawTexture(new Rect((w - boxW) * 0.5f, h * 0.14f, boxW, boxH), _currentResultTexture, ScaleMode.ScaleToFit);

                // Bottom-right QR placeholder slot
                float qrSize = Mathf.Clamp(Mathf.Min(w, h) * 0.14f, 96f, 160f);
                Rect qrRect = new Rect(w - qrSize - 24f, h - qrSize - 84f, qrSize, qrSize);
                GUI.Box(qrRect, "扫码领图\nQR 槽位");
            }

            // Countdown huge number
            if (!string.IsNullOrEmpty(_hudCountdownLabel))
            {
                GUIStyle cdStyle = new GUIStyle(GUI.skin.label)
                {
                    fontSize = Mathf.Clamp(Mathf.RoundToInt(h * 0.14f), 64, 160),
                    fontStyle = FontStyle.Bold,
                    alignment = TextAnchor.MiddleCenter
                };
                cdStyle.normal.textColor = new Color(1f, 0.88f, 0.25f, 1f);
                GUI.Label(new Rect(0, h * 0.28f, w, h * 0.28f), _hudCountdownLabel, cdStyle);
            }

            // Subtitle / dialogue card
            Rect cardRect = new Rect(w * 0.08f, h * 0.72f, w * 0.84f, h * 0.16f);
            GUI.Box(cardRect, string.Empty);
            GUI.Label(new Rect(cardRect.x + 12, cardRect.y + 8, cardRect.width - 24, 38), _hudHeaderText, headerStyle);
            GUI.Label(new Rect(cardRect.x + 12, cardRect.y + 46, cardRect.width - 24, cardRect.height - 52), _hudBodyText, bodyStyle);

            if (_hudGestureProgress > 0.01f)
            {
                GUI.Box(new Rect(w * 0.25f, h * 0.68f, w * 0.50f * _hudGestureProgress, 14f), string.Empty);
            }

            // Fixed compliance footer bar
            Rect footerRect = new Rect(0, h - 46, w, 42);
            GUI.Box(footerRect, string.Empty);
            GUI.Label(footerRect, _hudFooterText, footerStyle);
        }
    }
}
