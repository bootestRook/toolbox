任务指引 / Quest Guide (UE4SS) 1.1.0

语言
指引自动跟随游戏的界面文字语言。在游戏设置中选 English 即显示英文，中文设置显示简体中文指引。英文覆盖界面、任务说明、章节路线和提示。攻略长注释为首轮翻译。

手动安装
1. 退出游戏，安装《影之刃零》适用的 UE4SS。本包对应 Steam build 26367565。
2. 解压 ZIP，把里面的 ProjectPBZ 和 platform 两个文件夹复制到游戏根目录，选择合并文件夹。可从 Steam 的“管理 → 浏览本地文件”打开根目录。
3. 启动游戏并打开任务页。若 UE4SS 的 mods.txt 明确写有 PBZQuestGuide : 0，把该行改为 PBZQuestGuide : 1。

更新时，先备份并移走下面两个任务指引目录，再复制新版。卸载时移走这两个目录。若曾启用地图联动，再按下方说明撤回兼容入口。
  ProjectPBZ/Content/JavaScript/UE4SSQuestGuide
  platform/steam/ue4ss/Mods/PBZQuestGuide
从更早的 PBZModLoader 或 pak 版本迁移时，先停用旧版任务指引。

可选地图联动
仅在需要场景方向和距离、Boss 标记或部分收集来源状态时设置。先安装并启用 Map Tracker Plus 1.0.3 的 UE4SS/Lua 版，退出游戏，然后备份其入口文件：
  platform/steam/ue4ss/Mods/PbzMapTracker/Scripts/main.lua
用文本编辑器把 Extras/MapCompatLoader.lua 的全文粘贴到这个 main.lua 的最开头。保留原来的脚本内容，用 UTF-8 保存。如果文件已经以 PBZQuestGuide compatibility BEGIN 开头，沿用已有联动即可。要撤回联动，移除文件开头从 BEGIN 到 END 的兼容区块。

另装 PbzModConfig 1.0.0 可在“系统 → 模组 → 任务指引”调整设置。

Language
The guide follows the game’s text language. Choose English in the game settings for English, or Chinese for the Simplified Chinese guide. The first English pass covers the interface, objectives, chapter routes and guidance notes.

Manual installation
1. Close the game and install UE4SS for Phantom Blade Zero. This package targets Steam build 26367565.
2. Extract the ZIP. Copy its ProjectPBZ and platform folders into the game root and merge them with the existing folders. Open the game root through Steam → Manage → Browse local files.
3. Start the game and open the quest screen. If the UE4SS mods.txt explicitly lists PBZQuestGuide : 0, change that entry to PBZQuestGuide : 1.

To update, back up and move the two Quest Guide folders listed below before copying the new files. To uninstall, move those folders out of the game root. If you enabled the map integration, remove the compatibility block as described below.
  ProjectPBZ/Content/JavaScript/UE4SSQuestGuide
  platform/steam/ue4ss/Mods/PBZQuestGuide
If migrating from an older PBZModLoader or pak edition, disable the old Quest Guide entry first.

Optional map integration
Use this for scene direction and distance, Boss markers, or supported collectible-source status. Install and enable the UE4SS/Lua edition of Map Tracker Plus 1.0.3. Close the game and back up its entry file:
  platform/steam/ue4ss/Mods/PbzMapTracker/Scripts/main.lua
Paste the entire contents of Extras/MapCompatLoader.lua at the beginning of that main.lua. Keep the original script below it and save as UTF-8. If the file already begins with PBZQuestGuide compatibility BEGIN, use the existing link. To remove the integration, remove the compatibility block from BEGIN through END at the top of the file.

PbzModConfig 1.0.0 optionally adds a Quest Guide settings page under System → Mods.

The first English pass for longer notes used the Helsinki-NLP OPUS-MT Chinese-to-English model.
https://huggingface.co/Helsinki-NLP/opus-mt-zh-en
