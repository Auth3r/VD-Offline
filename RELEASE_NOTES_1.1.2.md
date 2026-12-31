# VD-Offline v1.1.2 · 本地配置修复与战利品入口临时停用 / Local configuration fix and temporary Battle Pass change

[**下载 Windows x64 完整包 / Download the full Windows x64 package**](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.2/VD-Offline-1.1.2-win-x64-full.zip) · [简体中文](#简体中文) · [English](#english)

## 简体中文

**篝火问题尚未修复。** 北方废墟 01、02 号营地即使已经解锁，传回去仍可能需要重新点火。地图传送仍可使用，无需重建存档。

### 本次改动

- **启动器可补建 `UserGame.ini`。** 选中游戏后，设置页会显示配置文件的实际路径。如果文件缺失，点击首页「本地配置」或设置页「创建配置」。如果文件已有其他地址，点击「一键修补」。首次修补已有文件时会保留 `UserGame.ini.vd_backup`，已有备份不会被覆盖。
- **修正游戏本体识别。** 如果选中了游戏根目录下的同名程序，启动器会在同一份安装中查找 `Vindictus\Binaries\Win64\Vindictus.exe`。找不到时请用「选择游戏本体」指定该文件。配置应位于游戏目录下的 `Vindictus\Config\UserGame.ini`。
- **临时停用「卡布兰战利品」通行证入口。** 为规避打开面板时的卡死或闪退，离线服务暂时从菜单解锁列表中移除这一项。存档里的解锁记录、任务进度、积分和领奖记录均保留，其他菜单不变。面板本身的闪退原因仍在排查。新旧档的菜单数据已通过离线检查，客户端是否隐藏或禁用该入口还需实机确认。如果仍能看到入口，请暂时不要点击。

### 如何更新

- **使用 v1.1.0 或 v1.1.1**　退出游戏和本地服务，点击启动器首页「一键更新」。自动重开后在「关于」确认版本为 v1.1.2。更新保留存档、备份和启动器设置。
- **首次安装或从旧 Python 版迁移**　只需下载上方完整包，解压到新的可写目录，双击 `启动VD离线版.bat`。[安装与旧档迁移说明](https://github.com/Auth3r/VD-Offline/blob/v1.1.2/README.md)
- **手动导入更新**　将本次发布的 `vd-update.json` 与 `VD-Offline-1.1.2-win-x64.zip` 放在同一文件夹，在「关于」的本地更新选项中选择该 ZIP。

---

## English

**The campfire issue is still unresolved.** Returning to Northern Ruins campsites 01 and 02 may still require you to relight the fire, even after unlocking them. Fast travel remains available. You can keep using your existing save.

### What changed

- **Create a missing `UserGame.ini`.** Settings now shows the file path for the selected game. If the file is missing, click 本地配置 on Home or 创建配置 in Settings. If the file points elsewhere, select 一键修补. The launcher backs up an existing file as `UserGame.ini.vd_backup` before the first repair and preserves any earlier backup.
- **Improved game selection.** If you select the outer executable, the launcher looks for `Vindictus\Binaries\Win64\Vindictus.exe` in the same installation. If needed, select that file manually with 选择游戏本体. The expected configuration path is `Vindictus\Config\UserGame.ini` under the game folder.
- **Temporarily disabled the Battle Pass menu entry (卡布兰战利品).** Opening the panel can freeze or crash the game. The offline server now omits this entry from the menu unlock list. Your saved unlocks, mission progress, points, reward claims and other menu entries are preserved. The underlying crash remains unresolved. Offline checks passed for new and existing saves. We still need to confirm how the client displays the change. If the entry remains visible, please avoid opening it.

### How to update

- **On v1.1.0 or v1.1.1** — Exit the game and stop the local server. Click 一键更新 on Home, then check for v1.1.2 under About (关于) after the launcher restarts. Saves, backups and launcher settings stay in place.
- **New installation or migration from the Python preview** — Download only the full package above, extract it into a new writable folder and run `启动VD离线版.bat`. See the [installation and migration guide](https://github.com/Auth3r/VD-Offline/blob/v1.1.2/README.md#english).
- **Manual update** — Place `vd-update.json` and `VD-Offline-1.1.2-win-x64.zip` from this release in the same folder. Select this ZIP using the local update option under About.
