# VD-Offline v1.1.1 · 游戏路径修复 / Game path fixes

[**下载 Windows x64 完整包 / Download the full package**](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.1/VD-Offline-1.1.1-win-x64-full.zip) · [简体中文](#简体中文) · [English](#english)

## 简体中文

**已经在用 v1.1.0？** 退出游戏并关闭本地服务，在启动器首页点「一键更新」。等启动器自动重开后，在「关于」确认版本为 v1.1.1。存档、备份和启动器设置保留。

**首次安装或使用旧 Python 版？** 只需下载上面的完整包。解压到新的可写目录，双击 `启动VD离线版.bat`。[安装与旧档迁移说明](https://github.com/Auth3r/VD-Offline/blob/v1.1.1/README.md)

### 本次改动

- 首页新增「选择游戏本体」。已找到游戏时也能更换，首次检查报错后仍可手动选择。原有的「设置 → 游戏程序 → 浏览…」继续可用。
- 恢复同级目录和上一级目录识别。推荐将 `VD-Offline` 和 `Vindictus Defying Fate Demo` 两个文件夹并排放置。把 `VD-Offline` 文件夹放在游戏根目录内也可以。
- 有多份游戏时，之前手动保存的有效路径优先。未指定时，启动器先找附近的游戏，再查常见安装位置。切换路径时若无法保存，继续使用原路径。
- 调整小窗口布局，让选择按钮更容易找到。

自动更新失败时，可以在「关于」中导入本地更新包。将 `vd-update.json` 和 `VD-Offline-1.1.1-win-x64.zip` 放在同一文件夹，再选择这个 ZIP。请只使用来自本项目的文件。

**已知问题**　这次只更新启动器。点击通行证「卡布兰战利品」仍可能闪退，北方废墟 01、02 号营地传回后仍可能需要重新点火。两项仍是后续游戏修复的重点。[其他已知问题与上一版测试范围](https://github.com/Auth3r/VD-Offline/blob/v1.1.0/RELEASE_NOTES_1.1.0.md#其他已知问题)

---

## English

**Already on v1.1.0?** Exit the game and stop the local server. Click 一键更新 on the launcher's Home page. After it restarts, open About (关于) and check for v1.1.1. Your saves, backups, and launcher settings stay in place.

**New player or coming from the Python preview?** Download only the full package above. Extract it into a new writable folder and run `启动VD离线版.bat`. See the [installation and save migration guide](https://github.com/Auth3r/VD-Offline/blob/v1.1.1/README.md#english).

### What's changed

- Use the new 选择游戏本体 button on Home to choose `Vindictus.exe`, even if the launcher already found a copy or the initial check failed. You can also use Browse in Settings.
- Restored detection when the `VD-Offline` folder sits next to `Vindictus Defying Fate Demo` or directly inside the game folder.
- Your saved path takes priority while it remains valid. Otherwise the launcher checks nearby folders before common installation locations. If saving a new selection fails, the previous path stays in use.
- Improved button placement in small windows.

If online updating fails, put `vd-update.json` and `VD-Offline-1.1.1-win-x64.zip` from this release in the same folder. Select that ZIP in the local update option under About.

**Known issues**　This release only changes the launcher. The Battle Pass button can still crash the game. Campfires at Northern Ruins 01 and 02 may still need relighting after fast travel. Both remain priorities for gameplay fixes. See [other known issues and previous test coverage](https://github.com/Auth3r/VD-Offline/blob/v1.1.0/RELEASE_NOTES_1.1.0.md#other-known-issues).
