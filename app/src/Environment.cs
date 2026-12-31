using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace VD.Launcher
{
    internal static class Paths
    {
        internal static readonly string Bin = AppDomain.CurrentDomain.BaseDirectory;
        internal static readonly string App = Path.GetFullPath(Path.Combine(Bin, ".."));
        internal static readonly string Root = Path.GetFullPath(Path.Combine(App, ".."));
        internal static readonly string Saves = Path.Combine(Root, "saves");
        internal static readonly string Config = Path.Combine(App, "config", "launcher-settings.json");
        internal static readonly string Display = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"Vindictus\Saved\Config\Windows\GameUserSettings.ini");
        internal static readonly string Script = Path.Combine(Root, @"artifacts\reverse-cases\CASE-20261122-01\analysis\cdb-resumed-local-probe.txt");
        internal static string Ini(string exe)
        {
            return IsGame(exe) ? Path.GetFullPath(Path.Combine(Path.GetDirectoryName(exe), @"..\..\Config\UserGame.ini")) : "";
        }

        internal static string First(params string[] paths)
        {
            return paths.FirstOrDefault(File.Exists) ?? "";
        }

        internal static string OnPath(string name)
        {
            foreach (string item in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
            {
                string dir = item.Trim().Trim('"');
                if (dir.Length == 0 || dir.IndexOfAny(Path.GetInvalidPathChars()) >= 0 || !Path.IsPathRooted(dir)) continue;
                string file = Path.Combine(dir, name);
                if (File.Exists(file)) return file;
            }
            return "";
        }

        internal static string Python()
        {
            string file = First(Path.Combine(Root, @"runtime\python\python.exe"), Path.Combine(App, @"runtime\python\python.exe"));
            if (file != "") return file;
            file = OnPath("python.exe");
            if (file != "" && file.IndexOf(@"\WindowsApps\", StringComparison.OrdinalIgnoreCase) < 0) return file;
            foreach (RegistryKey hive in new[] {Registry.CurrentUser, Registry.LocalMachine})
            using (RegistryKey key = hive.OpenSubKey(@"Software\Python\PythonCore"))
            {
                if (key == null) continue;
                foreach (string version in key.GetSubKeyNames().OrderByDescending(x => x.Length).ThenByDescending(x => x))
                using (RegistryKey install = key.OpenSubKey(version + @"\InstallPath"))
                {
                    if (install == null) continue;
                    string dir = install.GetValue("") as string;
                    string exe = First(install.GetValue("ExecutablePath") as string, String.IsNullOrEmpty(dir) ? "" : Path.Combine(dir, "python.exe"));
                    if (exe != "") return exe;
                }
            }
            string local = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Python");
            if (Directory.Exists(local))
            {
                string installed = First(Directory.GetDirectories(local, "Python3*").OrderByDescending(x => x)
                    .Select(x => Path.Combine(x, "python.exe")).ToArray());
                if (installed != "") return installed;
            }
            return file;
        }

        internal static bool IsPortable(string exe)
        {
            return exe.StartsWith(Paths.App + "\\", StringComparison.OrdinalIgnoreCase) || exe.StartsWith(Paths.Root + "\\runtime\\", StringComparison.OrdinalIgnoreCase);
        }

        internal static string PythonFlags(string exe)
        {
            return IsPortable(exe) ? "-E -s -X utf8 -B " : "-E -X utf8 -B ";
        }

        internal static bool PythonWorks(string exe)
        {
            if (!File.Exists(exe)) return false;
            try
            {
                using (Process p = Process.Start(new ProcessStartInfo(exe,
                    PythonFlags(exe) + "-c \"import sys, sqlite3, cryptography; sys.exit(sys.version_info < (3, 10) or int(cryptography.__version__.split('.')[0]) < 41)\"")
                    { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = App }))
                {
                    if (p.WaitForExit(5000)) return p.ExitCode == 0;
                    p.Kill();
                }
            }
            catch (Exception) { return false; }
            return false;
        }

        private const string GameSuffix = @"Vindictus\Binaries\Win64\Vindictus.exe";

        internal static bool IsGame(string file)
        {
            return File.Exists(file) && Path.GetFullPath(file).EndsWith(@"\" + GameSuffix, StringComparison.OrdinalIgnoreCase);
        }

        internal static string SelectedGame(string file)
        {
            if (!File.Exists(file) || !String.Equals(Path.GetFileName(file), "Vindictus.exe", StringComparison.OrdinalIgnoreCase))
                return "";
            string full = Path.GetFullPath(file);
            if (IsGame(full)) return full;
            // The copy beside the Vindictus directory is the outer launcher.
            string inner = Path.Combine(Path.GetDirectoryName(full), GameSuffix);
            return IsGame(inner) ? inner : "";
        }

        internal static string Game(string configured)
        {
            string selected = SelectedGame(configured);
            if (selected.Length != 0) return selected;
            const string folder = "Vindictus Defying Fate Demo";
            // Keep an explicit selection first, then prefer the local installation.
            var dirs = new List<string> { Root, Path.Combine(Root, folder) };
            string parent = Path.GetDirectoryName(Root);
            if (!String.IsNullOrEmpty(parent))
            {
                dirs.Add(parent);
                dirs.Add(Path.Combine(parent, folder));
            }
            string steam = Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", "") as string;
            var libraries = new List<string> { Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam") };
            if (!String.IsNullOrEmpty(steam)) libraries.Insert(0, steam);
            foreach (string lib in libraries.ToArray())
            {
                string vdf = Path.Combine(lib, @"steamapps\libraryfolders.vdf");
                if (!File.Exists(vdf)) continue;
                try
                {
                    foreach (Match m in Regex.Matches(File.ReadAllText(vdf), @"""path""\s+""([^""]+)"""))
                        libraries.Add(m.Groups[1].Value.Replace(@"\\", @"\"));
                }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
            foreach (DriveInfo drive in DriveInfo.GetDrives())
            {
                if (drive.DriveType != DriveType.Fixed || !drive.IsReady) continue;
                dirs.Add(Path.Combine(drive.Name, folder));
                dirs.Add(Path.Combine(drive.Name, "Games", folder));
                libraries.Add(Path.Combine(drive.Name, "SteamLibrary"));
                libraries.Add(Path.Combine(drive.Name, "Steam"));
            }
            foreach (string lib in libraries.Distinct(StringComparer.OrdinalIgnoreCase))
                dirs.Add(Path.Combine(lib, @"steamapps\common", folder));
            return First(dirs.Select(x => Path.Combine(x, GameSuffix)).ToArray());
        }

        internal static bool Available(int port)
        {
            try
            {
                using (var socket = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp))
                {
                    socket.ExclusiveAddressUse = true;
                    socket.Bind(new IPEndPoint(IPAddress.Loopback, port));
                    return true;
                }
            }
            catch (SocketException) { return false; }
        }

        internal static bool GameRunning()
        {
            Process[] games = Process.GetProcessesByName("Vindictus");
            foreach (var p in games) p.Dispose();
            return games.Length > 0;
        }

        internal static string Quote(string s)
        {
            if (s.Contains("\"")) throw new ArgumentException("路径含非法引号。");
            return "\"" + s + "\"";
        }
    }

    internal sealed class Settings
    {
        public string game { get; set; }
        public string profile { get; set; }
        public string theme { get; set; }
        public int zoom { get; set; }
        public string background { get; set; }
        public bool capture { get; set; }

        public Settings() { game = ""; profile = "live-play"; theme = "dark"; zoom = 100; background = ""; }

        internal static bool ValidZoom(int x) { return x == 85 || x == 100 || x == 115 || x == 125; }

        internal static Settings Load(string file)
        {
            if (!File.Exists(file)) return new Settings();
            var value = new JavaScriptSerializer().Deserialize<Settings>(File.ReadAllText(file, Encoding.UTF8));
            if (value == null || !ValidZoom(value.zoom) || (value.theme != "dark" && value.theme != "light")
                || String.IsNullOrWhiteSpace(value.profile)) throw new InvalidDataException("启动器配置无效，请检查 " + file);
            return value;
        }

        internal void Save(string file)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                File.WriteAllText(temp, new JavaScriptSerializer().Serialize(this), new UTF8Encoding(false));
                if (File.Exists(file)) File.Replace(temp, file, null);
                else File.Move(temp, file);
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }
    }

    internal sealed class Check
    {
        public string key { get; set; }
        public string title { get; set; }
        public string detail { get; set; }
        public bool ok { get; set; }
        internal Check(string id, string name, bool valid, string text)
        {
            key = id; title = name; ok = valid; detail = text;
        }
    }

    internal sealed class Preflight
    {
        internal readonly List<Check> Checks = new List<Check>();
        internal readonly string Python;
        internal readonly IGameRunner Runner;
        internal bool Ready { get { return Checks.All(x => x.ok); } }

        internal Preflight(Settings options, List<ProfileInfo> profiles)
        {
            string exe = options.game, ini = Paths.Ini(exe);
            bool valid = Paths.IsGame(exe), running = Paths.GameRunning();
            Checks.Add(new Check("game", "游戏本体", valid && !running, running ? "游戏已在运行" : valid ? "Vindictus.exe" : "选择 Vindictus.exe"));
            bool local = false;
            string info = !valid ? "请先选择游戏本体" : "点击创建 UserGame.ini";
            if (File.Exists(ini))
            {
                try { local = GameIni.IsLocal(ini); info = local ? "127.0.0.1:27080" : "点击修补本地地址"; }
                catch (Exception ex) { info = ex.Message; }
            }
            if (valid && running && !local) info = "请先退出游戏";
            Checks.Add(new Check("ini", "本地配置", local, info));
            ProfileInfo current = profiles.Find(p => p.name.Equals(options.profile, StringComparison.OrdinalIgnoreCase));
            Checks.Add(new Check("save", "当前存档", current != null && (current.usable || current.empty),
                current == null ? "请在存档页新建或选择存档" : current.usable ? current.name : current.detail));
            Python = Paths.Python();
            bool works = Paths.PythonWorks(Python);
            bool host = File.Exists(Path.Combine(Paths.Root, @"vd_server\host.py"));
            Checks.Add(new Check("python", "Python 运行时", works && host, !host ? "缺少 vd_server.host" :
                !works ? "需要 Python 3.10+、SQLite 和 cryptography 41+" :
                Paths.IsPortable(Python)
                    ? "便携版 Python" : "系统 Python"));
            bool http = Paths.Available(27080), toz = Paths.Available(27081);
            Checks.Add(new Check("ports", "服务端口", http && toz, http && toz ? "27080 / 27081 可用" :
                !http && !toz ? "两个端口均被占用" : !http ? "27080 被占用" : "27081 被占用"));
            Runner = RunnerFactory.Find();
            Checks.Add(new Check("engine", "启动引擎", Runner != null, Runner == null ? "未找到可用引擎" : Runner.Name));
        }
    }
}
