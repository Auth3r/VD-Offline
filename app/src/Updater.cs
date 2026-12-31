using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace VD.Launcher
{
    // A release updates exactly the launcher and the server modules embedded in
    // this build's component list. No paths or commands are taken from a feed.
    internal static class Updater
    {
        internal const string MutexName = @"Local\VDOffline.DesktopLauncher";
        const string Feed = Program.ProjectUrl + "/releases/";
        const string Index = "vd-update.json", Exe = "VD.Launcher.exe";
        const int MaxBytes = 48 * 1024 * 1024;
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 65536 };
        static readonly UTF8Encoding Utf = new UTF8Encoding(false, true);
        internal sealed class Release
        {
            public string product { get; set; }
            public string version { get; set; }
            public string sha256 { get; set; }
            public long bytes { get; set; }
        }

        static string Digest(Stream input)
        {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
        }

        static string Hash(string file)
        {
            using (var input = File.OpenRead(file)) return Digest(input);
        }

        static void Check(bool ok, string error)
        {
            if (!ok) throw new InvalidDataException(error);
        }

        static Version Number(string s)
        {
            Version v;
            if (!Version.TryParse(s, out v) || v.Build < 0 || v.Revision >= 0 || s != v.ToString())
                throw new InvalidDataException("无法识别 VD 版本。");
            return v;
        }

        static string ArchiveName(string v) { return "VD-Offline-" + Number(v) + "-win-x64.zip"; }

        static Dictionary<string, string> Baseline()
        {
            using (var input = new StreamReader(Program.Resource("components"), Utf))
                return input.ReadToEnd().Split(new[] {'\r','\n'}, StringSplitOptions.RemoveEmptyEntries)
                    .Select(x => x.Split('|')).ToDictionary(x => x[0], x => x[1]);
        }

        static string FileAt(string root, string path)
        {
            string file = Path.GetFullPath(Path.Combine(root, path));
            Check(file.StartsWith(root.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase), "无效的程序路径。");
            for (string p = file; p != null; p = Path.GetDirectoryName(p)) {
                if (File.Exists(p) || Directory.Exists(p))
                    Check((File.GetAttributes(p) & FileAttributes.ReparsePoint) == 0, "更新路径中包含链接，已停止。");
            }
            return file;
        }

        static string NewDir(string dir)
        {
            Check(!File.Exists(dir) && !Directory.Exists(dir), "更新目录已存在。");
            return Directory.CreateDirectory(dir).FullName;
        }

        static string Installed(string root, string channel, string name)
        {
            Check(channel == "bin" || channel == "candidate", "请在 app\\bin 或 app\\candidate 运行启动器。");
            return FileAt(root, name == Exe ? "app/" + channel + "/" + Exe : name);
        }

        static void CheckBase(string root, string channel, Dictionary<string,string> baseline)
        {
            foreach (var pair in baseline)
                Check(Hash(Installed(root, channel, pair.Key)) == pair.Value,
                      "检测到本地程序改动，未覆盖 " + pair.Key + "。请使用与此版本匹配的发行目录。");
        }

        // Maintenance command, never invoked by a normal launch. Only named
        // components are packed, not a scan of the player's installation.
        internal static int Pack(string folder)
        {
            try {
                string channel = new DirectoryInfo(Paths.Bin).Name;
                var files = Baseline();
                CheckBase(Paths.Root, channel, files);
                files.Add(Exe, Hash(Installed(Paths.Root, channel, Exe)));
                var meta = new Release { product = "VD-Offline", version = Program.Build };
                string dir = NewDir(Path.GetFullPath(folder));
                string zip = Path.Combine(dir, ArchiveName(meta.version));
                using (var output = new FileStream(zip, FileMode.CreateNew))
                using (var archive = new ZipArchive(output, ZipArchiveMode.Create)) {
                    using (var writer = new StreamWriter(archive.CreateEntry("manifest.json").Open(), Utf))
                        writer.Write(Json.Serialize(new { meta.product, meta.version, files }));
                    foreach (string name in files.Keys)
                    using (var dst = archive.CreateEntry(name).Open())
                    using (var src = File.OpenRead(Installed(Paths.Root, channel, name))) src.CopyTo(dst);
                }
                meta.bytes = new FileInfo(zip).Length;
                meta.sha256 = Hash(zip);
                File.WriteAllText(Path.Combine(dir, Index), Json.Serialize(meta), Utf);
                Console.WriteLine("PACK_OK " + files.Count + " files, v" + meta.version);
                return 0;
            } catch (Exception e) { Console.Error.WriteLine(e.Message); return 1; }
        }

        static void Transfer(Stream source, Stream output, long limit, Action<int> progress, CancellationToken cancel)
        {
            var buffer = new byte[65536];
            long total = 0;
            int read, previous = -1;
            while ((read = source.Read(buffer, 0, buffer.Length)) != 0) {
                cancel.ThrowIfCancellationRequested();
                total += read;
                Check(total <= limit, "更新文件超出声明的大小。");
                output.Write(buffer, 0, read);
                int percent = (int)(total * 100 / limit);
                if (progress != null && percent != previous) progress(percent);
                previous = percent;
            }
            if (progress != null) Check(total == limit, "更新包下载不完整，请重试。");
        }

        static void Fetch(string uri, Stream output, long size, Action<int> progress, CancellationToken cancel)
        {
            var url = new Uri(uri);
            for (int i = 0; i < 5; i++) {
                cancel.ThrowIfCancellationRequested();
                Check(url.Scheme == "https" && url.IsDefaultPort && url.UserInfo == "" &&
                      (url.Host == "github.com" || url.Host == "release-assets.githubusercontent.com" ||
                       url.Host == "objects.githubusercontent.com"), "发布地址不受支持。");
                var req = (HttpWebRequest)WebRequest.Create(url);
                req.AllowAutoRedirect = false;
                req.UserAgent = "VD-Offline/" + Program.Build;
                req.Timeout = req.ReadWriteTimeout = 20000;
                using (cancel.Register(req.Abort))
                using (var response = (HttpWebResponse)req.GetResponse()) {
                    if ((int)response.StatusCode >= 300 && (int)response.StatusCode < 400) {
                        url = new Uri(url, response.Headers["Location"]);
                        continue;
                    }
                    Check(response.StatusCode == HttpStatusCode.OK && response.ContentLength <= size,
                          "发布服务器返回了无效文件。");
                    using (var input = response.GetResponseStream()) Transfer(input, output, size, progress, cancel);
                    return;
                }
            }
            throw new InvalidDataException("更新地址重定向次数过多。");
        }

        static Release ParseIndex(string json)
        {
            var release = Json.Deserialize<Release>(json);
            Check(release != null && release.product == "VD-Offline" && release.bytes > 0 && release.bytes <= MaxBytes &&
                  Regex.IsMatch(release.sha256 ?? "", @"\A[0-9a-f]{64}\z"), "更新信息缺失或不属于 VD-Offline。");
            Number(release.version);
            return release;
        }

        sealed class Manifest
        {
            public string product { get; set; }
            public string version { get; set; }
            public Dictionary<string,string> files { get; set; }
        }

        static void Extract(string work, Release meta, Dictionary<string,string> baseline, CancellationToken cancel, bool verifyOnly = false)
        {
            string zip = FileAt(work, "payload.zip");
            using (var source = File.OpenRead(zip)) {
                Check(source.Length == meta.bytes && Digest(source) == meta.sha256, "更新包校验失败，程序未更改。");
                source.Position = 0;
                using (var archive = new ZipArchive(source, ZipArchiveMode.Read)) {
                    var names = new HashSet<string>(baseline.Keys) { Exe, "manifest.json" };
                    long size = 0;
                    foreach (var e in archive.Entries) {
                        Check(names.Remove(e.FullName) && e.Length > 0 && e.Length <= MaxBytes &&
                              (size += e.Length) <= MaxBytes, "更新包存在未知、重复或超限文件。");
                    }
                    Check(names.Count == 0, "更新包与当前组件不兼容。");
                    Manifest manifest;
                    var descriptor = archive.GetEntry("manifest.json");
                    Check(descriptor.Length <= 65536, "更新清单过大。");
                    using (var temp = new MemoryStream()) {
                        using (var s = descriptor.Open()) Transfer(s, temp, 65536, null, cancel);
                        manifest = Json.Deserialize<Manifest>(Utf.GetString(temp.ToArray()));
                    }
                    Check(manifest != null && manifest.product == meta.product && manifest.version == meta.version &&
                          manifest.files != null && manifest.files.Count == baseline.Count + 1, "更新清单与发布版本不符。");
                    foreach (string name in baseline.Keys.Concat(new[] { Exe })) {
                        var entry = archive.GetEntry(name);
                        string dest = FileAt(work, "new/" + name);
                        if (!verifyOnly) {
                            Directory.CreateDirectory(Path.GetDirectoryName(dest));
                            using (var output = new FileStream(dest, FileMode.CreateNew))
                            using (var input = entry.Open()) Transfer(input, output, entry.Length, null, cancel);
                        }
                        Check(manifest.files.ContainsKey(name) && Hash(dest) == manifest.files[name],
                              "程序组件校验失败 " + name);
                    }
                    var v = AssemblyName.GetAssemblyName(FileAt(work, "new/" + Exe));
                    Check(v.Name == "VD.Launcher" && v.Version.ToString(3) == meta.version, "启动器版本不匹配。");
                }
            }
        }

        static string Home(string root) { return FileAt(root, "app/updates"); }
        static string Pending(string root) { return FileAt(root, "app/updates/pending.txt"); }

        internal static void Idle()
        {
            if (Paths.GameRunning() || !Paths.Available(27080) || !Paths.Available(27081))
                throw new InvalidOperationException("请先退出游戏并关闭本地服务。");
        }

        static string DirectoryId(string s)
        {
            Check(Regex.IsMatch(s, @"\A[a-f0-9]{32}\z"), "无效的更新任务。");
            return s;
        }

        static void StartWorker(string work, string channel, string command, string expected)
        {
            string target = FileAt(work, "Update-" + Guid.NewGuid().ToString("N") + ".exe");
            File.Copy(Application.ExecutablePath, target);
            using (var ready = new EventWaitHandle(false, EventResetMode.ManualReset, "Local\\VD.Update." + Path.GetFileName(work)))
            using (var parent = Process.GetCurrentProcess())
            using (var child = Process.Start(new ProcessStartInfo(target, String.Join(" ", command, channel,
                parent.Id.ToString(), parent.StartTime.ToFileTimeUtc().ToString(), expected)) {
                    UseShellExecute = false, WorkingDirectory = work })) {
                Check(child != null && ready.WaitOne(6000), "无法启动更新程序。");
            }
        }

        internal static bool Prepare(string local, Action<string,int> progress, CancellationToken cancel)
        {
            Idle();
            string channel = new DirectoryInfo(Paths.Bin).Name;
            string root = Paths.Root;
            var baseline = Baseline();
            Check(!File.Exists(Pending(root)), "上次更新中断，请重启启动器恢复程序。");
            progress("正在检查可用版本…", -1);
            Release meta;
            if (local == null) {
                using (var ms = new MemoryStream()) {
                    Fetch(Feed + "latest/download/" + Index, ms, 65536, null, cancel);
                    meta = ParseIndex(Utf.GetString(ms.ToArray()));
                }
            } else {
                string index = Path.Combine(Path.GetDirectoryName(local), Index);
                Check(File.Exists(index) && new FileInfo(index).Length <= 65536,
                      "请将同一版本的 vd-update.json 与更新 ZIP 放在一起。");
                meta = ParseIndex(File.ReadAllText(index, Utf));
                Check(Path.GetFileName(local) == ArchiveName(meta.version), "所选 ZIP 文件名与发布清单不符。");
            }
            if (Number(meta.version) <= Number(Program.Build)) {
                progress("当前已是 v" + Program.Build + "，无需更新。", -1);
                return false;
            }
            CheckBase(root, channel, baseline);
            string work = NewDir(FileAt(Home(root), Guid.NewGuid().ToString("N")));
            string zip = FileAt(work, "payload.zip");
            Action<int> report = n => progress((local == null ? "正在下载 " : "正在导入 ") + "v" + meta.version, n * 85 / 100);
            using (var output = new FileStream(zip, FileMode.CreateNew)) {
                if (local == null)
                    Fetch(Feed + "download/v" + meta.version + "/" + ArchiveName(meta.version), output, meta.bytes, report, cancel);
                else using (var input = File.OpenRead(local)) Transfer(input, output, meta.bytes, report, cancel);
            }
            progress("正在校验 v" + meta.version + " 的程序文件…", 90);
            Extract(work, meta, baseline, cancel);
            string transaction = FileAt(work, "release.json");
            File.WriteAllText(transaction, Json.Serialize(meta), Utf);
            cancel.ThrowIfCancellationRequested();
            Idle();
            progress("校验通过，正在重启启动器…", 100);
            StartWorker(work, channel, "--apply-update", Hash(transaction));
            return true;
        }

        static string[] Targets(Dictionary<string,string> baseline)
        {
            return baseline.Keys.OrderBy(k => k, StringComparer.Ordinal).Concat(new[] { Exe }).ToArray();
        }

        static void Rollback(string root, string channel, string work, Dictionary<string,string> baseline)
        {
            // A recovery may be running from the new launcher. Compare with
            // the original hashes, including any files already restored.
            string previous = FileAt(work, "previous.json");
            Check(File.Exists(previous) && new FileInfo(previous).Length <= 65536, "缺少旧版清单，已保留更新记录。");
            var expected = Json.Deserialize<Dictionary<string,string>>(File.ReadAllText(previous, Utf));
            Check(expected != null && expected.Count == baseline.Count + 1 && Targets(baseline).All(expected.ContainsKey),
                  "旧版清单不完整，已保留更新记录。");
            foreach (string name in Targets(baseline).Reverse()) {
                string backup = FileAt(work, "old/" + name);
                string dest = Installed(root, channel, name);
                Check(Hash(File.Exists(backup) ? backup : dest) == expected[name],
                      "无法恢复旧文件 " + name + "，已保留更新记录。");
                if (!File.Exists(backup)) continue;
                if (File.Exists(dest)) File.Replace(backup, dest, null);
                else File.Move(backup, dest);
            }
            File.Delete(Pending(root));
        }

        static void Commit(string root, string channel, string work, Dictionary<string,string> baseline,
                           Release meta, Action idle, Action launch)
        {
            CheckBase(root, channel, baseline);
            string pending = Pending(root);
            string request = FileAt(work, "pending.txt");
            var previous = new Dictionary<string,string>(baseline);
            previous.Add(Exe, Hash(Installed(root, channel, Exe)));
            File.WriteAllText(FileAt(work, "previous.json"), Json.Serialize(previous), Utf);
            File.WriteAllText(request, channel + "|" + DirectoryId(Path.GetFileName(work)), Utf);
            idle();
            File.Move(request, pending);
            try {
                foreach (string name in Targets(baseline)) {
                    string staged = FileAt(work, "new/" + name);
                    string dest = Installed(root, channel, name);
                    string backup = FileAt(work, "old/" + name);
                    if (name != Exe && Hash(staged) == baseline[name]) continue;
                    Directory.CreateDirectory(Path.GetDirectoryName(backup));
                    File.Replace(staged, dest, backup);
                }
                Check(AssemblyName.GetAssemblyName(Installed(root, channel, Exe)).Version.ToString(3) == meta.version,
                      "安装后的程序版本不匹配。");
                launch();
                File.Delete(pending);
            } catch {
                Rollback(root, channel, work, baseline);
                throw;
            }
        }

        static void StartUpdated(string program, string work)
        {
            string id = DirectoryId(Path.GetFileName(work));
            using (var ready = new EventWaitHandle(false, EventResetMode.ManualReset, "Local\\VD.Restart." + id))
            using (var next = Process.Start(new ProcessStartInfo(program, "--updated " + id) {
                WorkingDirectory = Path.GetDirectoryName(program), UseShellExecute = false })) {
                Check(next != null, "无法启动新版本。");
                for (int i = 0; i < 150; i++) {
                    if (ready.WaitOne(100)) return;
                    Check(!next.HasExited, "新版本启动失败，正在恢复旧版。");
                }
                throw new IOException("新版本没有确认启动。");
            }
        }

        internal static void ConfirmStartup(string id)
        {
            string channel = new DirectoryInfo(Paths.Bin).Name;
            Check(File.ReadAllText(Pending(Paths.Root), Utf) == channel + "|" + DirectoryId(id), "无效的更新请求。");
            CheckBase(Paths.Root, channel, Baseline());
            using (var signal = EventWaitHandle.OpenExisting("Local\\VD.Restart." + id)) signal.Set();
        }

        internal static bool RecoverPending()
        {
            string file = Pending(Paths.Root);
            if (!File.Exists(file)) return false;
            Idle();
            string[] parts = File.ReadAllText(file, Utf).Split('|');
            Check(parts.Length == 2, "上次更新记录不完整。");
            Installed(Paths.Root, parts[0], Exe);
            string work = FileAt(Home(Paths.Root), DirectoryId(parts[1]));
            StartWorker(work, parts[0], "--restore-update", Hash(file));
            return true;
        }

        internal static int RunWorker(string[] args)
        {
            string program = null;
            bool restart = false;
            try {
                var dir = new DirectoryInfo(Paths.Bin);
                string root = dir.Parent.Parent.Parent.FullName;
                string work = FileAt(Home(root), DirectoryId(dir.Name));
                string channel = args[1];
                Check(String.Equals(dir.FullName.TrimEnd('\\'), work, StringComparison.OrdinalIgnoreCase), "无效的更新目录。");
                program = Installed(root, channel, Exe);
                using (var parent = Process.GetProcessById(Int32.Parse(args[2]))) {
                    Check(parent.StartTime.ToFileTimeUtc() == Int64.Parse(args[3]) &&
                          String.Equals(Path.GetDirectoryName(Path.GetDirectoryName(parent.MainModule.FileName)),
                                        Path.Combine(root, "app"), StringComparison.OrdinalIgnoreCase), "原启动器已更换。");
                    using (var ready = EventWaitHandle.OpenExisting("Local\\VD.Update." + dir.Name)) ready.Set();
                    Check(parent.WaitForExit(30000), "原启动器未退出，已取消更新。");
                }
                using (var mutex = new Mutex(false, MutexName)) {
                    bool owns;
                    try { owns = mutex.WaitOne(5000); } catch (AbandonedMutexException) { owns = true; }
                    Check(owns, "启动器已再次打开，已取消更新。");
                    try {
                        restart = args[0] == "--apply-update";
                        var baseline = Baseline();
                        Idle();
                        if (args[0] == "--restore-update") {
                            Check(Hash(Pending(root)) == args[4] &&
                                  File.ReadAllText(Pending(root), Utf) == channel + "|" + dir.Name, "恢复记录发生变化。");
                            Rollback(root, channel, work, baseline);
                            MessageBox.Show("上次更新中断，已恢复之前的程序文件。", "VD-Offline");
                        } else {
                            string record = FileAt(work, "release.json");
                            Check(Hash(record) == args[4], "发布清单已改变。");
                            var meta = ParseIndex(File.ReadAllText(record, Utf));
                            Check(Number(meta.version) > Number(Program.Build), "版本过旧。");
                            Check(Hash(program) == Hash(Application.ExecutablePath), "启动器在更新期间被更换。");
                            // Recheck the staged files after crossing process boundaries.
                            Extract(work, meta, baseline, CancellationToken.None, true);
                            Commit(root, channel, work, baseline, meta, Idle, () => StartUpdated(program, work));
                            return 0;
                        }
                        restart = true;
                    } finally { mutex.ReleaseMutex(); }
                }
            } catch (Exception e) {
                MessageBox.Show("更新未完成。\n" + e.Message, "VD-Offline", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                if (!restart || File.Exists(Path.Combine(new DirectoryInfo(Paths.Bin).Parent.FullName, "pending.txt"))) return 1;
            }
            try {
                Process.Start(new ProcessStartInfo(program) { WorkingDirectory = Path.GetDirectoryName(program), UseShellExecute = false });
                return 0;
            } catch (Exception e) {
                MessageBox.Show("请手动重开 VD-Offline。\n" + e.Message, "VD-Offline");
                return 1;
            }
        }
    }
}
