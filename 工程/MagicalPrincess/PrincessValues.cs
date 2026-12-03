using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using TMPro;
using UnityEngine;
using UnityEngine.SceneManagement;

internal sealed partial class PrincessField
{
    internal int Maximum(MyData game)
    {
        var status = game.status;
        if (Key == "activePower") return game.GetActivePowerMax();
        if (Key == "goodAction") return int.MaxValue - Math.Max(1, status.badAction);
        if (Key == "badAction") return int.MaxValue - Math.Max(1, status.goodAction);
        bool stat = Editable && (Group == "体力" || Group == "智力" || Group == "魅力" || Group == "感性");
        if (!stat && Key != "reputation") return Max;

        // Both battle HP and the academy score add the four training totals as Int32.
        long training = (long)status.valuePhysical + status.valueIntelligence + status.valueCharm + status.valueSense;
        long room = int.MaxValue - training;
        long maximum = stat ? room + (int)status[Key] - 10L * status.reputation : room / 10;
        return (int)Math.Max(0L, Math.Min(int.MaxValue, maximum));
    }
}

internal static class PrincessValues
{
    private const string Waiting = "请在游戏中进入新游戏或读取存档";

    private static GameController controller;
    private static BasicStatusData statusBeforeLoad;
    private static readonly FieldInfo DetailRank = typeof(FriendInfoWindow).GetField("textRank", BindingFlags.Instance | BindingFlags.NonPublic);
    private static readonly FieldInfo DetailHearts = typeof(FriendInfoWindow).GetField("guageHearts", BindingFlags.Instance | BindingFlags.NonPublic);

    internal static void TrackGameLoads()
    {
        SceneManager.sceneLoaded += (scene, mode) =>
        {
            if (scene.name != "GameMain") return;
            // MyData survives a return to title. The new run receives a new BasicStatusData.
            var data = UnityEngine.Object.FindFirstObjectByType<MyData>();
            statusBeforeLoad = data == null ? null : data.status;
        };
    }

    private static MyData Current()
    {
        if (SceneManager.GetSceneByName("SceneTitle").isLoaded || SceneManager.GetSceneByName("SceneMyDaughterRoom").isLoaded)
            return null;
        if (controller == null)
            controller = UnityEngine.Object.FindFirstObjectByType<GameController>();
        if (controller == null || !controller.isInited || controller.isTitleActive)
            return null;
        var game = MyData.Instance;
        return game != null && game.isInited && game.status != statusBeforeLoad && game.periodDataCurrent != null
            && game.bstatus != null && game.bstatus.aliceBasic != null ? game : null;
    }

    internal static MyData RequireGame()
    {
        return Current() ?? throw new InvalidOperationException(Waiting);
    }

    public static object State()
    {
        var values = new List<object>();
        var friends = new List<object>();
        var game = Current();
        if (game == null)
            return new { ready = false, message = Waiting, values, friends };

        foreach (var field in PrincessField.All)
            values.Add(new { key = field.Key, name = field.Name, group = field.Group,
                value = (int)game.status[field.Key], editable = field.Editable, min = field.Min,
                max = field.Maximum(game), formula = field.Formula });

        var battle = game.bstatus;
        AddBattle(values, game, "hp", "HP", battle.hp, "四组属性之和", "Hp");
        AddBattle(values, game, "atk", "攻击力", battle.atk, "力量", "Atk");
        AddBattle(values, game, "defence", "防御力", battle.defence, "意志", "Defence");
        AddBattle(values, game, "speed", "速度", battle.speed, "敏捷", "Speed");
        AddBattle(values, game, "stamina", "战斗体力", battle.stamina, "生命", "Stamina");
        AddBattle(values, game, "batk", "黑魔法", battle.batk, "魔术", "Batk");
        AddBattle(values, game, "watk", "白魔法", battle.watk, "信仰", "Watk");
        AddBattle(values, game, "mdefence", "魔法抗性", battle.mdefence, "算术", "Mdefence");
        AddBattle(values, game, "mstamina", "咏唱速度", battle.mstamina, "文学", "Mstamina");
        AddBattle(values, game, "luck", "幸运", battle.luck, "想象", "Luck");
        AddBattle(values, game, "buffMale", "男性增益效果", battle.buffMale, "美貌", "BuffMale", 100);
        AddBattle(values, game, "buffFemale", "女性增益效果", battle.buffFemale, "社交", "BuffFemale", 100);

        foreach (var friend in game.friendDataList)
        {
            if (friend.category != CharaCategory.FRIEND) continue;
            string nameKey = friend.chara == CharaType.CORNET && !game.periodDataCurrent.isChildhood
                ? "NAME_CORNET2" : friend.nameKey;
            var lang = game.LangMixDataSO;
            int index = lang.keys.IndexOf(nameKey);
            string name = index >= 0 ? lang.langZhCN[index] : friend.name;
            friends.Add(new { key = "friend." + friend.friendId, name, group = "好感",
                value = friend.data.fFavarite, editable = true, min = 0, max = int.MaxValue });
        }
        return new { ready = true, message = game.gstatus.playerName, values, friends };
    }

