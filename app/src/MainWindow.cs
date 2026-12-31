using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace VD.Launcher
{
    internal sealed class MainWindow : Form
    {
        private readonly JavaScriptSerializer json = new JavaScriptSerializer();
        private readonly Settings options = Settings.Load(Paths.Config);
        private WebView2 browser;
        private Session session;
        private CancellationTokenSource updating;
        private Preflight checks;
        private List<ProfileInfo> profiles;
        private bool busy, exitRequested, connected, failed;
        private string stage = "idle";

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

        private Action confirmUpdate;

        internal MainWindow(Action confirmUpdate = null)
        {
            this.confirmUpdate = confirmUpdate;
            Text = "VD-Offline   ·   洛奇英雄传：反抗命运";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            BackColor = Color.FromArgb(12, 14, 18);
            StartPosition = FormStartPosition.CenterScreen;
            var area = Screen.FromPoint(Cursor.Position).WorkingArea;
            float scale;
            using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
            MinimumSize = new Size(Math.Min(area.Width, (int)(800 * scale)), Math.Min(area.Height, (int)(600 * scale)));
            ClientSize = new Size(Math.Min(area.Width - 36, (int)(1180 * scale)), Math.Min(area.Height - 76, (int)(770 * scale)));
            Shown += Initialize;
            FormClosing += ClosingWindow;
        }

        private void Appearance()
        {
            int dark = options.theme == "dark" ? 1 : 0;
            if (Environment.OSVersion.Version.Major >= 10) DwmSetWindowAttribute(Handle, 20, ref dark, sizeof(int));
            if (browser != null && browser.CoreWebView2 != null) browser.ZoomFactor = options.zoom / 100.0;
        }

        private async void Initialize(object sender, EventArgs args)
        {
            try
            {
                Appearance();
                browser = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = BackColor };
                Controls.Add(browser);
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Paths.App, "config", "WebView2"));
                if (IsDisposed) return;
                await browser.EnsureCoreWebView2Async(env);
                if (IsDisposed) return;
                Appearance();
                var core = browser.CoreWebView2;
                core.Settings.AreDefaultContextMenusEnabled = false;
                core.Settings.AreDevToolsEnabled = false;
                core.Settings.AreHostObjectsAllowed = false;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.IsZoomControlEnabled = false;
                core.Settings.AreBrowserAcceleratorKeysEnabled = false;
                core.Settings.IsPasswordAutosaveEnabled = false;
                core.Settings.IsGeneralAutofillEnabled = false;
                core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
                core.WebResourceRequested += (s, e) => Serve(env, e);
                core.NavigationStarting += (s, e) => { e.Cancel = e.Uri != Program.Page; };
                core.NewWindowRequested += (s, e) => { e.Handled = true; };
                core.PermissionRequested += (s, e) => { e.State = CoreWebView2PermissionState.Deny; };
                core.DownloadStarting += (s, e) => { e.Cancel = true; };
                core.WebMessageReceived += Receive;
                core.NavigationCompleted += (s, e) => { if (!e.IsSuccess) Fallback(e.WebErrorStatus.ToString()); };
                core.ProcessFailed += (s, e) =>
                {
                    if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                        e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                        Fallback(e.ProcessFailedKind + " · " + e.Reason + " (" + e.ExitCode + ")");
                };
                core.Navigate(Program.Page);
            }
            catch (Exception ex) { Fallback(ex.Message); }
        }

        private void Fallback(string detail)
        {
            if (IsDisposed || failed) return;
            if (confirmUpdate != null) { Close(); return; }
            failed = true;
            connected = false;
            if (browser != null) browser.Visible = false;
            var text = new Label {
                Text = "无法加载启动器界面\r\n\r\n请确认已安装 Microsoft Edge WebView2 Runtime (x64)，并允许它在当前桌面运行。\r\n\r\n"
                    + detail + (session != null ? "\r\n关闭窗口可请求停止本局。" : ""),
                TextAlign = ContentAlignment.MiddleCenter, Dock = DockStyle.Fill,
                Font = new Font("Microsoft YaHei UI", 12), ForeColor = Color.AntiqueWhite, Padding = new Padding(40)
            };
            Controls.Add(text);
            text.BringToFront();
        }

        private static string ImageType(string file)
        {
            switch ((Path.GetExtension(file) ?? "").ToLowerInvariant())
            {
                case ".jpg": case ".jpeg": return "image/jpeg";
                case ".png": return "image/png";
                case ".webp": return "image/webp";
                default: return null;
            }
        }

        private void Serve(CoreWebView2Environment env, CoreWebView2WebResourceRequestedEventArgs e)
        {
            Uri uri;
            Stream stream = null;
            string mime = "text/plain";
            if (Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out uri) && uri.GetLeftPart(UriPartial.Authority) == Program.Origin)
            {
                string name = uri.AbsolutePath.Substring(1);
                if (Program.Resources.TryGetValue(name, out mime)) stream = Program.Resource(name);
                else if (name == "background" && (mime = ImageType(options.background)) != null)
                {
                    try { stream = File.OpenRead(options.background); }
                    catch (IOException) { }
                    catch (UnauthorizedAccessException) { }
                }
            }
            bool found = stream != null;
            const string headers = "\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nContent-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'";
            e.Response = env.CreateWebResourceResponse(stream ?? new MemoryStream(), found ? 200 : 404, found ? "OK" : "Not Found",
                "Content-Type: " + (found ? mime : "text/plain") + headers);
        }

        private void Send(object value)
        {
            if (IsDisposed || !connected) return;
            browser.CoreWebView2.PostWebMessageAsJson(json.Serialize(value));
        }

        private void Log(string message)
        {
            if (IsDisposed || !IsHandleCreated) return;
            if (InvokeRequired)
            {
                try { BeginInvoke(new Action<string>(Log), message); } catch (InvalidOperationException) { }
                return;
            }
            Send(new { type = "log", line = DateTime.Now.ToString("HH:mm:ss") + "  " + message });
        }

        private void Notify(string message, bool error = false)
        {
            Log((error ? "[错误] " : "") + message);
            Send(new { type = "notice", message, error });
        }

        private void Phase(string name)
        {
            stage = name;
            Send(new { type = "phase", stage, busy });
        }

        private void State()
        {
            if (checks == null) return;
            string ini = Paths.Ini(options.game);
            bool editable = ini.Length != 0 && checks.Checks.Exists(c => c.key == "game" && c.ok);
            string bg = options.background;
            Send(new {
                type = "state", options, profiles, checks = checks.Checks, ready = checks.Ready, stage, busy,
                version = Program.Version, ini, iniExists = File.Exists(ini), canPatch = editable,
                canRestore = editable && File.Exists(ini + ".vd_backup"),
                custom = File.Exists(bg) && ImageType(bg) != null, python = checks.Python
            });
        }

        private async Task RefreshChecks()
        {
            profiles = await Task.Run(() => Profiles.List(Paths.Saves));
            checks = await Task.Run(() => new Preflight(options, profiles));
            State();
        }

        private void Display()
        {
            Send(new { type = "display", value = GameIni.ReadDisplay(Paths.Display) });
        }

        private string Pick(bool game)
        {
            using (var dialog = new OpenFileDialog {
                Title = game ? "选择 Vindictus.exe" : "选择主画面背景",
                Filter = game ? "游戏程序|Vindictus.exe" : "背景图片|*.jpg;*.jpeg;*.png;*.webp",
                CheckFileExists = true, RestoreDirectory = true, Multiselect = false })
            {
                if (dialog.ShowDialog(this) != DialogResult.OK) return null;
                if (game)
                {
                    string selected = Paths.SelectedGame(dialog.FileName);
                    if (selected.Length == 0)
                        throw new InvalidDataException(@"请选择游戏目录内的 Vindictus\Binaries\Win64\Vindictus.exe。");
                    return selected;
                }
                if (!game && ImageType(dialog.FileName) == null) throw new InvalidDataException("请使用 PNG、JPEG 或 WebP 图片。");
                return dialog.FileName;
            }
        }

        private void UpdateStatus(string message, int percent, bool error = false)
        {
            Send(new { type = "update", message, percent, error });
            if (error || percent < 0 || percent == 100) Log(message);
        }

        private async Task UpdateProgram(bool local)
        {
            string path = null;
            using (var operation = new CancellationTokenSource())
            try {
                updating = operation;
                Updater.Idle();
                if (local) {
                    using (var picker = new OpenFileDialog { Title = "选择受信任来源的 VD 更新包",
                            Filter = "VD-Offline 更新包|VD-Offline-*-win-x64.zip", RestoreDirectory = true }) {
                        if (picker.ShowDialog(this) != DialogResult.OK) return;
                        path = picker.FileName;
                    }
                    if (MessageBox.Show(this, "离线校验只能确认文件与同目录清单一致。请确认这两个文件都来自可信发布者。\n\n安装后将重新打开启动器。继续吗？",
                            "安装本地更新", MessageBoxButtons.YesNo, MessageBoxIcon.Question,
                            MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                }
                Action<string,int> progress = (s,n) => BeginInvoke(new Action(() => UpdateStatus(s,n)));
                if (await Task.Run(() => Updater.Prepare(path, progress, updating.Token))) exitRequested = true;
            } catch (WebException e) {
                using (var response = e.Response as HttpWebResponse)
                    UpdateStatus(response != null && response.StatusCode == HttpStatusCode.NotFound ?
                        "发布页暂未提供兼容更新包，当前版本仍可使用。" : "无法连接发布页，请稍后重试或在关于页选择本地更新包。", -1, true);
            } catch (Exception e) { UpdateStatus(e.Message, -1, true); }
            finally { updating = null; }
        }

        private async Task Start()
        {
            await RefreshChecks();
            if (exitRequested) return;
            if (!checks.Ready) throw new InvalidOperationException("运行条件尚未满足，请先处理检查中的提示。");
            string profile = Profiles.Resolve(Paths.Saves, options.profile);
            session = new Session(Log, Phase);
            try { await session.Run(profile, checks.Python, options.game, checks.Runner, options.capture); }
            finally
            {
                session = null;
                Phase("idle");
            }
            if (!exitRequested) await RefreshChecks();
        }

        private async void Receive(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            if (failed || e.Source != Program.Page || e.WebMessageAsJson.Length > 4096) return;
            Dictionary<string, object> msg;
            try { msg = json.Deserialize<Dictionary<string, object>>(e.WebMessageAsJson); }
            catch (ArgumentException) { return; }
            if (msg == null || !msg.ContainsKey("action")) return;
            string action = msg["action"] as string;
            bool justUpdated = confirmUpdate != null;
            if (justUpdated) {
                if (action != "ready") return;
                try { confirmUpdate(); }
                catch { Close(); return; }
                confirmUpdate = null;
            }
            string value = msg.ContainsKey("value") ? msg["value"] as string : "";
            if (action == "stop" && session != null) { session.Stop(); Phase("stopping"); return; }
            if (action == "ready" && connected) { State(); return; }
            if (connected && (action == "project" || action == "copyProject")) {
                try {
                    if (action == "project")
                        Process.Start(new ProcessStartInfo(Program.ProjectUrl) { UseShellExecute = true });
                    else {
                        Clipboard.SetText(Program.ProjectUrl);
                        Notify("已复制 GitHub 项目地址。");
                    }
                } catch (Exception) { Notify("无法打开或复制，请手动访问 " + Program.ProjectUrl, true); }
                return;
            }
            if (busy) return;
            busy = true;
            if (action == "ready") connected = true;
            if (justUpdated) Notify("已更新至 " + Program.Version + "。");
            Phase(stage);
            try
            {
                switch (action)
                {
                    case "ready":
                        options.game = await Task.Run(() => Paths.Game(options.game));
                        await RefreshChecks();
                        Log("VD-Offline · " + Program.Version + "，运行前检查已完成。");
                        Display();
                        break;
                    case "refresh":
                        if (!Paths.IsGame(options.game)) options.game = await Task.Run(() => Paths.Game(options.game));
                        await RefreshChecks();
                        Notify("运行前检查已更新。");
                        break;
                    case "start": await Start(); break;
                    case "update": case "updateLocal": await UpdateProgram(action == "updateLocal"); break;
                    case "browse":
                        string exe = Pick(true);
                        if (exe == null) return;
                        string previousGame = options.game;
                        options.game = exe;
                        try { options.Save(Paths.Config); }
                        catch
                        {
                            options.game = previousGame;
                            throw;
                        }
                        await RefreshChecks();
                        Notify("已保存游戏路径。");
                        break;
                    case "patch": case "restore":
                        if (Paths.GameRunning()) throw new InvalidOperationException("请先退出游戏。");
                        if (!Paths.IsGame(options.game)) throw new InvalidOperationException("请先选择游戏程序。");
                        string ini = Paths.Ini(options.game);
                        bool creating = action == "patch" && !File.Exists(ini);
                        if (action == "patch") GameIni.Patch(ini); else GameIni.Restore(ini);
                        await RefreshChecks();
                        Notify(creating ? "已创建 UserGame.ini 并指向本地服务。" :
                               action == "patch" ? "UserGame.ini 已指向本地服务。" : "已从 .vd_backup 还原游戏配置。");
                        break;
                    case "new":
                    {
                        string python = Paths.Python();
                        await Task.Run(() => Profiles.Create(Paths.Saves, value, python));
                        options.profile = value;
                        options.Save(Paths.Config);
                        await RefreshChecks();
                        Notify("已创建并选中全新空白存档，点击开始即可创建新角色。");
                        break;
                    }
                    case "select":
                        Profiles.Resolve(Paths.Saves, value);
                        options.profile = value;
                        options.Save(Paths.Config);
                        await RefreshChecks();
                        Notify("已切换当前存档。");
                        break;
                    case "folder":
                        Process.Start(new ProcessStartInfo(Profiles.Resolve(Paths.Saves, value)) { UseShellExecute = true });
                        break;
                    case "backup":
                    {
                        Updater.Idle();
                        string python = Paths.Python();
                        if (python == "") throw new InvalidOperationException("备份需要可用的 Python 运行时。");
                        string target = await Task.Run(() => Profiles.Backup(Paths.Saves, options.profile, Path.Combine(Paths.App, "backups"), python));
                        Notify("已备份至 " + target);
                        break;
                    }
                    case "display":
                        if (Paths.GameRunning()) throw new InvalidOperationException("请先退出游戏。");
                        GameIni.SaveDisplay(Paths.Display, json.ConvertToType<DisplaySettings>(msg["value"]));
                        Display();
                        Notify("已保存画面和语言设置。");
                        break;
                    case "theme": case "zoom": case "capture": case "background": case "resetImage":
                        if (action == "theme") options.theme = options.theme == "dark" ? "light" : "dark";
                        if (action == "zoom" && Settings.ValidZoom(Convert.ToInt32(value))) options.zoom = Convert.ToInt32(value);
                        if (action == "capture") options.capture = (bool)msg["value"];
                        if (action == "background")
                        {
                            string file = Pick(false);
                            if (file == null) return;
                            options.background = file;
                        }
                        if (action == "resetImage") options.background = "";
                        options.Save(Paths.Config);
                        Appearance();
                        State();
                        break;
                }
            }
            catch (Exception ex) { Notify(ex.Message, true); }
            finally
            {
                busy = false;
                Phase(stage);
                if (exitRequested) Close();
            }
        }

        private void ClosingWindow(object sender, FormClosingEventArgs e)
        {
            if (!busy) return;
            e.Cancel = true;
            if (exitRequested) return;
            if (updating != null) updating.Cancel();
            if (session != null)
            {
                if (MessageBox.Show(this, "停止本局并退出启动器？", "VD-Offline", MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                session.Stop();
                Phase("stopping");
            }
            exitRequested = true;
        }
    }
}
