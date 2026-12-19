using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

#if UNITY_STANDALONE_WIN && ENABLE_SERIAL_PORT
using System.IO.Ports;
#endif

namespace QingdaoDoorHouse
{
    [Serializable]
    internal class PrinterMetaBase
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
    }

    [Serializable]
    internal class PrinterMetaWithSafetyTip : PrinterMetaBase
    {
        public string safety_tip;
    }

    /// <summary>
    /// Bridges physical hardware and external 06 thermal newspaper printer:
    /// 1) Listens for 02 physical knock switch signals via local UDP (default 9001), lightweight TCP/HTTP (default 9002),
    ///    and optional Windows SerialPort (#if UNITY_STANDALONE_WIN && ENABLE_SERIAL_PORT), dispatching safely to Unity's main thread.
    /// 2) Coordinates 06 thermal printer output: when LocalAiServer is offline and Unity falls back to local AR capture,
    ///    atomically writes latest_photo.png FIRST and latest_meta.json SECOND via .tmp + atomic replace.
    /// </summary>
    public class HardwareAndPrintBridge : MonoBehaviour
    {
        [Header("02 Physical Knock Switch Listeners")]
        [SerializeField] private bool enableUdpListener = true;
        [SerializeField] private int udpPort = 9001;
        [SerializeField] private bool enableTcpHttpListener = true;
        [SerializeField] private int tcpHttpPort = 9002;
        [SerializeField] private string knockKeyword = "KNOCK";
        [SerializeField] private float knockDebounceSeconds = 0.8f;

        [Header("Optional Serial Port (Define ENABLE_SERIAL_PORT on Windows)")]
        [SerializeField] private bool enableSerialPort = false;
        [SerializeField] private string serialPortName = "COM3";
        [SerializeField] private int serialBaudRate = 115200;

        [Header("06 Thermal Printer Output Directory (Offline AR Fallback)")]
        [Tooltip("Leave empty to auto-resolve ../LocalAiServer/output relative to UnityApp project root.")]
        [SerializeField] private string outputDirOverride = string.Empty;

        public event Action<string> OnPhysicalKnock;
        public event Action<string, string> OnPrintJobReady;

        public int UdpPort => udpPort;
        public int TcpHttpPort => tcpHttpPort;
        public bool IsUdpListening => _udpRunning;
        public bool IsTcpHttpListening => _tcpRunning;
        public string ResolvedOutputDir { get; private set; } = string.Empty;

        private readonly ConcurrentQueue<string> _pendingKnockSources = new ConcurrentQueue<string>();
        private volatile bool _isShuttingDown;
        private volatile bool _udpRunning;
        private volatile bool _tcpRunning;

        private UdpClient _udpClient;
        private Thread _udpThread;

        private TcpListener _tcpListener;
        private Thread _tcpThread;

#if UNITY_STANDALONE_WIN && ENABLE_SERIAL_PORT
        private SerialPort _serialPort;
        private Thread _serialThread;
        private volatile bool _serialRunning;
#endif

        private float _lastKnockRealtime = -10f;

        private void Awake()
        {
            ResolvedOutputDir = ResolveOutputDirectory(outputDirOverride);
        }

        private void Start()
        {
            if (enableUdpListener)
            {
                StartUdpListener();
            }

            if (enableTcpHttpListener)
            {
                StartTcpHttpListener();
            }

            StartSerialListenerIfConfigured();
        }

        private void Update()
        {
            while (_pendingKnockSources.TryDequeue(out string source))
            {
                float now = Time.realtimeSinceStartup;
                if (now - _lastKnockRealtime < knockDebounceSeconds)
                {
                    continue;
                }

                _lastKnockRealtime = now;
                Debug.Log($"[HardwareAndPrintBridge] 收到敲门信号 ({source})，主线程派发 OnPhysicalKnock。");
                OnPhysicalKnock?.Invoke(source);
            }
        }

        private void OnDestroy()
        {
            ShutdownAllListeners();
        }

        private void OnApplicationQuit()
        {
            ShutdownAllListeners();
        }

        public void TriggerSimulatedKnock(string source = "Keyboard")
        {
            _pendingKnockSources.Enqueue(source);
        }

        /// <summary>
        /// Ensures 06 printer has latest_photo.png and latest_meta.json ready:
        /// - If LocalAiServer handled the photo online, backend already wrote them atomically.
        /// - If LocalAiServer was offline and Unity produced an AR fallback, writes PNG FIRST then JSON atomically.
        /// </summary>
        public bool NotifyOrWritePrintJob(PhotoResponse photoResult, out string photoPath, out string metaPath)
        {
            string outDir = string.IsNullOrWhiteSpace(ResolvedOutputDir)
                ? ResolveOutputDirectory(outputDirOverride)
                : ResolvedOutputDir;

            photoPath = Path.Combine(outDir, "latest_photo.png");
            metaPath = Path.Combine(outDir, "latest_meta.json");

            if (photoResult == null)
            {
                Debug.LogWarning("[HardwareAndPrintBridge] photoResult 为空，跳过拍报机通知。");
                return false;
            }

            if (!photoResult.ServerOfflineFallback)
            {
                Debug.Log($"[HardwareAndPrintBridge] LocalAiServer 在线已原子落盘，通知 06 拍报机读取: {photoPath}");
                OnPrintJobReady?.Invoke(photoPath, metaPath);
                return true;
            }

            byte[] pngBytes = photoResult.ResultPngBytes;
            if ((pngBytes == null || pngBytes.Length == 0) && photoResult.ResultTexture != null)
            {
                pngBytes = ImageConversion.EncodeToPNG(photoResult.ResultTexture);
            }

            if (pngBytes == null || pngBytes.Length == 0)
            {
                Debug.LogError("[HardwareAndPrintBridge] 离线兜底成片 PNG 字节为空，无法写入拍报机输出目录。");
                return false;
            }

            try
            {
                Directory.CreateDirectory(outDir);

                // Strictly write latest_photo.png FIRST, then latest_meta.json SECOND
                AtomicWriteBytes(photoPath, pngBytes);

                string metaJson = BuildPrinterMetaJson(photoResult);
                byte[] metaBytes = new UTF8Encoding(false).GetBytes(metaJson);
                AtomicWriteBytes(metaPath, metaBytes);

                Debug.Log($"[HardwareAndPrintBridge] 后端离线本地兜底已原子落盘（先图后 JSON），可供 06 拍报机读取: {photoPath}");
                OnPrintJobReady?.Invoke(photoPath, metaPath);
                return true;
            }
            catch (Exception ex)
            {
                Debug.LogError($"[HardwareAndPrintBridge] 本地原子写入拍报机文件失败: {ex.Message}");
                return false;
            }
        }

        private static string BuildPrinterMetaJson(PhotoResponse photoResult)
        {
            bool isAbai = string.Equals(photoResult.ip_id, "abai", StringComparison.OrdinalIgnoreCase);
            string disclaimer = string.IsNullOrWhiteSpace(photoResult.disclaimer)
                ? LocalAiClient.DisclaimerText
                : photoResult.disclaimer;
            string aiLabel = string.IsNullOrWhiteSpace(photoResult.ai_label)
                ? LocalAiClient.AiLabelText
                : photoResult.ai_label;
            string timestamp = string.IsNullOrWhiteSpace(photoResult.timestamp)
                ? DateTimeOffset.Now.ToString("yyyy-MM-ddTHH:mm:sszzz")
                : photoResult.timestamp;

            if (isAbai)
            {
                var abaiMeta = new PrinterMetaWithSafetyTip
                {
                    ip_id = photoResult.ip_id,
                    ip_name = photoResult.ip_name,
                    landmark = photoResult.landmark,
                    quote = photoResult.quote,
                    style = LocalAiClient.NormalizeStyle(photoResult.style),
                    is_fallback = true,
                    fallback_reason = string.IsNullOrWhiteSpace(photoResult.fallback_reason) ? "unity_offline_ar_fallback" : photoResult.fallback_reason,
                    provider = string.IsNullOrWhiteSpace(photoResult.provider) ? "unity_ar_fallback" : photoResult.provider,
                    timestamp = timestamp,
                    disclaimer = disclaimer,
                    ai_label = aiLabel,
                    safety_tip = string.IsNullOrWhiteSpace(photoResult.safety_tip) ? LocalAiClient.SeagullSafetyTip : photoResult.safety_tip
                };
                return JsonUtility.ToJson(abaiMeta, true);
            }

            var baseMeta = new PrinterMetaBase
            {
                ip_id = photoResult.ip_id,
                ip_name = photoResult.ip_name,
                landmark = photoResult.landmark,
                quote = photoResult.quote,
                style = LocalAiClient.NormalizeStyle(photoResult.style),
                is_fallback = true,
                fallback_reason = string.IsNullOrWhiteSpace(photoResult.fallback_reason) ? "unity_offline_ar_fallback" : photoResult.fallback_reason,
                provider = string.IsNullOrWhiteSpace(photoResult.provider) ? "unity_ar_fallback" : photoResult.provider,
                timestamp = timestamp,
                disclaimer = disclaimer,
                ai_label = aiLabel
            };
            return JsonUtility.ToJson(baseMeta, true);
        }

        private static void AtomicWriteBytes(string targetPath, byte[] data)
        {
            string dir = Path.GetDirectoryName(targetPath);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            string fileName = Path.GetFileName(targetPath);
            string tmpPath = Path.Combine(dir ?? ".", $".{fileName}.{Guid.NewGuid():N}.tmp");

            try
            {
                using (FileStream fs = new FileStream(tmpPath, FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    fs.Write(data, 0, data.Length);
                    fs.Flush(true);
                }

                Exception lastError = null;
                for (int attempt = 0; attempt < 5; attempt++)
                {
                    try
                    {
#if NET5_0_OR_GREATER || NETCOREAPP3_0_OR_GREATER
                        File.Move(tmpPath, targetPath, overwrite: true);
#else
                        if (File.Exists(targetPath))
                        {
                            File.Replace(tmpPath, targetPath, null);
                        }
                        else
                        {
                            File.Move(tmpPath, targetPath);
                        }
#endif
                        lastError = null;
                        break;
                    }
                    catch (IOException ex)
                    {
                        lastError = ex;
                        Thread.Sleep(25 * (attempt + 1));
                    }
                    catch (UnauthorizedAccessException ex)
                    {
                        lastError = ex;
                        Thread.Sleep(25 * (attempt + 1));
                    }
                }

                if (lastError != null)
                {
                    throw lastError;
                }
            }
            finally
            {
                if (File.Exists(tmpPath))
                {
                    try
                    {
                        File.Delete(tmpPath);
                    }
                    catch
                    {
                        // Ignore cleanup error
                    }
                }
            }
        }

        private static string ResolveOutputDirectory(string customDir)
        {
            if (!string.IsNullOrWhiteSpace(customDir))
            {
                return customDir.Trim();
            }

            try
            {
                // Application.dataPath points to <Repo>/UnityApp/Assets in Editor
                DirectoryInfo assetsDir = new DirectoryInfo(Application.dataPath);
                DirectoryInfo unityRoot = assetsDir.Parent;
                DirectoryInfo repoRoot = unityRoot != null ? unityRoot.Parent : null;
                if (repoRoot != null)
                {
                    string siblingServerDir = Path.Combine(repoRoot.FullName, "LocalAiServer");
                    if (Directory.Exists(siblingServerDir))
                    {
                        return Path.Combine(siblingServerDir, "output");
                    }
                }
            }
            catch
            {
                // Fall back to persistentDataPath
            }

            return Path.Combine(Application.persistentDataPath, "output");
        }

        private bool PayloadMatchesKnock(string payload)
        {
            if (string.IsNullOrWhiteSpace(payload))
            {
                return false;
            }

            string keyword = string.IsNullOrWhiteSpace(knockKeyword) ? "KNOCK" : knockKeyword.Trim();
            return payload.IndexOf(keyword, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private void StartUdpListener()
        {
            try
            {
                _udpClient = new UdpClient(udpPort);
                _udpRunning = true;
                _udpThread = new Thread(UdpListenLoop)
                {
                    IsBackground = true,
                    Name = "QingdaoDoorHouse_UdpKnock"
                };
                _udpThread.Start();
                Debug.Log($"[HardwareAndPrintBridge] 02 物理敲门 UDP 监听已启动: 0.0.0.0:{udpPort} (关键字: {knockKeyword})");
            }
            catch (Exception ex)
            {
                _udpRunning = false;
                Debug.LogWarning($"[HardwareAndPrintBridge] 启动 UDP:{udpPort} 失败（无硬件时可用 Space 键替代）: {ex.Message}");
            }
        }

        private void UdpListenLoop()
        {
            IPEndPoint remote = new IPEndPoint(IPAddress.Any, 0);
            while (!_isShuttingDown && _udpRunning)
            {
                try
                {
                    byte[] received = _udpClient.Receive(ref remote);
                    if (received == null || received.Length == 0)
                    {
                        continue;
                    }

                    string text = Encoding.UTF8.GetString(received).Trim();
                    if (PayloadMatchesKnock(text))
                    {
                        _pendingKnockSources.Enqueue($"UDP:{udpPort}({remote.Address})");
                    }
                }
                catch (SocketException)
                {
                    if (_isShuttingDown)
                    {
                        break;
                    }
                }
                catch (ObjectDisposedException)
                {
                    break;
                }
                catch (Exception)
                {
                    Thread.Sleep(50);
                }
            }
        }

        private void StartTcpHttpListener()
        {
            try
            {
                _tcpListener = new TcpListener(IPAddress.Loopback, tcpHttpPort);
                _tcpListener.Start();
                _tcpRunning = true;
                _tcpThread = new Thread(TcpHttpListenLoop)
                {
                    IsBackground = true,
                    Name = "QingdaoDoorHouse_TcpHttpKnock"
                };
                _tcpThread.Start();
                Debug.Log($"[HardwareAndPrintBridge] 02 物理敲门本地 TCP/HTTP 监听已启动: http://127.0.0.1:{tcpHttpPort}/knock");
            }
            catch (Exception ex)
            {
                _tcpRunning = false;
                Debug.LogWarning($"[HardwareAndPrintBridge] 启动 TCP/HTTP:{tcpHttpPort} 失败（可用 UDP 或 Space 键替代）: {ex.Message}");
            }
        }

        private void TcpHttpListenLoop()
        {
            byte[] buffer = new byte[1024];
            byte[] httpOk = Encoding.ASCII.GetBytes(
                "HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK");

            while (!_isShuttingDown && _tcpRunning)
            {
                try
                {
                    using (TcpClient client = _tcpListener.AcceptTcpClient())
                    {
                        client.ReceiveTimeout = 1000;
                        client.SendTimeout = 1000;
                        using (NetworkStream stream = client.GetStream())
                        {
                            int read = stream.Read(buffer, 0, buffer.Length);
                            if (read > 0)
                            {
                                string text = Encoding.UTF8.GetString(buffer, 0, read);
                                if (PayloadMatchesKnock(text))
                                {
                                    _pendingKnockSources.Enqueue($"TCP/HTTP:{tcpHttpPort}");
                                }

                                if (text.StartsWith("GET ", StringComparison.OrdinalIgnoreCase) ||
                                    text.StartsWith("POST ", StringComparison.OrdinalIgnoreCase))
                                {
                                    stream.Write(httpOk, 0, httpOk.Length);
                                }
                            }
                        }
                    }
                }
                catch (SocketException)
                {
                    if (_isShuttingDown)
                    {
                        break;
                    }
                }
                catch (ObjectDisposedException)
                {
                    break;
                }
                catch (Exception)
                {
                    Thread.Sleep(50);
                }
            }
        }

        private void StartSerialListenerIfConfigured()
        {
            if (!enableSerialPort)
            {
                return;
            }

#if UNITY_STANDALONE_WIN && ENABLE_SERIAL_PORT
            try
            {
                _serialPort = new SerialPort(serialPortName, serialBaudRate)
                {
                    ReadTimeout = 500,
                    NewLine = "\n"
                };
                _serialPort.Open();
                _serialRunning = true;
                _serialThread = new Thread(SerialListenLoop)
                {
                    IsBackground = true,
                    Name = "QingdaoDoorHouse_SerialKnock"
                };
                _serialThread.Start();
                Debug.Log($"[HardwareAndPrintBridge] 串口敲门监听已启动: {serialPortName}@{serialBaudRate}");
            }
            catch (Exception ex)
            {
                _serialRunning = false;
                Debug.LogWarning($"[HardwareAndPrintBridge] 打开串口 {serialPortName} 失败: {ex.Message}");
            }
#else
            Debug.Log("[HardwareAndPrintBridge] 串口读取已预留接口：如需直连 Windows COM 口，请在 Player Settings 中切换 API Compatibility 为 .NET Framework 并添加 Scripting Define `ENABLE_SERIAL_PORT`。当前可直接用 UDP/HTTP 或 Space 键。");
#endif
        }

#if UNITY_STANDALONE_WIN && ENABLE_SERIAL_PORT
        private void SerialListenLoop()
        {
            while (!_isShuttingDown && _serialRunning && _serialPort != null && _serialPort.IsOpen)
            {
                try
                {
                    string line = _serialPort.ReadLine();
                    if (PayloadMatchesKnock(line))
                    {
                        _pendingKnockSources.Enqueue($"Serial:{serialPortName}");
                    }
                }
                catch (TimeoutException)
                {
                    // Normal polling timeout
                }
                catch (Exception)
                {
                    if (_isShuttingDown)
                    {
                        break;
                    }

                    Thread.Sleep(100);
                }
            }
        }
#endif

        private void ShutdownAllListeners()
        {
            _isShuttingDown = true;
            _udpRunning = false;
            _tcpRunning = false;

            try { _udpClient?.Close(); } catch { }
            _udpClient = null;

            try { _tcpListener?.Stop(); } catch { }
            _tcpListener = null;

#if UNITY_STANDALONE_WIN && ENABLE_SERIAL_PORT
            _serialRunning = false;
            try
            {
                if (_serialPort != null && _serialPort.IsOpen)
                {
                    _serialPort.Close();
                }
            }
            catch { }
            _serialPort = null;
#endif
        }
    }
}
