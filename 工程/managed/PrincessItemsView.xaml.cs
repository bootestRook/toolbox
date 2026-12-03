#nullable enable
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using RunEditor;

namespace Traveler.Princess;

public partial class PrincessItemsView : UserControl
{
    private const string AllCategories = "全部分类";
    private Dictionary<string, ItemRow> items = new();
    private bool writable;
    private bool updatingCategories;

    public event Action<string, int>? Add;

    public PrincessItemsView()
    {
        InitializeComponent();
        ItemPicker.Results.ItemTemplate = (DataTemplate)Resources["ItemChoice"];
        ItemPicker.Query.ToolTip = null;
        AutomationProperties.SetName(ItemPicker.Query, "按道具名称或编号查找");
        ItemPicker.SelectionUpdated += UpdateSelection;
        UpdateItems(Array.Empty<ItemRow>());
    }

    public void UpdateItems(IReadOnlyList<ItemRow> rows)
    {
        items = rows.ToDictionary(row => row.Id);
        var categories = rows.Select(row => row.Category).Distinct().Prepend(AllCategories).ToArray();
        if (!categories.SequenceEqual(Categories.Items.Cast<string>()))
        {
            string selected = Categories.SelectedItem as string ?? AllCategories;
            updatingCategories = true;
            Categories.ItemsSource = categories;
            Categories.SelectedItem = categories.Contains(selected) ? selected : AllCategories;
            updatingCategories = false;
        }
        UpdateChoices();
    }

    public void UpdateCount(string id, int count)
    {
        if (items.TryGetValue(id, out var item))
        {
            items[id] = item with { Count = count };
            if (ItemPicker.Selected?.Id == id) UpdateSelection();
        }
    }

    public void SetWritable(bool value)
    {
        writable = value;
        UpdateSelection();
    }

    private void CategoryChanged(object sender, SelectionChangedEventArgs e)
    {
        if (!updatingCategories && ItemPicker != null) UpdateChoices();
    }

    private void UpdateChoices()
    {
        string category = Categories.SelectedItem as string ?? AllCategories;
        var choices = items.Values.Where(item => category == AllCategories || item.Category == category)
                           .Select(item => new Choice(item.Id, item.Name, Kind: item.Category));
        ItemPicker.SetChoices(choices, reset: false);
        if (items.Count == 0) ItemPicker.Clear();
        Categories.IsEnabled = ItemPicker.IsEnabled = items.Count > 0;
        UpdateSelection();
    }

    private bool TryQuantity(out int value) =>
        int.TryParse(Quantity.Text, NumberStyles.None, CultureInfo.InvariantCulture, out value)
        && value is >= 1 and <= 9999;

    private void UpdateSelection()
    {
        var selectedId = ItemPicker.Selected?.Id;
        var item = selectedId != null ? items.GetValueOrDefault(selectedId) : null;
        Owned.Visibility = item == null ? Visibility.Collapsed : Visibility.Visible;
        Owned.Text = item == null ? "" : $"已持有 {item.Count:N0} 件";
        Quantity.IsEnabled = writable && item != null;
        AddButton.IsEnabled = Quantity.IsEnabled && TryQuantity(out _);
    }

    private void QuantityChanged(object sender, TextChangedEventArgs e)
    {
        if (AddButton != null) UpdateSelection();
    }

    private void Submit(object sender, RoutedEventArgs e)
    {
        var id = ItemPicker.Selected?.Id;
        if (writable && id != null && items.ContainsKey(id) && TryQuantity(out int quantity))
            Add?.Invoke(id, quantity);
    }

    private void QuantityKey(object sender, KeyEventArgs e)
    {
        if (e.Key != Key.Enter || !AddButton.IsEnabled) return;
        e.Handled = true;
        Submit(sender, e);
    }
}
