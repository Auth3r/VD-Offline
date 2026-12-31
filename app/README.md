# VD-Offline 桌面启动器

日常双击根目录的 `启动VD离线版.bat`，打开 `app\candidate\VD.Launcher.exe`，再在窗口里选择存档并开始游戏。重新编译这个入口时用 `-Candidate`。保留整个 `app` 目录，EXE 旁需要三个 WebView2 DLL 和许可证。界面资源已嵌入 EXE。目标系统为 x64 Windows、.NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。

## 编译与检查

在项目根目录打开 PowerShell，运行以下命令。

```powershell
.\app\build.ps1 -Candidate
.\app\candidate\VD.Launcher.exe --self-test | Out-String
$LASTEXITCODE
```

自测使用临时配置和临时 INI，只读扫描现有存档。退出码 0 表示自测通过，运行前检查另列可用项。自测不会启动游戏或服务。

重新编译前先关闭目标目录中的启动器。同一个项目根下的两个入口共用服务端、设置和存档。隔离测试须使用独立根目录。

## 一键更新

窗口底部和「关于」页都提供 [GitHub 项目主页](https://github.com/Auth3r/VD-Offline) 和复制地址按钮。仅手动点击链接才会打开默认浏览器。

首页和关于页都可点「一键更新」。先退出游戏和本地服务。仅点击时向 GitHub 的 `Auth3r/VD-Offline` 公开发布页请求版本信息。发现更高版本后自动下载、核对 SHA-256 和组件清单、安装并重开启动器。无兼容包、网络中断、版本相同或检测到本地组件改动时保留现有程序。下载中关闭窗口可取消。

离线时从可信发布者取得同版本的 ZIP 和 `vd-update.json`，放在同一目录。在「关于」选择本地更新包并确认来源。校验和只能判断文件是否匹配清单。当前没有独立的发布者签名。老版 Python 预览包不能导入。

更新范围由构建时的明确清单决定，包括当前入口的 EXE、服务端模块和数据表。游戏、存档、备份、设置、运行日志、WebView2、Python 和 tools 不在范围内。安装失败会尝试恢复旧程序。若恢复被占用，请解除占用后重开原入口。修复完成之前，保留 `app\updates` 下的恢复记录和旧程序。

### 维护者生成兼容包

先递增 `Program.Build` 的三段版本号，重新编译，再运行以下命令。输出路径必须尚不存在。

```powershell
.\app\candidate\VD.Launcher.exe --pack-update .\tmp\vd-release-1.1.2 | Out-String
```

按示例版本，应得到 `vd-update.json` 和 `VD-Offline-1.1.2-win-x64.zip`。由维护者另行决定是否发布。在线检查读取最新正式 Release 的同名 JSON，并按其中的三段版本号从 `v1.1.2` 这样的标签下载对应 ZIP。只有同组件集合、同基础运行环境的版本才适用。

## 运行

- 优先使用项目根目录或 `app` 下的 `runtime\python\python.exe`，其次查找系统 Python。Windows x64 完整包已附 Python、SQLite 和 cryptography。自行构建时使用 Python 3.10+ 并安装根目录 requirements.txt 中的依赖。
- 首页检查 `Vindictus.exe`、本地地址、当前存档、Python、端口和启动引擎。首页的「选择游戏本体」和设置页的「浏览…」都可选择 Vindictus.exe，选中后会保存路径。启动器先用有效的已选路径，再依次检查启动器所在的项目根目录、根目录下的标准游戏文件夹、上一级目录、同级的标准游戏文件夹，最后查找常见磁盘位置和 Steam 库。标准游戏文件夹名为 `Vindictus Defying Fate Demo`。选中根目录同名程序时会查找同一安装中的 `Vindictus\Binaries\Win64\Vindictus.exe`。设置页显示配置目标 `Vindictus\Config\UserGame.ini`。文件缺失时点「创建配置」，已有文件点「一键修补」，首次修补保留原文件为 `UserGame.ini.vd_backup`。已有备份不会被覆盖。只有点击保存才写入画面、窗口模式和语言。
- 存档位于项目的 `saves\<目录名>`。当前宿主需要 `characters.sqlite3`、`gameplay-events.sqlite3`、`accounts.private.sqlite3` 和 `local-profile.private.json`。新建后自动选中空目录，首次启动由本地服务初始化这四个文件。若已有文件却缺件或为空，启动器会提示并停止。备份保存到 `app\backups`，每次均使用新的时间戳目录。
- 启动器偏好位于 `app\config\launcher-settings.json`。每局服务在 `app\runs` 使用独立目录。退出游戏或停止本局会请求宿主关闭。若游戏提示确认退出，请在游戏内完成确认。
- 请勿分发本地配置、存档、备份、WebView2 用户数据和运行日志。

## 接入原生引擎

`src\Session.cs` 中的 `RunnerFactory.Find()` 选择 `IGameRunner`。默认按顺序查找 `bin`、`app`、项目根目录、`launcher_native\bin` 中的 `VDGameRunner.exe`，使用 `--exe`、`--args` 和 `--cwd`。找不到时使用项目原有 x64 CDB 入口及其启动脚本。

将 Worker 2 的 `GamePatchRunner.cs` 放入 `app\src` 后重新编译即可优先使用内置引擎。构建脚本自动定义 `VD_EMBEDDED_RUNNER`，`EmbeddedRunner.Run` 在后台调用 `VdLauncher.Native.GamePatchRunner.Run` 并传入日志回调和取消令牌。无需复制其控制台入口。
