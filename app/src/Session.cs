using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Management;
using System.Net;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace VD.Launcher
{
    // Implementations own their client until exit or a request to stop the session.
    internal interface IGameRunner
    {
        string Name { get; }
        Task<int> Run(string gameExe, string runDirectory, Action<string> log, CancellationToken cancellation);
    }

    internal static class RunnerFactory
    {
        internal static IGameRunner Find()
        {
#if VD_EMBEDDED_RUNNER
            return new EmbeddedRunner();
#else
            string native = Paths.First(Path.Combine(Paths.Bin, "VDGameRunner.exe"),
                Path.Combine(Paths.App, "VDGameRunner.exe"), Path.Combine(Paths.Root, "VDGameRunner.exe"),
                Path.Combine(Paths.Root, @"launcher_native\bin\VDGameRunner.exe"));
            if (native != "") return new ExternalRunner(native, false);
            string cdb = Paths.First(Paths.OnPath("cdbX64.exe"), Paths.OnPath("cdb.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Microsoft\WindowsApps\cdbX64.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), @"Windows Kits\10\Debuggers\x64\cdb.exe"));
            return cdb != "" && File.Exists(Paths.Script) ? new ExternalRunner(cdb, true) : null;
#endif
        }
    }

    internal sealed class ExternalRunner : IGameRunner
    {
        private readonly string file;
        private readonly bool debugger;
        internal ExternalRunner(string path, bool cdb) { file = path; debugger = cdb; }
        public string Name { get { return debugger ? "CDB · x64" : "原生补丁引擎"; } }

        // Only ask our own game window to close. Never terminate a process by image name.
        private async Task CloseClient(Process runner, string game, Action<string> log)
        {
            try
            {
                if (runner.HasExited) return;
                if (String.Equals(runner.MainModule.FileName, game, StringComparison.OrdinalIgnoreCase))
                    runner.CloseMainWindow();
                else
                {
                    using (var search = new ManagementObjectSearcher("SELECT ProcessId FROM Win32_Process WHERE Name='Vindictus.exe' AND ParentProcessId=" + runner.Id))
                    using (var children = search.Get())
                    foreach (ManagementObject child in children)
                    using (var p = Process.GetProcessById(Convert.ToInt32(child["ProcessId"])))
                        if (!runner.HasExited && p.StartTime >= runner.StartTime && String.Equals(p.MainModule.FileName, game, StringComparison.OrdinalIgnoreCase))
                            p.CloseMainWindow();
                }
                for (int i = 0; i < 25 && !runner.HasExited; i++) await Task.Delay(200);
                if (!runner.HasExited) log("客户端尚未退出，请在游戏窗口确认退出。本地服务将停止。");
            }
            catch (Exception ex) { log("无法确认客户端退出，请手动关闭游戏。" + ex.Message); }
        }

        public async Task<int> Run(string gameExe, string runDirectory, Action<string> log, CancellationToken cancellation)
        {
            string args = debugger
                ? "-G -c " + Paths.Quote("$<" + Paths.Script) + " -logo " + Paths.Quote(Path.Combine(runDirectory, "cdb.log"))
                    + " " + Paths.Quote(gameExe) + " -nosteam -textconfig"
                : "--exe " + Paths.Quote(gameExe) + " --args " + Paths.Quote("-nosteam -textconfig") + " --cwd " + Paths.Quote(Path.GetDirectoryName(gameExe));
            var info = new ProcessStartInfo(file, args) {
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Path.GetDirectoryName(gameExe)
            };
            info.RedirectStandardError = !debugger;
            using (var process = new Process { StartInfo = info })
            {
                if (!debugger) process.ErrorDataReceived += (s, e) => { if (e.Data != null) log("[runner] " + e.Data); };
                process.Start();
                if (!debugger) process.BeginErrorReadLine();
                while (!process.HasExited && !cancellation.IsCancellationRequested) await Task.Delay(300);
                if (!process.HasExited) await CloseClient(process, gameExe, log);
                if (!process.HasExited) return 130;
                process.WaitForExit();
                return process.ExitCode;
            }
        }
    }

#if VD_EMBEDDED_RUNNER
    internal sealed class EmbeddedRunner : IGameRunner
    {
        public string Name { get { return "内置原生引擎"; } }
        public Task<int> Run(string gameExe, string runDirectory, Action<string> log, CancellationToken cancellation)
        {
            return Task.Run(() => VdLauncher.Native.GamePatchRunner.Run(gameExe, "-nosteam -textconfig",
                Path.GetDirectoryName(gameExe), log: log, cancellation: cancellation));
        }
    }
#endif

    internal sealed class Session
    {
        private readonly Action<string> log;
        private readonly Action<string> phase;
        private readonly JavaScriptSerializer json = new JavaScriptSerializer();
        private readonly string work = Path.Combine(Paths.App, "runs",
            DateTime.Now.ToString("yyyyMMdd-HHmmss-") + Guid.NewGuid().ToString("N").Substring(0, 8));
        private volatile bool stop;
        private string waiting = "ready.json";

        internal Session(Action<string> write, Action<string> change) { log = write; phase = change; }
        internal void Stop() { stop = true; }

        private bool IsReady(Process server, string profile)
        {
            string ready = Path.Combine(work, "ready.json");
            if (!File.Exists(ready)) return false;
            try
            {
                waiting = "ready.json 的进程、端口或存档不匹配";
                var r = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(ready));
                if (r == null || !Object.Equals(r["status"], "ready") || !Object.Equals(r["pid"], server.Id)
                    || !Object.Equals(r["http_port"], 27080) || !Object.Equals(r["toz_port"], 27081)
                    || !String.Equals(profile, r["profile"] as string, StringComparison.OrdinalIgnoreCase)) return false;
                waiting = "/endpoints.json";
                var req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:27080/endpoints.json");
                req.Proxy = null;
                req.AllowAutoRedirect = false;
                req.Timeout = req.ReadWriteTimeout = 1200;
                using (var response = (HttpWebResponse)req.GetResponse())
                using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                {
                    var endpoints = json.Deserialize<Dictionary<string, object>>(reader.ReadToEnd());
                    return response.StatusCode == HttpStatusCode.OK && endpoints != null && endpoints.Count != 0 && !server.HasExited;
                }
            }
            catch (WebException ex)
            {
                var socket = ex.GetBaseException() as System.Net.Sockets.SocketException;
                if (socket != null && socket.SocketErrorCode == System.Net.Sockets.SocketError.AccessDenied)
                    throw new InvalidOperationException("本机拒绝访问 /endpoints.json（10013），已取消启动。", ex);
                waiting = "/endpoints.json · " + ex.Status;
                return false;
            }
            catch (IOException) { return false; }
            catch (ArgumentException) { return false; }
            catch (InvalidOperationException) { return false; }
            catch (KeyNotFoundException) { return false; }
        }

        private Process Server(string python, string profile, bool capture)
        {
            Directory.CreateDirectory(work);
            string args = Paths.PythonFlags(python) + "-u -m vd_server.host --profile " + Paths.Quote(profile)
                + " --ready-file " + Paths.Quote(Path.Combine(work, "ready.json"))
                + " --stop-file " + Paths.Quote(Path.Combine(work, "stop.flag"))
                + " --events-file " + Paths.Quote(Path.Combine(work, "events.jsonl"))
                + " --http-port 27080 --toz-port 27081";
            var start = new ProcessStartInfo(python, args) {
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Paths.Root,
                RedirectStandardError = true, RedirectStandardOutput = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            if (capture) start.EnvironmentVariables["VD_CAPTURE_RPC"] = "1";
            else start.EnvironmentVariables.Remove("VD_CAPTURE_RPC");
            var server = new Process { StartInfo = start };
            server.OutputDataReceived += (s, e) => { if (e.Data != null) log("[vd_server] " + e.Data); };
            server.ErrorDataReceived += (s, e) => { if (e.Data != null) log("[stderr] " + e.Data); };
            server.Start();
            return server;
        }

        private async Task Shutdown(Process server)
        {
            phase("stopping");
            if (!server.HasExited)
            {
                string flag = Path.Combine(work, "stop.flag");
                File.WriteAllText(flag, "stop\n");
                log("已发送 stop.flag，等待本局服务关闭。");
                for (int i = 0; !server.HasExited; i++)
                {
                    if (i == 75) log("服务仍在关闭，等待数据库写入完成。");
                    await Task.Delay(200);
                }
            }
            await Task.Run(() => server.WaitForExit());
            log("vd_server 已退出，退出码 " + server.ExitCode + "。");
        }

        internal async Task Run(string profile, string python, string game, IGameRunner engine, bool capture)
        {
            phase("starting");
            log("正在启动 vd_server.host" + (capture ? "，已开启 RPC 抓包。" : "。"));
            using (Process server = Server(python, profile, capture))
            {
                System.Runtime.ExceptionServices.ExceptionDispatchInfo failure = null;
                try { await Play(server, profile, game, engine); }
                catch (Exception ex) { failure = System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(ex); }
                await Shutdown(server);
                if (failure != null) failure.Throw();
            }
        }

        private async Task Play(Process server, string profile, string game, IGameRunner engine)
        {
            server.BeginOutputReadLine();
            server.BeginErrorReadLine();
            Stopwatch timer = Stopwatch.StartNew();
            while (!stop)
            {
                if (server.HasExited) throw new InvalidOperationException("本地服务启动失败，请查看运行日志。");
                if (await Task.Run(() => IsReady(server, profile))) break;
                if (timer.Elapsed.TotalSeconds > 30) throw new TimeoutException("本地服务未能及时就绪，等待 " + waiting + "。");
                await Task.Delay(200);
            }
            if (stop) return;
            if (server.HasExited) throw new InvalidOperationException("本地服务已退出。");
            log("ready.json 与 /endpoints.json 均已就绪。");
            if (Paths.GameRunning()) throw new InvalidOperationException("游戏已在运行，取消重复启动。");
            using (var cancel = new CancellationTokenSource())
            {
                var client = engine.Run(game, work, log, cancel.Token);
                phase("playing");
                log("已调用 " + engine.Name + "，等待客户端退出。");
                while (!client.IsCompleted && !stop && !server.HasExited) await Task.Delay(250);
                if (!client.IsCompleted) cancel.Cancel();
                int code;
                try { code = await client; }
                catch (OperationCanceledException) { if (!cancel.IsCancellationRequested) throw; code = 130; }
                if (!stop && server.HasExited) throw new InvalidOperationException("本地服务意外退出，请检查运行日志。");
                log("启动引擎返回 " + code + "。");
                if (!stop && code != 0) throw new InvalidOperationException("启动进程异常结束，请检查运行日志。");
            }
        }
    }
}
