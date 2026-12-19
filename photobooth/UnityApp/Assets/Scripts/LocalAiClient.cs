using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace QingdaoDoorHouse
{
    [Serializable]
    public class IpReadyStatus
    {
        public string ip_name;
        public string landmark;
        public bool ref_ready;
        public bool audio_ready;
        public string audio_url;
        public bool fallback_photo_ready;
    }

    [Serializable]
    public class ReadyIpsMap
    {
        public IpReadyStatus azhu;
        public IpReadyStatus laozhou;
        public IpReadyStatus maiya;
        public IpReadyStatus abai;
        public IpReadyStatus xuanqing;
        public IpReadyStatus zhanggui;

        public IpReadyStatus GetById(string ipId)
        {
            switch (ipId)
            {
                case "azhu": return azhu;
                case "laozhou": return laozhou;
                case "maiya": return maiya;
                case "abai": return abai;
                case "xuanqing": return xuanqing;
                case "zhanggui": return zhanggui;
                default: return null;
            }
        }
    }

    [Serializable]
    public class TimeoutConfig
    {
        public float talk;
        public float photo;
    }

    [Serializable]
    public class HealthResponse
    {
        public string status;
        public string provider;
        public ReadyIpsMap ready_ips;
        public TimeoutConfig timeouts;
        public string disclaimer;
        public string ai_label;
    }

    [Serializable]
    public class TalkResponse
    {
        public string ip_id;
        public string ip_name;
        public string landmark;
        public string speech_text;
        public string newspaper_quote;
        public string quote;
        public string audio_url;
        public bool is_fallback;
        public string fallback_reason;
        public string provider;
        public int elapsed_ms;
        public string disclaimer;
        public string ai_label;
        public string safety_tip;

        public string EffectiveQuote =>
            !string.IsNullOrEmpty(newspaper_quote) ? newspaper_quote : quote;
    }

    [Serializable]
    public class PhotoResponse
    {
        public string ip_id;
        public string ip_name;
        public string landmark;
        public string quote;
        public string style;
        public bool is_fallback;
        public string fallback_reason;
        public string provider;
        public string timestamp;
        public string disclaimer;
        public string ai_label;
        public string safety_tip;
        public int elapsed_ms;
        public string photo_url;
        public string meta_url;
        public string image_base64;

        [NonSerialized] public Texture2D ResultTexture;
        [NonSerialized] public byte[] ResultPngBytes;
        [NonSerialized] public bool ServerOfflineFallback;
    }

    [Serializable]
    public class OfflineIpProfile
    {
        public string ipId;
        public string ipName;
        public string landmark;
        [TextArea(2, 4)] public string fallbackSpeech;
        public string fallbackQuote;
        public string safetyTip;
        public AudioClip offlineAudioClip;
    }

    /// <summary>
    /// HTTP client aligned strictly with LocalAiServer/server.py:
    /// - GET  /health
    /// - POST /api/talk  (multipart/form-data: ip_id, frame; 2.5s hard fallback)
    /// - POST /api/photo (multipart/form-data: photo, ip_id, style, ar_fallback_photo, quote, response_format=json; 18s hard fallback)
    /// </summary>
    public class LocalAiClient : MonoBehaviour
    {
        public const string DisclaimerText = "文旅互动纪念，非新闻报道";
        public const string AiLabelText = "AI 创意互动合影";
        public const string SeagullSafetyTip = "道具油条，请勿投喂野生海鸥";

        public const string StyleDoodle2D = "doodle_2d";
        public const string StylePlush3D = "plush_3d";

        public static readonly string[] DefaultIpIds =
        {
            "azhu",
            "laozhou",
            "maiya",
            "abai",
            "xuanqing",
            "zhanggui"
        };

        [Header("LocalAiServer Settings")]
        [SerializeField] private string baseUrl = "http://127.0.0.1:8000";
        [SerializeField] private float healthTimeoutSeconds = 3.0f;
        [SerializeField] private float talkTimeoutSeconds = 2.5f;
        [SerializeField] private float audioDownloadTimeoutSeconds = 2.0f;
        [SerializeField] private float photoTimeoutSeconds = 18.0f;

        [Header("Offline Fallback Profiles (6 Qingdao IPs)")]
        [SerializeField] private List<OfflineIpProfile> offlineProfiles = new List<OfflineIpProfile>();

        public string BaseUrl => string.IsNullOrWhiteSpace(baseUrl)
            ? "http://127.0.0.1:8000"
            : baseUrl.TrimEnd('/');

        public float TalkTimeoutSeconds => Mathf.Max(0.5f, talkTimeoutSeconds);
        public float PhotoTimeoutSeconds => Mathf.Max(2.0f, photoTimeoutSeconds);

        private void Awake()
        {
            EnsureDefaultOfflineProfiles();
        }

        private void Reset()
        {
            offlineProfiles.Clear();
            EnsureDefaultOfflineProfiles();
        }

        public void EnsureDefaultOfflineProfiles()
        {
            var defaults = BuildDefaultOfflineProfiles();
            if (offlineProfiles == null)
            {
                offlineProfiles = new List<OfflineIpProfile>();
            }

            foreach (var def in defaults)
            {
                bool exists = false;
                for (int i = 0; i < offlineProfiles.Count; i++)
                {
                    if (offlineProfiles[i] != null && offlineProfiles[i].ipId == def.ipId)
                    {
                        exists = true;
                        break;
                    }
                }

                if (!exists)
                {
                    offlineProfiles.Add(def);
                }
            }
        }

        public OfflineIpProfile GetOfflineProfile(string ipId)
        {
            EnsureDefaultOfflineProfiles();
            string normalized = NormalizeIpId(ipId);
            for (int i = 0; i < offlineProfiles.Count; i++)
            {
                if (offlineProfiles[i] != null && offlineProfiles[i].ipId == normalized)
                {
                    return offlineProfiles[i];
                }
            }

            return offlineProfiles[0];
        }

        public static string NormalizeIpId(string ipId)
        {
            if (string.IsNullOrWhiteSpace(ipId))
            {
                return DefaultIpIds[0];
            }

            string trimmed = ipId.Trim().ToLowerInvariant();
            for (int i = 0; i < DefaultIpIds.Length; i++)
            {
                if (DefaultIpIds[i] == trimmed)
                {
                    return trimmed;
                }
            }

            return DefaultIpIds[0];
        }

        public static string NormalizeStyle(string style)
        {
            if (!string.IsNullOrWhiteSpace(style) &&
                style.Trim().Equals(StylePlush3D, StringComparison.OrdinalIgnoreCase))
            {
                return StylePlush3D;
            }

            return StyleDoodle2D;
        }

        public Coroutine CheckHealth(Action<bool, HealthResponse, string> callback)
        {
            return StartCoroutine(CheckHealthRoutine(callback));
        }

        public Coroutine RequestTalk(string ipId, byte[] optionalFrameJpeg, Action<TalkResponse, AudioClip> callback)
        {
            return StartCoroutine(RequestTalkRoutine(ipId, optionalFrameJpeg, callback));
        }

        public Coroutine DownloadAudioClip(string audioUrl, Action<AudioClip> callback)
        {
            return StartCoroutine(DownloadAudioClipRoutine(audioUrl, callback));
        }

        public Coroutine RequestPhoto(
            byte[] cleanJpeg,
            string ipId,
            string style,
            byte[] arFallbackPng,
            string quote,
            Action<PhotoResponse> callback)
        {
            return StartCoroutine(RequestPhotoRoutine(cleanJpeg, ipId, style, arFallbackPng, quote, callback));
        }

        private IEnumerator CheckHealthRoutine(Action<bool, HealthResponse, string> callback)
        {
            string url = $"{BaseUrl}/health";
            using (UnityWebRequest req = UnityWebRequest.Get(url))
            {
                req.timeout = Mathf.CeilToInt(Mathf.Max(1f, healthTimeoutSeconds));
                bool timedOut = false;
                yield return SendWithHardDeadline(req, healthTimeoutSeconds, () => timedOut = true);

                if (timedOut)
                {
                    callback?.Invoke(false, null, $"健康检查超时（>{healthTimeoutSeconds:0.0}s）");
                    yield break;
                }

                if (req.result != UnityWebRequest.Result.Success)
                {
                    callback?.Invoke(false, null, $"无法连接 {url}: {req.error}");
                    yield break;
                }

                string json = req.downloadHandler != null ? req.downloadHandler.text : string.Empty;
                try
                {
                    HealthResponse parsed = JsonUtility.FromJson<HealthResponse>(json);
                    bool ok = parsed != null && string.Equals(parsed.status, "ok", StringComparison.OrdinalIgnoreCase);
                    callback?.Invoke(ok, parsed, ok ? "ok" : $"异常响应: {json}");
                }
                catch (Exception ex)
                {
                    callback?.Invoke(false, null, $"解析 /health JSON 失败: {ex.Message}");
                }
            }
        }

        private IEnumerator RequestTalkRoutine(
            string ipId,
            byte[] optionalFrameJpeg,
            Action<TalkResponse, AudioClip> callback)
        {
            string normalizedIp = NormalizeIpId(ipId);
            OfflineIpProfile offline = GetOfflineProfile(normalizedIp);
            string url = $"{BaseUrl}/api/talk";

            WWWForm form = new WWWForm();
            form.AddField("ip_id", normalizedIp);
            if (optionalFrameJpeg != null && optionalFrameJpeg.Length > 0)
            {
                form.AddBinaryData("frame", optionalFrameJpeg, "frame.jpg", "image/jpeg");
            }

            TalkResponse talkResult = null;
            float startRealtime = Time.realtimeSinceStartup;

            using (UnityWebRequest req = UnityWebRequest.Post(url, form))
            {
                req.timeout = Mathf.CeilToInt(TalkTimeoutSeconds);
                bool timedOut = false;
                yield return SendWithHardDeadline(req, TalkTimeoutSeconds, () => timedOut = true);

                if (timedOut)
                {
                    Debug.LogWarning($"[LocalAiClient] /api/talk 超时(>{TalkTimeoutSeconds:0.0}s)，立即切换本地离线台词 ({normalizedIp})。");
                    talkResult = BuildOfflineTalkResponse(offline, $"client_timeout>{TalkTimeoutSeconds:0.0}s");
                }
                else if (req.result != UnityWebRequest.Result.Success)
                {
                    Debug.LogWarning($"[LocalAiClient] /api/talk 请求失败({req.error})，立即切换本地离线台词 ({normalizedIp})。");
                    talkResult = BuildOfflineTalkResponse(offline, $"client_network_error:{req.responseCode}");
                }
                else
                {
                    string json = req.downloadHandler != null ? req.downloadHandler.text : string.Empty;
                    try
                    {
                        talkResult = JsonUtility.FromJson<TalkResponse>(json);
                    }
                    catch (Exception ex)
                    {
                        Debug.LogWarning($"[LocalAiClient] /api/talk JSON 解析异常: {ex.Message}");
                        talkResult = null;
                    }

                    if (talkResult == null || string.IsNullOrWhiteSpace(talkResult.speech_text))
                    {
                        talkResult = BuildOfflineTalkResponse(offline, "client_invalid_json");
                    }
                    else
                    {
                        FillTalkComplianceDefaults(talkResult, offline);
                    }
                }
            }

            AudioClip resolvedClip = offline.offlineAudioClip;
            if (!string.IsNullOrWhiteSpace(talkResult.audio_url))
            {
                AudioClip downloaded = null;
                yield return DownloadAudioClipRoutine(talkResult.audio_url, clip => downloaded = clip);
                if (downloaded != null)
                {
                    resolvedClip = downloaded;
                }
            }

            if (talkResult.elapsed_ms <= 0)
            {
                talkResult.elapsed_ms = Mathf.RoundToInt((Time.realtimeSinceStartup - startRealtime) * 1000f);
            }

            callback?.Invoke(talkResult, resolvedClip);
        }

        private IEnumerator DownloadAudioClipRoutine(string audioUrl, Action<AudioClip> callback)
        {
            if (string.IsNullOrWhiteSpace(audioUrl))
            {
                callback?.Invoke(null);
                yield break;
            }

            string fullUrl = ResolveAbsoluteUrl(audioUrl);
            AudioType audioType = DetectAudioType(fullUrl);

            using (UnityWebRequest req = UnityWebRequestMultimedia.GetAudioClip(fullUrl, audioType))
            {
                req.timeout = Mathf.CeilToInt(Mathf.Max(1f, audioDownloadTimeoutSeconds));
                bool timedOut = false;
                yield return SendWithHardDeadline(req, audioDownloadTimeoutSeconds, () => timedOut = true);

                if (timedOut || req.result != UnityWebRequest.Result.Success)
                {
                    Debug.LogWarning($"[LocalAiClient] 下载音频失败或超时 ({fullUrl}): {(timedOut ? "timeout" : req.error)}");
                    callback?.Invoke(null);
                    yield break;
                }

                AudioClip clip = DownloadHandlerAudioClip.GetContent(req);
                callback?.Invoke(clip);
            }
        }

        private IEnumerator RequestPhotoRoutine(
            byte[] cleanJpeg,
            string ipId,
            string style,
            byte[] arFallbackPng,
            string quote,
            Action<PhotoResponse> callback)
        {
            string normalizedIp = NormalizeIpId(ipId);
            string normalizedStyle = NormalizeStyle(style);
            OfflineIpProfile offline = GetOfflineProfile(normalizedIp);
            string effectiveQuote = string.IsNullOrWhiteSpace(quote) ? offline.fallbackQuote : quote.Trim();

            if (cleanJpeg == null || cleanJpeg.Length == 0)
            {
                Debug.LogWarning("[LocalAiClient] cleanJpeg 为空，直接走本地 AR 兜底出图。");
                callback?.Invoke(BuildLocalArFallbackPhotoResponse(offline, normalizedStyle, arFallbackPng, cleanJpeg, effectiveQuote, "empty_clean_jpeg"));
                yield break;
            }

            string url = $"{BaseUrl}/api/photo";
            WWWForm form = new WWWForm();
            form.AddBinaryData("photo", cleanJpeg, "photo.jpg", "image/jpeg");
            form.AddField("ip_id", normalizedIp);
            form.AddField("style", normalizedStyle);
            if (arFallbackPng != null && arFallbackPng.Length > 0)
            {
                form.AddBinaryData("ar_fallback_photo", arFallbackPng, "ar_fallback.png", "image/png");
            }

            form.AddField("quote", effectiveQuote);
            form.AddField("response_format", "json");

            float startRealtime = Time.realtimeSinceStartup;

            using (UnityWebRequest req = UnityWebRequest.Post(url, form))
            {
                req.timeout = Mathf.CeilToInt(PhotoTimeoutSeconds);
                bool timedOut = false;
                yield return SendWithHardDeadline(req, PhotoTimeoutSeconds, () => timedOut = true);

                if (timedOut)
                {
                    Debug.LogWarning($"[LocalAiClient] /api/photo 超时(>{PhotoTimeoutSeconds:0.0}s)，0秒切换本地 AR 抓拍兜底 ({normalizedIp})。");
                    callback?.Invoke(BuildLocalArFallbackPhotoResponse(
                        offline,
                        normalizedStyle,
                        arFallbackPng,
                        cleanJpeg,
                        effectiveQuote,
                        $"client_timeout>{PhotoTimeoutSeconds:0.0}s"));
                    yield break;
                }

                if (req.result != UnityWebRequest.Result.Success)
                {
                    Debug.LogWarning($"[LocalAiClient] /api/photo 请求失败({req.error})，0秒切换本地 AR 抓拍兜底 ({normalizedIp})。");
                    callback?.Invoke(BuildLocalArFallbackPhotoResponse(
                        offline,
                        normalizedStyle,
                        arFallbackPng,
                        cleanJpeg,
                        effectiveQuote,
                        $"client_network_error:{req.responseCode}"));
                    yield break;
                }

                string json = req.downloadHandler != null ? req.downloadHandler.text : string.Empty;
                PhotoResponse parsed = null;
                try
                {
                    parsed = JsonUtility.FromJson<PhotoResponse>(json);
                }
                catch (Exception ex)
                {
                    Debug.LogWarning($"[LocalAiClient] /api/photo JSON 解析失败: {ex.Message}");
                }

                if (parsed == null || string.IsNullOrWhiteSpace(parsed.image_base64))
                {
                    callback?.Invoke(BuildLocalArFallbackPhotoResponse(
                        offline,
                        normalizedStyle,
                        arFallbackPng,
                        cleanJpeg,
                        effectiveQuote,
                        "client_missing_image_base64"));
                    yield break;
                }

                byte[] decodedBytes = null;
                Texture2D decodedTex = null;
                try
                {
                    decodedBytes = Convert.FromBase64String(parsed.image_base64);
                    decodedTex = DecodeTexture(decodedBytes);
                }
                catch (Exception ex)
                {
                    Debug.LogWarning($"[LocalAiClient] 解码 image_base64 失败: {ex.Message}");
                }

                if (decodedTex == null)
                {
                    callback?.Invoke(BuildLocalArFallbackPhotoResponse(
                        offline,
                        normalizedStyle,
                        arFallbackPng,
                        cleanJpeg,
                        effectiveQuote,
                        "client_image_decode_failed"));
                    yield break;
                }

                FillPhotoComplianceDefaults(parsed, offline, normalizedStyle, effectiveQuote);
                parsed.ResultPngBytes = decodedBytes;
                parsed.ResultTexture = decodedTex;
                parsed.ServerOfflineFallback = false;
                if (parsed.elapsed_ms <= 0)
                {
                    parsed.elapsed_ms = Mathf.RoundToInt((Time.realtimeSinceStartup - startRealtime) * 1000f);
                }

                callback?.Invoke(parsed);
            }
        }

        private static IEnumerator SendWithHardDeadline(
            UnityWebRequest req,
            float deadlineSeconds,
            Action onTimedOut)
        {
            float deadline = Time.realtimeSinceStartup + Mathf.Max(0.5f, deadlineSeconds);
            UnityWebRequestAsyncOperation op = req.SendWebRequest();
            while (!op.isDone)
            {
                if (Time.realtimeSinceStartup >= deadline)
                {
                    onTimedOut?.Invoke();
                    req.Abort();
                    yield break;
                }

                yield return null;
            }
        }

        private string ResolveAbsoluteUrl(string pathOrUrl)
        {
            if (pathOrUrl.StartsWith("http://", StringComparison.OrdinalIgnoreCase) ||
                pathOrUrl.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
            {
                return pathOrUrl;
            }

            if (pathOrUrl.StartsWith("/"))
            {
                return BaseUrl + pathOrUrl;
            }

            return BaseUrl + "/" + pathOrUrl;
        }

        public static AudioType DetectAudioType(string url)
        {
            if (string.IsNullOrWhiteSpace(url))
            {
                return AudioType.UNKNOWN;
            }

            string clean = url.Split('?')[0].ToLowerInvariant();
            if (clean.EndsWith(".mp3"))
            {
                return AudioType.MPEG;
            }

            if (clean.EndsWith(".wav"))
            {
                return AudioType.WAV;
            }

            if (clean.EndsWith(".ogg"))
            {
                return AudioType.OGGVORBIS;
            }

            return AudioType.UNKNOWN;
        }

        private static TalkResponse BuildOfflineTalkResponse(OfflineIpProfile profile, string reason)
        {
            return new TalkResponse
            {
                ip_id = profile.ipId,
                ip_name = profile.ipName,
                landmark = profile.landmark,
                speech_text = profile.fallbackSpeech,
                newspaper_quote = profile.fallbackQuote,
                quote = profile.fallbackQuote,
                audio_url = string.Empty,
                is_fallback = true,
                fallback_reason = reason,
                provider = "unity_offline",
                elapsed_ms = 0,
                disclaimer = DisclaimerText,
                ai_label = AiLabelText,
                safety_tip = profile.ipId == "abai" ? SeagullSafetyTip : profile.safetyTip
            };
        }

        private static PhotoResponse BuildLocalArFallbackPhotoResponse(
            OfflineIpProfile profile,
            string style,
            byte[] arFallbackPng,
            byte[] cleanJpeg,
            string quote,
            string reason)
        {
            byte[] chosenBytes = (arFallbackPng != null && arFallbackPng.Length > 0) ? arFallbackPng : cleanJpeg;
            Texture2D tex = DecodeTexture(chosenBytes);
            byte[] pngBytes = chosenBytes;

            if (tex == null)
            {
                tex = CreateEmergencyPlaceholderTexture(profile.ipName);
                pngBytes = ImageConversion.EncodeToPNG(tex);
            }
            else if (arFallbackPng == null || arFallbackPng.Length == 0)
            {
                // Ensure PNG bytes for 06 printer output even if fallback came from JPEG
                pngBytes = ImageConversion.EncodeToPNG(tex);
            }

            return new PhotoResponse
            {
                ip_id = profile.ipId,
                ip_name = profile.ipName,
                landmark = profile.landmark,
                quote = string.IsNullOrWhiteSpace(quote) ? profile.fallbackQuote : quote,
                style = style,
                is_fallback = true,
                fallback_reason = reason,
                provider = "unity_ar_fallback",
                timestamp = DateTimeOffset.Now.ToString("yyyy-MM-ddTHH:mm:sszzz"),
                disclaimer = DisclaimerText,
                ai_label = AiLabelText,
                safety_tip = profile.ipId == "abai" ? SeagullSafetyTip : string.Empty,
                elapsed_ms = 0,
                photo_url = "/output/latest_photo.png",
                meta_url = "/output/latest_meta.json",
                image_base64 = string.Empty,
                ResultTexture = tex,
                ResultPngBytes = pngBytes,
                ServerOfflineFallback = true
            };
        }

        private static void FillTalkComplianceDefaults(TalkResponse resp, OfflineIpProfile offline)
        {
            if (string.IsNullOrWhiteSpace(resp.ip_id)) resp.ip_id = offline.ipId;
            if (string.IsNullOrWhiteSpace(resp.ip_name)) resp.ip_name = offline.ipName;
            if (string.IsNullOrWhiteSpace(resp.landmark)) resp.landmark = offline.landmark;
            if (string.IsNullOrWhiteSpace(resp.newspaper_quote)) resp.newspaper_quote = !string.IsNullOrWhiteSpace(resp.quote) ? resp.quote : offline.fallbackQuote;
            if (string.IsNullOrWhiteSpace(resp.quote)) resp.quote = resp.newspaper_quote;
            if (string.IsNullOrWhiteSpace(resp.disclaimer)) resp.disclaimer = DisclaimerText;
            if (string.IsNullOrWhiteSpace(resp.ai_label)) resp.ai_label = AiLabelText;
            if (resp.ip_id == "abai" && string.IsNullOrWhiteSpace(resp.safety_tip))
            {
                resp.safety_tip = SeagullSafetyTip;
            }
        }

        private static void FillPhotoComplianceDefaults(PhotoResponse resp, OfflineIpProfile offline, string style, string quote)
        {
            if (string.IsNullOrWhiteSpace(resp.ip_id)) resp.ip_id = offline.ipId;
            if (string.IsNullOrWhiteSpace(resp.ip_name)) resp.ip_name = offline.ipName;
            if (string.IsNullOrWhiteSpace(resp.landmark)) resp.landmark = offline.landmark;
            if (string.IsNullOrWhiteSpace(resp.style)) resp.style = style;
            if (string.IsNullOrWhiteSpace(resp.quote)) resp.quote = quote;
            if (string.IsNullOrWhiteSpace(resp.timestamp)) resp.timestamp = DateTimeOffset.Now.ToString("yyyy-MM-ddTHH:mm:sszzz");
            if (string.IsNullOrWhiteSpace(resp.disclaimer)) resp.disclaimer = DisclaimerText;
            if (string.IsNullOrWhiteSpace(resp.ai_label)) resp.ai_label = AiLabelText;
            if (resp.ip_id == "abai" && string.IsNullOrWhiteSpace(resp.safety_tip))
            {
                resp.safety_tip = SeagullSafetyTip;
            }
        }

        private static Texture2D DecodeTexture(byte[] rawImageBytes)
        {
            if (rawImageBytes == null || rawImageBytes.Length == 0)
            {
                return null;
            }

            Texture2D tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            if (ImageConversion.LoadImage(tex, rawImageBytes, false))
            {
                return tex;
            }

            Destroy(tex);
            return null;
        }

        private static Texture2D CreateEmergencyPlaceholderTexture(string label)
        {
            const int width = 768;
            const int height = 768;
            Texture2D tex = new Texture2D(width, height, TextureFormat.RGBA32, false);
            Color bg = new Color(0.96f, 0.94f, 0.90f, 1f);
            Color border = new Color(0.10f, 0.10f, 0.10f, 1f);
            Color[] pixels = new Color[width * height];

            for (int y = 0; y < height; y++)
            {
                bool isBorderY = y < 18 || y >= height - 18;
                for (int x = 0; x < width; x++)
                {
                    bool isBorderX = x < 18 || x >= width - 18;
                    pixels[y * width + x] = (isBorderX || isBorderY) ? border : bg;
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            tex.name = $"FallbackPhoto_{label}";
            return tex;
        }

        private static List<OfflineIpProfile> BuildDefaultOfflineProfiles()
        {
            return new List<OfflineIpProfile>
            {
                new OfflineIpProfile
                {
                    ipId = "azhu",
                    ipName = "阿杼",
                    landmark = "纺织谷·国棉五厂",
                    fallbackSpeech = "叮铃铃，你敲门敲得真准点！我是纺织谷的阿杼，站近点，咱俩合张影带走一块红砖拼图！",
                    fallbackQuote = "红砖厂房里织进一缕今天的好心情",
                    safetyTip = string.Empty
                },
                new OfflineIpProfile
                {
                    ipId = "laozhou",
                    ipName = "老周",
                    landmark = "胶济铁路老站",
                    fallbackSpeech = "来啦小哥/小嫚！我是老站长老周，这趟青岛慢车刚进站，来站好，我举信号灯给你留个影！",
                    fallbackQuote = "下一站：把今天的海风和好时光准点打包",
                    safetyTip = string.Empty
                },
                new OfflineIpProfile
                {
                    ipId = "maiya",
                    ipName = "麦芽师傅",
                    landmark = "登州路酿酒街",
                    fallbackSpeech = "哈哈，敲门声这么脆，肯定懂行！我是麦芽师傅，别光站着，凑过来跟咱这袋登州路现打散啤合张影！",
                    fallbackQuote = "登州路的风里，自带三分麦芽甜",
                    safetyTip = string.Empty
                },
                new OfflineIpProfile
                {
                    ipId = "abai",
                    ipName = "阿白",
                    landmark = "栈桥·红嘴鸥",
                    fallbackSpeech = "嘎！油条带了没？开玩笑的，道具油条，请勿投喂野生海鸥哦！我是栈桥的阿白，快比个耶，我要站你肩膀上抢镜啦！",
                    fallbackQuote = "今日栈桥头条：捕获一名被红嘴鸥盯上的幸运游客",
                    safetyTip = SeagullSafetyTip
                },
                new OfflineIpProfile
                {
                    ipId = "xuanqing",
                    ipName = "玄清",
                    landmark = "崂山道院",
                    fallbackSpeech = "有缘敲门，不必问吉凶，先喘口气看山看海。我是崂山玄清，来，借你一缕清风合张好影。",
                    fallbackQuote = "不问前程问山海，今日宜松弛打卡",
                    safetyTip = string.Empty
                },
                new OfflineIpProfile
                {
                    ipId = "zhanggui",
                    ipName = "铁皮箱掌柜",
                    landmark = "大鲍岛里院",
                    fallbackSpeech = "吱呀——门开啦！我是大鲍岛铁皮箱掌柜，箱子里全是老青岛宝贝，快摆个酷姿势让我收进纪念报！",
                    fallbackQuote = "大鲍岛里院特藏：今日份独家青岛记忆",
                    safetyTip = string.Empty
                }
            };
        }
    }
}
