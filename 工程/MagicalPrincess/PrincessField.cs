internal sealed partial class PrincessField
{
    internal readonly string Key, Name, Group, Formula;
    internal readonly int Min, Max;
    internal readonly bool Editable;

    internal PrincessField(string key, string name, string group, int min = 0, int max = int.MaxValue,
                   bool editable = true, string formula = "")
    {
        Key = key; Name = name; Group = group;
        Min = min; Max = max; Editable = editable; Formula = formula;
    }

    internal static readonly PrincessField[] All = {
        new PrincessField("money", "财产", "基础"),
        new PrincessField("blackCoin", "东亚硬币", "基础"),
        new PrincessField("activePower", "行动力", "基础"),
        new PrincessField("stress", "压力", "基础", max: 100),
        new PrincessField("gbBalance", "善恶", "基础", max: 99, formula: "善行 ÷（善行 + 恶行）× 100，取整数部分"),
        new PrincessField("goodAction", "善行", "基础", min: 1),
        new PrincessField("badAction", "恶行", "基础", min: 1),
        new PrincessField("skillPoint", "技能点数", "基础"),

        new PrincessField("valuePhysical", "体力合计", "体力", editable: false, formula: "生命 + 意志 + 力量 + 敏捷"),
        new PrincessField("phySeimei", "生命", "体力"),
        new PrincessField("phyKonjyo", "意志", "体力"),
        new PrincessField("phyKinryoku", "力量", "体力"),
        new PrincessField("phyBinsho", "敏捷", "体力"),
        new PrincessField("valueIntelligence", "智力合计", "智力", editable: false, formula: "文学 + 魔术 + 算术 + 信仰"),
        new PrincessField("intBungaku", "文学", "智力"),
        new PrincessField("intMajyutsu", "魔术", "智力"),
        new PrincessField("intSanjyutsu", "算术", "智力"),
        new PrincessField("intShinkou", "信仰", "智力"),
        new PrincessField("valueCharm", "魅力合计", "魅力", editable: false, formula: "美貌 + 礼仪 + 社交 + 道德"),
        new PrincessField("chaBibou", "美貌", "魅力"),
        new PrincessField("chaReigi", "礼仪", "魅力"),
        new PrincessField("chaShakou", "社交", "魅力"),
        new PrincessField("chaDoutoku", "道德", "魅力"),
        new PrincessField("valueSense", "感性合计", "感性", editable: false, formula: "想象 + 音乐 + 创意 + 美术"),
        new PrincessField("senSouzou", "想象", "感性"),
        new PrincessField("senOnkan", "音乐", "感性"),
        new PrincessField("senSousaku", "创意", "感性"),
        new PrincessField("senBikan", "美术", "感性"),
        new PrincessField("btlExp", "战斗经验值", "战斗"),
        new PrincessField("fatherFavarite", "父女感情", "其他"),
        new PrincessField("reputation", "名声", "其他")
    };
}
