# VD-Offline (Demo Preview)

> **免费开源 · 严禁倒卖**  
> 本项目由 **Echo Works / Auth3r** 维护，仅包含独立离线服务端与启动器源码，**不包含且不修改任何游戏本体文件**。  
> 如果你是从闲鱼/淘宝等渠道付费购得本服务端，请立即申请退款。

**Vindictus: Defying Fate (Demo)** 的独立本地离线服务端抢鲜预览版（等待 2027-01-07 Beta 版后继续跟进更新）。

## 安装与启动说明（零 WinDbg，仅需 Python）

### 1. 环境要求
- **Python 3.11+**（请从 python.org 下载安装并勾选 `Add Python to PATH`，勿使用微软商店空壳 `python.exe`）
- **对应版本的 Vindictus: Defying Fate Demo 本体**（本仓库不含游戏本体）
- **无需安装 WinDbg / cdb.exe**，**无需手动改 `UserGame.ini`**（启动器会自动备份并写入本地连接配置）
- 依赖包 `cryptography`（`requirements.txt`）会在首次启动时自动安装（如离线环境可手动执行 `pip install -r requirements.txt`）

### 2. 文件夹放哪里？
**放哪都行，不用强行塞进游戏本体目录里**——最推荐放在游戏根目录**旁边**（同级目录）：
```text
D:\Games\
├── Vindictus Defying Fate Demo\   ← 游戏本体
└── VD-Offline\                    ← 本服务端文件夹
```
`launch_vd_offline.py` 会按以下顺序**自动查找 `Vindictus.exe`**：
1. 命令行参数 `--game-exe "完整路径\Vindictus.exe"`
2. 环境变量 `VD_GAME_EXE`
3. 根目录下的 `config.local.json`（可选）：
   ```json
   { "game_exe": "D:\\Games\\Vindictus Defying Fate Demo\\Vindictus\\Binaries\\Win64\\Vindictus.exe" }
   ```
4. 同级或上级目录下的 `Vindictus/Binaries/Win64/Vindictus.exe`
5. 各盘符根目录及常见 Steam 库路径下的 `Vindictus Defying Fate Demo`

### 3. 一键启动
双击根目录的 **`启动VD离线版.bat`**，或命令行运行：
```powershell
python launch_vd_offline.py
```
首次启动会自动创建 `saves/live-play/` 本地存档，并自动将游戏目录下的 `Vindictus/Config/UserGame.ini` 指向本地服务端（原文件自动备份为 `UserGame.ini.vd_backup`）。

## 当前已打通功能
- 独立本地登录、进主城 / 进副本 / 主线流程推进
- 打怪结算与官方 `DT_RewardData` 掉落表对齐（已移除测试药水 `20101002`）
- 账号等级曲线（Lv1–20）、属性成长与技能点（Perk）加成
- 血瓶（Flovian Flask）上限技能加成即时生效
- 419 件服装解锁与官方默认配色表
- 四职业默认主手武器自动装备兜底
- 营地传送（跨图 / 图内）与篝火休息
- 默认 8 个表情道具开号即领

## 已知问题（Demo Preview）
- **营地篝火模型状态**：地图传送与休息正常，但传回已激活营地时，场景内的 3D 篝火本体仍可能显示可重新激活（不影响功能）。
- **拍照模式左下角 8 格表情**：因预设写入触发客户端空指针崩溃（`0xd637ff`），本版主动保持 `vd_gesture_presets` 为空以确保稳定。
- **卡布兰战利品（Battle Pass）**：打开仍会触发客户端空指针闪退（`0xc3014b`）。
- **搭档系统 & 铁匠铺**：搭档实时出现/装备显示仍在排查；铁匠铺制造与强化尚未推进到对应主线阶段。

## 开发者说明
详细封包抓包日志（`rpc_captured`）默认关闭，本地排查时可临时设置：
```powershell
$env:VD_CAPTURE_RPC = "1"
```

## 目录说明
- `vd_server/`：独立离线服务端核心逻辑与最小兼容数据表（`vd_server/data/`）
- `tools/`：服务端依赖的编解码模块
- `win_launcher.py`：纯 Python `ctypes` 轻量启动器（替代 WinDbg / `cdb.exe`，不修改硬盘上的 `Vindictus.exe`）
- `launch_vd_offline.py` / `启动VD离线版.bat`：本地启动入口

本仓库**不含**任何游戏本体二进制、逆向内存 dump、个人存档或私钥。
