using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("VD-Offline")]
[assembly: AssemblyCompany("Echo Works / Auth3r")]
[assembly: AssemblyProduct("VD-Offline · Demo Preview")]
[assembly: AssemblyVersion(VD.Launcher.Program.Build + ".0")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

namespace VD.Launcher
{
    internal static class Program
    {
        internal const string Build = "1.1.2";
        internal const string ProjectUrl = "https://github.com/Auth3r/VD-Offline";
        internal const string Version = "Demo Preview · v" + Build;
        internal const string Origin = "https://vd-launcher.invalid";
        internal const string Page = Origin + "/index.html";
        internal static readonly Dictionary<string, string> Resources = new Dictionary<string, string> {
            { "index.html", "text/html" }, { "launcher.css", "text/css" }, { "launcher.js", "application/javascript" },
            { "hearth.svg", "image/svg+xml" }, { "seal.svg", "image/svg+xml" }
        };

        internal static Stream Resource(string asset)
        {
            return Assembly.GetExecutingAssembly().GetManifestResourceStream("VD.UI." + asset);
        }

        [STAThread]
        private static int Main(string[] args)
        {
            if (args.Length == 1 && args[0] == "--self-test") return SelfTest();
            if (args.Length == 2 && args[0] == "--pack-update") return Updater.Pack(args[1]);
            if (args.Length == 5 && (args[0] == "--apply-update" || args[0] == "--restore-update"))
                return Updater.RunWorker(args);
            bool updated = args.Length == 2 && args[0] == "--updated";
            if (args.Length != 0 && !updated) return 2;
            return OpenWindow(updated ? args[1] : null);
        }

        private static int OpenWindow(string updateId)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var mutex = new Mutex(false, Updater.MutexName))
            {
                bool owner = false;
                try {
                    if (updateId != null) {
                        // The worker owns the mutex until the new UI confirms readiness.
                        Application.Run(new MainWindow(() => {
                            Updater.ConfirmStartup(updateId);
                            owner = mutex.WaitOne(20000);
                            if (!owner) throw new TimeoutException();
                        }));
                        return owner ? 0 : 1;
                    }
                    try { owner = mutex.WaitOne(0); }
                    catch (AbandonedMutexException) { owner = true; }
                    if (!owner) { MessageBox.Show("启动器已在运行，请切换到原窗口。", "VD-Offline"); return 1; }
                    if (!Updater.RecoverPending()) Application.Run(new MainWindow());
                }
                catch (Exception ex) {
                    if (updateId == null) MessageBox.Show(ex.Message, "VD-Offline", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 1;
                }
                finally { if (owner) mutex.ReleaseMutex(); }
            }
            return 0;
        }

        private static void Require(bool valid, string message)
        {
            if (!valid) throw new InvalidDataException(message);
        }

        private static int SelfTest()
        {
            string temp = Path.Combine(Paths.App, ".selftest-" + Guid.NewGuid().ToString("N"));
            try
            {
                Directory.CreateDirectory(temp);
                try
                {
                    foreach (var pair in Resources)
                    using (Stream data = Resource(pair.Key))
                    {
                        Require(data != null && data.Length > 64, pair.Key);
                        using (var reader = new StreamReader(data, new UTF8Encoding(false, true)))
                        {
                            string text = reader.ReadToEnd();
                            if (pair.Key == "index.html") Require(text.Contains("launcher.js") && text.Contains("launcher.css"), "HTML references");
                            if (pair.Key.EndsWith(".svg", StringComparison.Ordinal)) Require(text.Contains("</svg>"), "SVG");
                        }
                    }
                    Console.WriteLine("PASS embedded resources ({0})", Resources.Count);
                    string file = Path.Combine(temp, "launcher-settings.json");
                    var config = new Settings { theme = "light", zoom = 115, capture = true, profile = "fixture" };
                    config.Save(file);
                    config.zoom = 125;
                    config.Save(file);
                    var loaded = Settings.Load(file);
                    Require(loaded.capture && loaded.theme == "light" && loaded.zoom == 125 && loaded.profile == "fixture", "settings round-trip");
                    Console.WriteLine("PASS settings create / replace / reload");
                    string outer = Path.Combine(temp, "Vindictus.exe");
                    string inner = Path.Combine(temp, @"Vindictus\Binaries\Win64\Vindictus.exe");
                    Directory.CreateDirectory(Path.GetDirectoryName(inner));
                    File.WriteAllBytes(outer, new byte[0]);
                    Require(!Paths.IsGame(outer) && Paths.Ini(outer) == "" && Paths.SelectedGame(outer) == "", "wrong executable");
                    File.WriteAllBytes(inner, new byte[0]);
                    Require(Paths.Game(outer) == inner && Paths.SelectedGame(inner) == inner, "resolve inner game");
                    string missing = Paths.Ini(inner);
                    Require(missing == Path.Combine(temp, @"Vindictus\Config\UserGame.ini") && !File.Exists(missing), "config target");
                    GameIni.Patch(missing);
                    GameIni.Patch(missing);
                    Require(GameIni.IsLocal(missing) && !File.Exists(missing + ".vd_backup"), "create missing config");
                    Console.WriteLine("PASS select inner executable / create missing UserGame.ini");
                    string fixture = Path.Combine(temp, "UserGame.ini");
                    string original = "[/Script/Vindictus.VinReleaseEnvironment]\r\nEndPointJsonUrl=\"https://example.invalid/\"\r\nOther=1\r\n";
                    File.WriteAllText(fixture, original);
                    GameIni.Patch(fixture);
                    GameIni.Patch(fixture);
                    Require(GameIni.IsLocal(fixture) && File.ReadAllText(fixture).Contains("Other=1"), "patch");
                    GameIni.Restore(fixture);
                    Require(File.ReadAllText(fixture) == original && !GameIni.IsLocal(fixture), "restore");
                    string display = Path.Combine(temp, "GameUserSettings.ini");
                    File.WriteAllText(display, "[Other]\r\nValue=keep\r\n");
                    GameIni.SaveDisplay(display, new DisplaySettings { width = 1920, height = 1080, mode = 1, language = "en" });
                    DisplaySettings d = GameIni.ReadDisplay(display);
                    Require(d.width == 1920 && d.height == 1080 && d.mode == 1 && d.language == "en"
                        && File.ReadAllText(display).Contains("Value=keep"), "display");
                    Console.WriteLine("PASS isolated INI patch / restore / display");
                    string root = Path.Combine(temp, "saves");
                    Profiles.Create(root, "fixture");
                    var blank = Profiles.List(root).Single();
                    Require(blank.empty && !blank.usable, "blank save can initialize but cannot be backed up");
                    File.WriteAllText(Path.Combine(root, "fixture", "characters.sqlite3"), "partial");
                    var partial = Profiles.List(root).Single();
                    Require(!partial.empty && !partial.usable, "incomplete saves must stay blocked");
                    bool rejected = false;
                    try { Profiles.Create(root, ".."); } catch (ArgumentException) { rejected = true; }
                    Require(rejected, "save path validation");
                    var profiles = Profiles.List(Paths.Saves);
                    Console.WriteLine("PASS save scan ({0} directories) / isolated creation", profiles.Count);
                    var options = Settings.Load(Paths.Config);
                    options.game = Paths.Game(options.game);
                    var check = new Preflight(options, profiles);
                    Require(check.Checks.Count == 6 && check.Checks.Select(c => c.key).Distinct().Count() == 6, "preflight");
                    Console.WriteLine("PASS preflight executed ({0}/6 ready, unavailable: {1})",
                        check.Checks.Count(x => x.ok), check.Ready ? "none" : String.Join(", ", check.Checks.Where(x => !x.ok).Select(x => x.key)));
                }
                finally { Directory.Delete(temp, true); }
                Console.WriteLine("SELF_TEST_OK");
                return 0;
            }
            catch (Exception ex) { Console.Error.WriteLine("SELF_TEST_FAILED: " + ex); return 1; }
        }
    }
}
