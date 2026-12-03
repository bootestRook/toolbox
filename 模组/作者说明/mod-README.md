# PBZ Free Map Teleport — 免费地图传送 / Free bell teleport

**版本 Version: 1.0.0** · 适用 / For: 影之刃零 Phantom Blade Zero (Steam)

---

## 中文

### 这是什么

让**游戏地图自带的铃铛传送免费**：不再扣「穿行符」，也不再弹消耗确认框。它**不替换任何游戏文件**，也**不会手动搬动角色**，传送仍然走游戏自己的引擎管线（关卡流送、loading 图、铃铛存档、关地图都照旧），所以不会把人传到脱离地图的地方。

配套加载器：**PBZModLoader**（设置项同时出现在 **PbzModConfig** 的游戏内菜单里）。

### 工作原理

游戏原版 `UI/Widget/Map.js` 的链路是：

```
readyToTeleport → tryTeleportByCharm → runTeleportGates（含"背包至少有 1 张穿行符"等检查）
                → confirmAndConsumeCharm（弹消耗确认框 → RemovePropsFromBackPack(1, 穿行符)）
                → doCharmTeleport → PerformanceSystemSubsystem.teleportToPoint(...)
```

本 mod 只在运行时把 `readyToTeleport` 包一层：确认目标是铃铛后，**直接调用游戏自己的 `doCharmTeleport`**，于是确认框和扣符那一步被跳过，传送本身仍是游戏原生实现。

### 设置（`ProjectPBZ\Content\Paks\~mods\PBZFreeTeleport.txt`，或游戏内菜单）

| 项 | 默认 | 说明 |
|---|---|---|
| `Enabled` | On | 总开关 |
| `FreeTeleport` | On | 开：确认铃铛时直接调 `doCharmTeleport`，不扣符；关：走原版确认并扣符流程 |
| `KeepGates` | Off | 开：先跑游戏自己的 `runTeleportGates`（移动状态、战斗、禁传区域、剧情关键段、附近铃铛、以及"背包至少 1 张符"）。注意最后一条：**0 张符时打开它反而传不了**；符本身两种情况下都不会被扣 |

### 安装

1. 退出游戏。
2. 把压缩包里的 `ProjectPBZ` 文件夹合并进**游戏根目录**。
3. 启动游戏，`loader.log` 里应有 `[PBZMOD] loaded pbz-free-teleport`。
4. 开地图 → 选铃铛 → 确认。日志 `ProjectPBZ\Content\Paks\~mods\PBZFreeTeleport.log` 应出现
   `free bell confirm: <id>` 与 `travelled to bell <id> with doCharmTeleport, no 穿行符 spent`。

### 注意

- 与 pak 版「FreeMapTeleport」**只留一个**：那个版本是整份替换 `Map.js`，会和本 mod、以及地图追踪类 mod 互相覆盖。
- 不扣符，所以也不再弹维护确认框；铃铛模式（从铃铛打开地图）与大地图的行为**保持原样**，本 mod 不接管。
- 传送失败时（拿不到目标坐标、`doCharmTeleport` 抛错）会**回退到游戏原流程**并在日志写明，不会吞掉你的点击。日志位于 `~mods\PBZFreeTeleport.log`，启动 6 秒后会额外写一份 `FreeTeleportDump.txt` 诊断文件。

### 致谢

- 感谢 **Deletriuz** 的 **FreeMapTeleport**（Nexus Mods: phantombladezero / mod 43）。本 mod 的思路来自它——"跳过扣符，直接调用游戏传送管线"；区别是不再整份替换 `Map.js`，而是在运行时挂钩，因此与其它 mod 更能共存。
- 感谢 **PBZModLoader** 与 **PbzModConfig** 的作者：加载器与设置协议让这种"零文件替换"的实现成为可能。
- 感谢 **pbz-map-tracker** 的作者：其公开代码提供了本游戏运行时接口（`MapInterface`、`PBZGameSystem`、子系统调用惯例）的关键线索，本 mod 的诊断能力也建立在这个基础上。

---

## English

### What it is

Makes the **game's own bell teleport free**: no 穿行符 (travel charm) is spent and the cost confirmation dialog no longer appears. It **replaces no game file** and **never moves the pawn by hand** — the travel still goes through the game's own engine pipeline (level streaming, loading screen, bell save, map close), so you never end up outside the loaded map.

Loader: **PBZModLoader** (the settings also appear in **PbzModConfig**'s in-game menu).

### How it works

The game's own chain in `UI/Widget/Map.js` is:

```
readyToTeleport → tryTeleportByCharm → runTeleportGates (includes "at least 1 charm in the bag")
                → confirmAndConsumeCharm (cost dialog → RemovePropsFromBackPack(1, charm))
                → doCharmTeleport → PerformanceSystemSubsystem.teleportToPoint(...)
```

This mod wraps `readyToTeleport` at run time: once the selection resolves to a bell, it calls the game's own **`doCharmTeleport`** directly. The dialog and the deduction are skipped; the travel itself is untouched game code.

### Settings (`ProjectPBZ\Content\Paks\~mods\PBZFreeTeleport.txt`, or the in-game menu)

| Key | Default | Meaning |
|---|---|---|
| `Enabled` | On | Master switch |
| `FreeTeleport` | On | On: confirm goes straight to `doCharmTeleport`, nothing is charged. Off: the stock dialog-and-charge flow |
| `KeepGates` | Off | On: run the game's `runTeleportGates` first (movement state, combat, blocked volume, story critical section, nearby bell, and “at least 1 charm”). Note that last gate: **with 0 charms this blocks travel**; the charm is never spent either way |

### Installation

1. Close the game.
2. Merge the `ProjectPBZ` folder from the archive into the **game root**.
3. Launch the game; `loader.log` should show `[PBZMOD] loaded pbz-free-teleport`.
4. Open the map → select a bell → confirm. `ProjectPBZ\Content\Paks\~mods\PBZFreeTeleport.log` should show
   `free bell confirm: <id>` and `travelled to bell <id> with doCharmTeleport, no 穿行符 spent`.

### Notes

- Keep only **one** of this and the pak version “FreeMapTeleport”: that one replaces all of `Map.js`, which clashes with this mod and with map-tracker style mods.
- Nothing is charged, so the cost dialog is gone. Bell mode (map opened at a bell) and the big map are **left untouched** — this mod does not take them over.
- If travel cannot be made (no destination transform, `doCharmTeleport` throws), it **falls back to the game's own flow** and says so in the log instead of swallowing the click. Log: `~mods\PBZFreeTeleport.log`; a `FreeTeleportDump.txt` diagnostic is written 6 s after start.

### Credits

- **Deletriuz** for **FreeMapTeleport** (Nexus Mods: phantombladezero / mod 43). The idea — skip the charm cost and call the game's own transport — comes from that mod. The difference is that this one hooks at run time instead of replacing `Map.js`, so it coexists with other mods.
- The authors of **PBZModLoader** and **PbzModConfig**: the loader and its settings protocol are what make a zero-file-replacement implementation possible.
- The author of **pbz-map-tracker**: their public code supplied the key leads for this game's runtime interfaces (`MapInterface`, `PBZGameSystem`, subsystem calling conventions), and this mod's diagnostics build on that.
