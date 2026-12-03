# Stable library entries. Only one workspace is published for each game.
GAMES = [
    dict(id="dream",name="梦之形",en="Shape of Dreams",app=2444750,folder="Shape of Dreams",marker="Shape of Dreams.exe",kind="配装手册",version="手册 1.9.4",features="角色配装、记忆与精粹、掉落预设、档案资源、星轨进度",intro="搭配记忆与精粹，保存下一局的配装，也可以在手册里管理星轨进度。",mods=["bridge","training","chosen"]),
    dict(id="dragon",name="龙之剑",en="DragonSword: Awakening",app=4570720,folder="DragonSword  Awakening",marker="DSClient.exe",kind="存档工坊",version="11 月 30 日版",features="存档槽、装备主副词条、料理、宝石与业力",intro="选择本地存档，在同一处编辑装备和背包。写入前由工坊备份原存档。"),
    dict(id="meteor",name="落星",en="MeteoriteFall",app=3324610,folder="METEORITEFALL",marker="Game/METEORITEFALL.exe",kind="实时修改",version="11 月 25 日版",features="队伍生存、角色属性、物品与蓝图、自动战斗和战后存档",intro="部署连接脚本后重新进入游戏，即可读取当前队伍、资源和物品目录。",mods=["meteor"]),
    dict(id="blade",name="影之刃零",en="Phantom Blade Zero",app=4115450,folder="PBZ",marker="platform/steam/PBZ.exe",kind="游戏模组",version="地图 0.6.0 · 本地修订 7",features="地图追踪、标记传送、免费铃铛、任务指引、自动防御",intro="在此选择并部署模组。地图追踪与传送从游戏地图进入，任务指引从任务页打开。",mods=["map","bell","quest","defense"]),
    dict(id="desk",name="挂机破坏神",en="Deskrawl: Idle ARPG",app=4623570,folder="Deskrawl",marker="Deskrawl.exe",kind="综合修改",version="Build 25613402",features="离线角色与装备、物品、随从、仆从效果叠加、经验药水、人物属性与技能耗蓝",intro="离线编辑、仆从与药水、属性与耗蓝集中在一个窗口。切换功能组时会先结束当前连接并恢复临时效果。"),
    dict(id="world",name="不问凡尘",en="World Apart",app=4209920,folder="A1",marker="WorldApart.exe",kind="实时修改",version="Build 25527859",features="战斗与资源、角色属性、物品目录、NPC 关系、疏导经脉",intro="载入角色后自动连接。可从物品与人物目录检索目标，批量应用属性与关系。"),
    dict(id="princess",name="梦幻魔法公主",en="Magical Princess",app=3562120,folder="Magical Princess",marker="MagicalPrincess.exe",kind="实时修改",version="Build 27077419",features="货币、行动力、压力、善恶、基础属性、道具、人物好感度与技能点数",intro="进入当前养成进度后，即可读取并修改数值或向背包添加道具。"),
    dict(id="survival",name="生存日志",en="Survival Log",app=4164790,folder="Survival Log",marker="SurvivalLog.exe",kind="实时修改",version="Build 25366138",features="营地资源、人物状态、物品、熟练度、存档备份",intro="读取营地和人物当前值，管理生存资源、熟练度与备份记录。"),
    dict(id="taiwu",name="太吾异世劫",en="Realm of Taiwu",app=3452720,folder="Realm of Taiwu",marker="Realm of Taiwu.exe",kind="实时修改",version="10 月 23 日版",features="银钱、金石、灵玉、装备词条与等级范围",intro="进入营地或载入存档后，编辑三种资源和当前装备的词条。"),
    dict(id="endless",name="无休仙途",en="Endless Journey",app=2654540,folder="無休仙途",marker="WuXiuXianTu.exe",kind="实时修改",version="10 月 13 日版",features="六种货币、物品、装备词缀、灵质与魂魄、游戏速度",intro="管理宗门资源，调整游戏速度，并按当前装备的合法范围编辑词缀。"),
    dict(id="epoch",name="最后纪元",en="Last Epoch",app=899770,folder="Last Epoch",marker="Last Epoch.exe",kind="离线修改",version="修改器 1.0.3",features="离线战斗与成长、原生物品发放、装备词缀、锻造与传奇潜能",intro="适配完全离线角色。运行模块准备好后，在修改器中启动离线游戏。",mods=["epoch"]),
]
MODS = {
    "bridge":("手册连接模组","1.9.4","同步局内角色与配装，连接手册的掉落预设。"),
    "training":("训练场","1.2.2","在游戏内练习并测试搭配。"),
    "chosen":("天选之子","1.1.0","启用原项目的天选之子开局功能。"),
    "meteor":("落星连接脚本","协议 3","安装实时连接、自动战斗、战后存档和怪物名称脚本。"),
    "epoch":("离线运行模块","1.0.3","校验游戏构建后安装 MelonLoader 与离线修改模块。"),
    "map":("地图追踪与配置菜单","26367565.7","追踪收集标记、传送到标记，在游戏设置里配置。含 PBZModLoader。"),
    "bell":("免费铃铛传送","1.0.0","通过原版铃铛传送路线移动，免消耗穿行符。含 PBZModLoader。"),
    "quest":("任务指引","1.1.0","游戏任务页显示章节与收集指引。含 UE4SS。"),
    "defense":("自动防御","1.1","F7 切换完美格挡，F8 切换闪避，F9 切换自动格挡。含 UE4SS。"),
}
BY_ID = {g["id"]:g for g in GAMES}

