using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using UnityEngine;

internal static class PrincessItems
{
    // The game's inventory puts weapons and armour on the same tab.
    private static readonly ItemCategory[][] BagTabs =
    {
        new[] { ItemCategory.CONSUME },
        new[] { ItemCategory.WEAR },
        new[] { ItemCategory.WEAPON, ItemCategory.ARMOUR },
        new[] { ItemCategory.UNCONSUME },
        new[] { ItemCategory.IMPORTANT }
    };

    // OpenCategory has no public accessors for its current tab or scroll behaviour.
    private const BindingFlags PrivateField = BindingFlags.NonPublic | BindingFlags.Instance;
    private static readonly FieldInfo CurrentTab = typeof(MenuItemList).GetField("catCurrent", PrivateField);
    private static readonly FieldInfo ResetScroll = typeof(MenuItemList).GetField("isScrollReset", PrivateField);
    private static readonly FieldInfo LooksButton = typeof(MenuItemList).GetField("changeLooksButton", PrivateField);

    private static string Chinese(LangMixDataSO language, string key)
    {
        int index = language.keys.IndexOf(key);
        if (index < 0 || index >= language.langZhCN.Count)
            throw new InvalidOperationException("游戏中文表中缺少 " + key);
        return language.langZhCN[index];
    }

    public static object Catalog()
    {
        var game = PrincessValues.RequireGame();
        var items = new List<object>(game.itemDataList.Count);
        for (int tab = 0; tab < BagTabs.Length; tab++)
        {
            string category = Chinese(game.LangMixDataSO, "ITEM_CATE_" + tab);
            foreach (var kind in BagTabs[tab])
            {
                foreach (var item in game.GetItemDataListFromCategory(kind))
                {
                    items.Add(new {
                        id = item.itemId.ToString(CultureInfo.InvariantCulture),
                        name = Chinese(game.LangMixDataSO, item.nameKey),
                        category,
                        count = item.data.count
                    });
                }
            }
        }
        return new { items };
    }

    public static object Add(string id, int quantity)
    {
        var game = PrincessValues.RequireGame();
        int itemId;
        if (!int.TryParse(id, NumberStyles.None, CultureInfo.InvariantCulture, out itemId) ||
            itemId < 0 || itemId >= game.itemDataList.Count)
            throw new ArgumentException("道具编号无效。");

        // AddParams records each unit individually on the game's main thread.
        if (quantity < 1 || quantity > 9999)
            throw new ArgumentException("每次可添加 1 至 9999 件道具。");
        var item = game.GetItemDataFromItemId(itemId);
        int before = item.data.count;
        if (before > int.MaxValue - quantity || item.data.getCount > int.MaxValue - quantity)
            throw new ArgumentException("添加后的数量超出游戏上限。");
        if (game.bresult == null)
            throw new InvalidOperationException("请先在游戏中进入养成界面。");
        string name = Chinese(game.LangMixDataSO, item.nameKey);
        game.AddParams(string.Format(CultureInfo.InvariantCulture, "item={0}:{1}", itemId, quantity),
                       _isSilent: true);
        RefreshBagItem(item, before);
        return new { id, name, count = item.data.count, added = item.data.count - before };
    }

    internal static void RefreshBagItem(ItemData item, int before)
    {
        var menu = UnityEngine.Object.FindFirstObjectByType<MenuItemList>();
        if (menu != null && menu.isOpen)
        {
            int tab = (int)CurrentTab.GetValue(menu);
            bool membershipChanged = (before > 0) != (item.data.count > 0);
            if (membershipChanged && item.category == ItemCategory.WEAR)
                ((ButtonBase)LooksButton.GetValue(menu)).actived = MyData.Instance.GetItemDataByChangeLooks().Count >= 2;
            if (Array.IndexOf(BagTabs[tab], item.category) >= 0)
            {
                var buttons = menu.buttonGroup.GetButtonAllInstances();
                if (membershipChanged)
                {
                    var focused = buttons.Find(b => b is ButtonItemIcon && b.is_focus) as ButtonItemIcon;
                    var focusedItem = focused != null ? focused.idata : null;
                    var resetScroll = ResetScroll.GetValue(menu);
                    ResetScroll.SetValue(menu, false);
                    try { menu.OpenCategory(tab); }
                    finally { ResetScroll.SetValue(menu, resetScroll); }
                    if (focusedItem != null)
                    {
                        int index = menu.buttonGroup.GetButtonAllInstances().FindIndex(
                            b => b is ButtonItemIcon icon && icon.idata == focusedItem);
                        if (index >= 0) menu.buttonGroup.FocusButton(index);
                    }
                }
                else
                {
                    foreach (var button in buttons)
                        if (button is ButtonItemIcon icon && icon.idata == item) icon.UpdateInfo();
                }
            }
        }
        // Calling Open again would push a second input group on the game controller.
        var info = UnityEngine.Object.FindFirstObjectByType<ItemInfoWindow>();
        if (info != null && info.idata == item) info.SendMessage("UpdateCount");
    }
}
