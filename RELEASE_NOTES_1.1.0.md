# VD-Offline v1.1.0 · 首个桌面版 / First desktop release

[**下载完整包 / Download Windows x64**](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.0/VD-Offline-1.1.0-win-x64-full.zip) · [简体中文](#简体中文) · [English](#english) · [GitHub](https://github.com/Auth3r/VD-Offline)

## 简体中文

这次主要修复了断线后主线无法继续、背包满时任务卡住，以及换装时误脱装备的问题。桌面启动器也加入了存档管理和一键更新。

**新老玩家都只需下载上面的完整包。** 这是首个带图形启动器的公开版本，已附 Python 和依赖。解压到新文件夹，双击 `启动VD离线版.bat`。旧版玩家请先关闭游戏和服务，备份后把原来的整个存档目录复制到新包的 `saves` 下。其余两个文件供启动器检查和安装更新，无需手动下载。详见[安装说明](https://github.com/Auth3r/VD-Offline/blob/v1.1.0/README.md)。

### 本次改进

- **主线与存档**　修复了部分任务在重连后无法继续的问题，改善了裂隙解锁、单人副本引导记录和冰谷主线衔接。断线重登后，已领取的宝箱不会重复发奖。
- **背包与成长**　背包满时，主线领取药瓶的任务会保留在当前步骤，腾出一格后可以重试。角色达到 20 级后仍有正常掉落。材料不足时，解锁技能不会扣除能力点。
- **装备与铁匠铺**　修复了换装时误脱盾牌、部分固定色服装仍能染色，以及旧档饰品数据异常导致背包查询断线的问题。铁匠铺的制作记录会过滤重复武器、衣服和其他职业的武器。无法确认原值的饰品不会自动重置。
- **拍照模式**　没有已保存的预设、背包里八个默认动作各有一件时，第一套会自动填好。先编辑第二套也能保留第一套。实机测试中，预先配置的八格动作正常显示，四次使用均成功。
- **桌面启动器**　双击 `启动VD离线版.bat` 会先打开启动器。可以切换、备份存档或新建空白存档。新档首次启动时自动初始化，文件不完整的旧档会提示并停止。首页和「关于」页都能一键更新、打开 GitHub 主页或复制项目地址。

### 下一版优先修复

- **通行证（卡布兰战利品）**　点击入口仍有闪退风险。下一版的目标是点击后游戏不崩溃，暂不涉及通行证任务或领奖功能。
- **篝火**　传回北方废墟 01、02 号已解锁营地后，仍会提示重新点火。下一版将优先修复点亮状态，让玩家传回后可以直接休息。这次复测没有发现重复发奖或额外推进探索和剧情。

### 其他已知问题

首次把动作拖入空格、保存后重登仍需实机验证。搭档出战和装备显示、铁匠制作与强化、铭文强化还没做完。四种技能材料的正常获取途径也尚未确认。

**测试范围**　离线自动化测试中，新档走完了 12 章、120 个目标。旧档也到达结局并成功重登，保留 116 个目标，没有补记此前跳过的四项。完整主线还需要实机通关验证。启动器在隔离环境中通过了模拟升级和失败回滚测试，从 GitHub 下载到安装的完整流程仍待实测。

反馈问题时，请注明版本、新档或旧档、所在地图和触发问题的操作。请不要公开上传个人存档或账号信息。

---

## English

This preview focuses on quests that stalled after a disconnect, a full inventory blocking story progress, and gear changes that could unequip the wrong item. The new desktop launcher also adds save management and one-click updates.

**Everyone, including users of the Python preview, should download only the full package linked above.** This first desktop release includes Python and its dependencies. Extract it to a new folder and run `启动VD离线版.bat`. To resume a save, close the old game and server, make a backup, and copy the complete profile folder into the new `saves` directory. The launcher handles the other two files automatically. See the [setup guide](https://github.com/Auth3r/VD-Offline/blob/v1.1.0/README.md#english).

### What's changed

- **Story and saves.** Fixed several quests that stalled after reconnecting. Improved Rift unlocks, tutorial progress in solo missions, and the transition to Ice Valley. Reconnecting no longer grants a second reward from an already looted chest.
- **Inventory and progression.** If there's no room for the quest flask, free up one slot and try again. The quest stays on that step. Enemies still drop loot at level 20. Failed skill unlocks no longer spend ability points when you're short on materials.
- **Equipment and crafting.** Fixed accidental shield removal, a bug that let players dye fixed-color outfits, and disconnects when opening inventories with invalid accessory data. The blacksmith's crafting history now filters out duplicate weapons, clothing, and weapons for other classes. Accessories won't be reset if their original settings are unknown.
- **Photo mode.** If you have no saved presets and own exactly one of each default emote, the first eight slots fill automatically. Editing the second preset first now keeps the first one intact. In a client test, a preconfigured preset displayed correctly and all four attempts to use an emote succeeded.
- **Desktop launcher.** In the desktop build, `启动VD离线版.bat` opens the launcher first. You can switch saves, back them up, or start a new one. New saves initialize on first launch. The launcher blocks incomplete saves to protect existing files. Home and About both offer one-click updates and let you open the GitHub page or copy its address.

### Priorities for the next version

- **Battle Pass.** Clicking the Battle Pass button can still crash the game. Our next fix will focus on preventing that crash. Changes to missions and reward claims are outside its scope.
- **Campfires.** Traveling back to unlocked camps 01 and 02 in the Northern Ruins still prompts you to light the fire again. We want previously lit fires to stay lit so you can rest right away. We found no duplicate rewards or extra exploration or story progress in this test.

### Other known issues

We still need to test dragging an emote into an empty slot for the first time, saving the preset, and signing back in with the game client. Companion deployment and gear display, blacksmith crafting and upgrades, and inscription upgrades are unfinished. We haven't confirmed how to obtain four skill materials through normal play.

**Test coverage.** Automated offline tests completed all 12 chapters and 120 objectives on a fresh save. An older save reached the ending and loaded again with 116 objectives. The four objectives it had skipped were left incomplete. A full playthrough in the game client is still pending. Simulated launcher upgrades and rollback passed in isolation. We haven't yet tested downloading and installing an update from GitHub end to end.

When reporting an issue, please include your version, whether you started fresh or resumed an older save, the map, and the steps to reproduce it. Please keep personal saves and account details out of public reports.