    private static void AddBattle(List<object> values, MyData game, string id, string name, float total,
                                  string source, string ratioSuffix, int baseline = 0)
    {
        var battle = game.bstatus;
        var ratios = game.ratioList["aliceBattle" + ratioSuffix];
        float start = id == "hp" ? game.ratioList["aliceBattleHpDefaultPoint"][0] : 100 - baseline;
        string calculation = start == 0f ? "" : start.ToString(CultureInfo.InvariantCulture) + " + ";
        calculation += source + " × " + ratios[0].ToString(CultureInfo.InvariantCulture);
        if (ratios[1] != 0f)
            calculation += " + 战斗经验 × " + ratios[1].ToString(CultureInfo.InvariantCulture);
        values.Add(new { key = "battle." + id, name, group = "战斗",
            value = DisplayValue(total - baseline), editable = false, min = 0, max = int.MaxValue,
            baseValue = DisplayValue((float)battle.aliceBasic[id] - baseline),
            equipment = DisplayValue((float)battle.aliceEquiped[id]), formula = "基础 = " + calculation });
    }

    private static int DisplayValue(float value)
    {
        return (int)Math.Round(value, MidpointRounding.AwayFromZero);
    }

    private static void Validate(int value, int min, int max)
    {
        if (value < min || value > max)
            throw new ArgumentOutOfRangeException("value", "请输入 " + min + " 到 " + max + " 之间的整数");
    }

    public static object Set(string key, int value)
    {
        var game = RequireGame();
        int friendId;
        if (key != null && key.StartsWith("friend.", StringComparison.Ordinal)
            && int.TryParse(key.Substring(7), NumberStyles.None, CultureInfo.InvariantCulture, out friendId))
        {
            var friend = game.GetFriendDataFromFriendId(friendId);
            if (friend == null || friend.category != CharaCategory.FRIEND)
                throw new ArgumentException("找不到该好友");
            Validate(value, 0, int.MaxValue);
            friend.data.fFavarite = value;
            controller.RefreshUI(true);
            var menu = UnityEngine.Object.FindFirstObjectByType<MenuFriends>();
            if (menu != null && menu.isOpen) menu.Open();
            // Open() pushes a new input group. Redraw the two labels on the already-open detail instead.
            var detail = UnityEngine.Object.FindFirstObjectByType<FriendInfoWindow>();
            if (detail != null && detail.fdata == friend)
            {
                ((TMP_Text)DetailRank.GetValue(detail)).text = friend.GetFriendRankString();
                ((GuageUIBase)DetailHearts.GetValue(detail)).SetValue(friend.data.fFavarite);
            }
            return new { key, value = friend.data.fFavarite };
        }

        var field = Array.Find(PrincessField.All, item => item.Key == key);
        if (field == null || !field.Editable)
            throw new ArgumentException("该属性不可直接修改");
        Validate(value, field.Min, field.Maximum(game));
        if (key == "gbBalance")
            SetBalance(game.status, value);
        else if (key == "blackCoin")
        {
            var coin = game.GetItemDataFromItemId(126);
            int previousCount = coin.data.count;
            coin.data.count = value;
            game.status.blackCoin = value;
            PrincessItems.RefreshBagItem(coin, previousCount);
        }
        else
            game.status[key] = value;
        controller.RefreshUI(true);
        var status = UnityEngine.Object.FindFirstObjectByType<StatusIndex>();
        if (status != null && status.isOpen) status.SetData();
        if (key == "skillPoint")
        {
            var skills = UnityEngine.Object.FindFirstObjectByType<MenuSkillPanel>();
            if (skills != null && skills.isOpen) skills.UpdateList();
        }
        return new { key, value = (int)game.status[key] };
    }

    // The game truncates a single-precision ratio. Keep the current total whenever it can represent the request.
    private static void SetBalance(BasicStatusData status, int requested)
    {
        if (status.gbBalance == requested) return;
        int total = checked(status.goodAction + status.badAction);
        int good = FindGoodCount(total, requested);
        if (good == 0)
        {
            total = Math.Max(total, 201);
            good = FindGoodCount(total, requested);
        }
        if (good == 0) throw new InvalidOperationException("当前善恶累计值无法表示所选比例");
        status.goodAction = good;
        status.badAction = total - good;
    }

    private static int FindGoodCount(int total, int requested)
    {
        if (total < 2) return 0;
        // The midpoint stays inside the target interval even if a boundary rounds down in float.
        int good = (int)(((long)requested * 2 + 1) * total / 200);
        for (int candidate = Math.Max(1, good - 1); candidate <= Math.Min(total - 1, good + 1); candidate++)
            if ((int)(100f * ((float)candidate / total)) == requested)
                return candidate;
        return 0;
    }
}
