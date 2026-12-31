# VD-Offline · Demo Preview

[**下载 v1.1.2 Windows x64 完整包 / Download for Windows x64**](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.2/VD-Offline-1.1.2-win-x64-full.zip) · [中文公告](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.2#简体中文) · [English notes](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.2#english)

VD-Offline 为《Vindictus: Defying Fate》Demo 提供本地离线服务和桌面启动器。由 **Echo Works / Auth3r** 维护，免费提供，严禁倒卖。请自备合法取得的对应版本 Demo。项目不包含游戏本体或玩家存档。

**v1.1.0 和 v1.1.1 用户**　退出游戏和本地服务，点启动器首页的「一键更新」，自动重开后可在「关于」查看版本。

**新玩家和旧 Python 版玩家**　只需下载上面的完整包，已附 Python 和所需依赖。GitHub 的 Source code 是开发用源码。

## 开始游戏

1. 使用 Windows x64、.NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。将完整包解压到可写的新目录，保留里面的目录结构。推荐将 `VD-Offline` 与 `Vindictus Defying Fate Demo` 两个文件夹放在同一级，也支持将 `VD-Offline` 文件夹放到游戏根目录内。
2. 要接着玩旧档，先关闭旧版游戏和服务，备份旧版的 `saves`。把要继续的整个存档目录复制到新包的 `saves` 下，例如 `saves\live-play`。保留原目录，避免混用不同存档里的文件。
3. 双击 `启动VD离线版.bat`。如需手选，在首页点「选择游戏本体」，选择游戏目录下的 `Vindictus\Binaries\Win64\Vindictus.exe`。在「设置」确认配置路径为 `Vindictus\Config\UserGame.ini`。缺失时点「创建配置」，已有文件需要更改本地地址时点「一键修补」。修补前会备份原文件，已有的 `UserGame.ini.vd_backup` 会保留。
4. 在「存档管理」选择旧档，或者点「新建空白存档」。新档会自动选中，首次启动时初始化。旧档提示文件不完整时，请从完整备份重新复制。
5. 回到首页，确认各项检查通过，点击「开始游戏」。要保留当前进度的副本，请在结束游戏后使用「备份当前存档」。备份放在 `app\backups` 下。

## 本版进展

v1.1.2 修复了误选外层同名程序时的路径识别，支持点击创建缺失的 `UserGame.ini`，并临时停用「卡布兰战利品」通行证入口。存档中的解锁、任务进度、积分和领奖记录均保留。详情见[双语更新说明](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.2)。

**篝火问题尚未修复。** 已解锁的北方废墟 01、02 号营地传回后仍可能需要重新点火。通行证面板的闪退原因仍在排查，菜单过滤已通过离线验证，实际显示待确认。若入口仍可见，请暂时不要点击。首次手动拖入动作、搭档、铁匠及铭文功能仍有未验证或未完成部分。

## English

VD-Offline is a free local server and desktop launcher for the Vindictus: Defying Fate Demo. You need your own compatible copy of the game. Please do not resell this project.

**Already on v1.1.0 or v1.1.1?** Exit the game and stop the local server, then click 一键更新 on Home. Check the version under About (关于) after the launcher restarts.

1. **Download the [Windows x64 full package](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.2/VD-Offline-1.1.2-win-x64-full.zip)** and extract it into a new writable folder. This applies to returning Python users too. Python and its dependencies are included. Windows needs .NET Framework 4.8 and the Microsoft Edge WebView2 Runtime.
2. To bring over an old save, close the old game and server and back up `saves`. Copy the entire profile folder into the new `saves` directory, keeping the original intact.
3. Run `启动VD离线版.bat`. The launcher can sit next to the game folder or inside it. If needed, click 选择游戏本体 and select `Vindictus\Binaries\Win64\Vindictus.exe`. In Settings (设置), check the path to `Vindictus\Config\UserGame.ini`. Use 创建配置 to create a missing file or 一键修补 to update an existing one. The launcher preserves the original backup as `UserGame.ini.vd_backup`.
4. In Save Management (存档管理), select the copied profile or click 新建空白存档. A new profile initializes on first launch. Return to Home and click 开始游戏. Backups are stored under `app\backups`.

**Campfires are still unresolved.** Northern Ruins 01 and 02 may still need relighting after fast travel. v1.1.2 also temporarily disables the Battle Pass entry to avoid a crash. Saved progress and claims are preserved. The menu change has been checked offline and still needs in-game confirmation. If the entry is visible, please avoid it. See the [release notes](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.2#english).

## 源码构建 / Build from source

Windows x64，使用带 SQLite 的 Python 3.10+，在项目根目录的 PowerShell 中运行以下命令。完整包用户可跳过。

For a source checkout, use Python 3.10+ with SQLite and run these commands in PowerShell from the repository root. Skip this step when using the full package.

```powershell
python -m pip install -r requirements.txt
.\app\build.ps1 -Candidate
.\启动VD离线版.bat
```

[启动器构建与更新说明 / Launcher guide](https://github.com/Auth3r/VD-Offline/blob/main/app/README.md) · [GitHub 项目主页 / Project](https://github.com/Auth3r/VD-Offline)

完整包随附第三方许可，见 `app\candidate\LICENSE.txt`、`runtime\python\LICENSE.txt` 及 `runtime\python\Lib\site-packages\*.dist-info\licenses`。使用或分发相关组件须遵守相应条款，包括 Python 许可中的 Windows 组件分发限制。

The full package includes third-party licenses in the paths above. Use and redistribution of the bundled components are subject to those terms, including the Windows redistribution terms in the Python license.
