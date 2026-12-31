# VD-Offline v1.1.3 · 裂隙与冰川谷打通、箱子掉落与武器图纸、新档全链路修复

[**下载 Windows x64 完整包 / Download the full Windows x64 package**](https://github.com/Auth3r/VD-Offline/releases/download/v1.1.3/VD-Offline-1.1.3-win-x64-full.zip) · [简体中文](#简体中文) · [English](#english)

## 简体中文

这是一次集中修玩法卡点和新建存档体验的大更新。旧版用户直接在启动器点「一键更新」就行，存档、备份和设置都会完整保留。

### 这次修了啥

- **裂隙卡死与后续雪山主线全部打通**：补齐了场景交互对象（`BattleLevelInfo`）的正确状态同步——北方废墟的裂隙现在会正常出现并能进入打 Boss，打完顺着推进即可解锁并进入**冰川谷（雪山）**；已点亮的篝火传回去也不用再反复重新点火了。
- **冰川谷打怪、裂隙 Boss、全图宝箱与拾取点全部正常出货**：
  - 冰川谷小怪与裂隙 Boss 击杀后正常给金币、经验、材料与技能点；
  - 覆盖北方废墟与冰川谷共 **88 个宝箱/拾取点**，开箱当场弹掉落并入包，开过的箱子重进图不会再刷回未开启状态。
- **铁匠铺 5 张武器设计图纸自动补发 & 制作修复**：对应主线阶段和副本 Boss 掉落的 5 张武器图纸（`设计图纸 I–V`）已接通；已经打过对应进度的老存档上线会自动补发到背包，并修好了老档制作武器时缺默认配色槽导致失败的问题。
- **新建存档体验彻底修顺**：
  - 启动器点「新建空白存档」会直接初始化干净的 0 角色空白档并自动选中，直接点开始就能玩；
  - 角色名现在**支持中文 / 日韩 / 英文 / 数字（2–10 字符）**，输中文不再弹「服务器连接失败」；
  - 修掉了建完角色进「难度选择」时卡死或直接断线的问题；
  - 新角色首次进游戏正常出生在**旅馆二楼**（不再错传到村口传送点），并防止未解锁多角色的老档打开角色信息界面闪退。
- **高硬盘负载下回城偶发断线修复**：SQLite WAL 模式改为 `PRAGMA synchronous=NORMAL`，消除了切图刷盘卡住数秒导致客户端等超时断线（`WinError 10053`）的问题，切图响应明显更快。

### 还没完全修好的（已知问题）

- **「卡布兰战利品」通行证入口**仍保持临时隐藏，避免点开闪退（存档里的任务进度与积分都保留着）。
- **造型室个别晒痕妆容**在室外可能出现脸部与身体色差，仍在继续排查。

### 怎么更新

- **v1.1.0 / v1.1.1 / v1.1.2 用户**：先关掉游戏和本地服务，在启动器首页点 **「一键更新」**，自动重启后在「关于」确认版本为 `v1.1.3`。
- **新玩家 / 旧 Python 版用户**：直接下载最上面的 `VD-Offline-1.1.3-win-x64-full.zip`，解压到一个可写目录（免装 Python、免装 WinDbg），双击 `启动VD离线版.bat` 即可。
- **手动离线更新**：把本次发布的 `vd-update.json` 和 `VD-Offline-1.1.3-win-x64.zip` 放到同一目录，在启动器「关于 → 选择本地更新包」里选该 ZIP 即可。

---

## English

v1.1.3 resolves the major progression blockers from the Rift into Ice Valley, fixes loot/chest/blueprint rewards, and polishes the brand-new save flow end-to-end.

### What's fixed

- **Rift progression & Ice Valley (snow mountain) unlocked**: Fixed `BattleLevelInfo` actor state sync so the Northern Ruins Rift spawns and runs properly, campfires stay lit after fast travel, and mainline progression flows cleanly into Ice Valley (`1002`).
- **Ice Valley monsters, Rift Boss & all 88 chests/pickups drop rewards**: Restored EXP/gold/material drops for Ice Valley enemies and Rift Boss fights, wired all 88 ruins/snow chests and pickups for instant reward popups and persistent opened state.
- **Weapon blueprints & crafting**: Wired all 5 weapon crafting blueprints (`I–V`) with automatic backfill on login for progressed saves, and fixed missing default weapon color slots during crafting.
- **Fresh-save flow fixed end-to-end**:
  - Launcher "New Blank Save" now initializes a ready-to-play 0-character profile and selects it automatically.
  - Character names now accept **2–10 Unicode alphanumeric characters (Chinese, Japanese, Korean, English, digits)** instead of rejecting non-ASCII names.
  - Fixed pre-Entry disconnects (`GOAL_EVENT_UPDATE` / `POSITION_UPDATE`) and Difficulty Selection freezes right after character creation.
  - Brand-new characters now spawn on the **Inn 2nd floor** (matching the original initial Town packet) instead of the outdoor village teleport point, and always receive non-null stat packs.
- **Eliminated map-transition disconnect stalls**: Switched SQLite WAL durability to `PRAGMA synchronous=NORMAL`, removing multi-second fsync stalls during heavy disk I/O that caused client ACK timeouts (`WinError 10053`).

### Known issues

- The **Battle Pass** menu entry remains temporarily disabled to avoid a client crash (all progress and points remain saved).
- Certain **Dressing Room tanning items** may show a face/body tone mismatch outdoors; investigation is ongoing.

### How to update

- **On v1.1.0 – v1.1.2**: Exit the game and local server, click **一键更新** on Home, and verify `v1.1.3` under About.
- **New install**: Download `VD-Offline-1.1.3-win-x64-full.zip`, extract to a writable folder, and run `启动VD离线版.bat` (no Python or WinDbg installation required).
- **Offline/manual update**: Place `vd-update.json` and `VD-Offline-1.1.3-win-x64.zip` in the same folder and select the ZIP under About → Local Update.
