# VD-Offline · Demo Preview

[**下载 v1.1.0 Windows x64 完整包 / Download for Windows x64**](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.0/VD-Offline-1.1.0-win-x64-full.zip) · [中文公告](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.0#简体中文) · [English notes](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.0#english)

VD-Offline 为《Vindictus: Defying Fate》Demo 提供本地离线服务和桌面启动器。由 **Echo Works / Auth3r** 维护，免费提供，严禁倒卖。请自备合法取得的对应版本 Demo。项目不包含游戏本体或玩家存档。

**新玩家和旧 Python 版玩家都只需下载上面的完整包。** 这是首个带图形启动器的公开版本，已附 Python 和所需依赖。GitHub 的 Source code 是开发用源码。以后的版本可在启动器里检查更新。

## 开始游戏

1. 使用 Windows x64、.NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。将完整包解压到可写的新目录，保留里面的目录结构。无需放进游戏安装目录。
2. 要接着玩旧档，先关闭旧版游戏和服务，备份旧版的 `saves`。把要继续的整个存档目录复制到新包的 `saves` 下，例如 `saves\live-play`。保留原目录，避免混用不同存档里的文件。
3. 双击 `启动VD离线版.bat`。在「设置」确认 `Vindictus.exe` 的位置。如果本地地址尚未配置，点「一键修补」。首次修补会保留 `UserGame.ini.vd_backup`，可通过「还原备份」恢复。
4. 在「存档管理」选择旧档，或者点「新建空白存档」。新档会自动选中，首次启动时初始化。旧档提示文件不完整时，请从完整备份重新复制。
5. 回到首页，确认各项检查通过，点击「开始游戏」。要保留当前进度的副本，请在结束游戏后使用「备份当前存档」。备份放在 `app\backups` 下。

## 本版进展

修复了部分重连后任务卡住、满包领取任务物品失败、换装误卸盾牌等问题。符合条件的角色进入拍照模式时会自动填好第一套八格动作。完整测试范围见[双语更新说明](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.0)。

**已知问题**　点击「卡布兰战利品」通行证仍可能闪退，建议暂时避开。传回北方废墟 01、02 号营地仍需重新点火。下一版优先处理这两项。首次手动拖入动作、搭档、铁匠及铭文功能仍有未验证或未完成部分。

## English

VD-Offline is a free local server and desktop launcher for the Vindictus: Defying Fate Demo. You need your own compatible copy of the game. Please do not resell this project.

1. **Download the [Windows x64 full package](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.0/VD-Offline-1.1.0-win-x64-full.zip)** and extract it into a new writable folder. This applies to returning Python users too. Python and its dependencies are included. Windows needs .NET Framework 4.8 and the Microsoft Edge WebView2 Runtime.
2. To bring over an old save, close the old game and server and back up `saves`. Copy the entire profile folder into the new `saves` directory, keeping the original intact.
3. Run `启动VD离线版.bat`. In Settings (设置), select `Vindictus.exe` if necessary. Click 一键修补 if the game needs to connect to the local server. The launcher keeps the original `UserGame.ini` as `UserGame.ini.vd_backup`.
4. In Save Management (存档管理), select the copied profile or click 新建空白存档. A new profile initializes on first launch. Return to Home and click 开始游戏. Backups are stored under `app\backups`.

The Battle Pass button can still crash the game. Campfires at Northern Ruins 01 and 02 may need relighting after fast travel. See the [release notes](https://github.com/Auth3r/VD-Offline/releases/tag/v1.1.0#english) for details.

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
