using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace Traveler.Princess;

public partial class PrincessValuesView : UserControl
{
    // Keep the same list item when only its current value changes so keyboard focus survives polling.
    private sealed class Choice : INotifyPropertyChanged
    {
        public Choice(ValueRow row) => Row = row;
        public ValueRow Row { get; private set; }
        public string Name => Row.Name;
        public string Current => Row.HasValue ? Format(Row.Value) : "—";
        public event PropertyChangedEventHandler? PropertyChanged;

        public void Update(ValueRow row)
        {
            bool nameChanged = Row.Name != row.Name;
            bool valueChanged = Row.HasValue != row.HasValue || Row.Value != row.Value;
            Row = row;
            if (nameChanged) PropertyChanged?.Invoke(this, new(nameof(Name)));
            if (valueChanged) PropertyChanged?.Invoke(this, new(nameof(Current)));
        }

        public override string ToString() => Name + " " + Current;
    }

    private IReadOnlyList<ValueRow> rows = Array.Empty<ValueRow>();
    private List<Choice> choices = new();
    private bool grouped, writable, updating, dirty;
    private string? editingKey;
    public event Action<string, int>? Apply;

    public PrincessValuesView()
    {
        InitializeComponent();
        UpdateRows(Array.Empty<ValueRow>(), false);
    }

    public bool Grouped
    {
        get => grouped;
        set
        {
            if (grouped == value) return;
            grouped = value;
            UpdateRows(rows, writable);
        }
    }

    public void UpdateRows(IReadOnlyList<ValueRow> rows, bool writable)
    {
        this.rows = rows;
        this.writable = writable;
        bool empty = rows.Count == 0;
        ListCard.Visibility = EditorCard.Visibility = empty ? Visibility.Collapsed : Visibility.Visible;
        EmptyCard.Visibility = empty ? Visibility.Visible : Visibility.Collapsed;
        Groups.Visibility = grouped ? Visibility.Visible : Visibility.Collapsed;
        ListTitle.Text = grouped ? "属性" : rows.FirstOrDefault()?.Group switch
        {
            "好感" => "人物好感",
            "基础" => "基础数值",
            string group => group,
            _ => "数值"
        };
        if (grouped)
        {
            var options = new[] { "全部属性" }.Concat(rows.Select(r => r.Group).Distinct()).ToArray();
            if (!Groups.Items.Cast<string>().SequenceEqual(options))
            {
                var previous = Groups.SelectedItem as string;
                updating = true;
                Groups.ItemsSource = options;
                Groups.SelectedIndex = Math.Max(0, Array.IndexOf(options, previous));
                updating = false;
            }
        }
        RefreshList();
    }

    private void RefreshList()
    {
        var visible = grouped && Groups.SelectedIndex > 0
            ? rows.Where(row => row.Group == (string)Groups.SelectedItem).ToArray() : rows;
        var oldKey = editingKey;
        if (choices.Count != visible.Count || !choices.Select(c => c.Row.Key).SequenceEqual(visible.Select(r => r.Key)))
        {
            choices = visible.Select(row => new Choice(row)).ToList();
            updating = true;
            Values.ItemsSource = choices;
            Values.SelectedIndex = choices.Count == 0 ? -1 : Math.Max(0, choices.FindIndex(c => c.Row.Key == oldKey));
            updating = false;
        }
        else
        {
            for (int i = 0; i < visible.Count; i++) choices[i].Update(visible[i]);
        }
        ShowSelection();
    }

    private static string Format(int value) => value.ToString(CultureInfo.CurrentCulture);
    private ValueRow? Selected => (Values.SelectedItem as Choice)?.Row;

    private void ShowSelection()
    {
        var row = Selected;
        if (row?.Key != editingKey || row?.HasValue != true) dirty = false;
        editingKey = row?.Key;
        SelectedName.Text = row?.Name ?? "";
        CurrentValue.Text = row?.HasValue == true ? Format(row.Value) : "—";
        bool hasEquipment = row?.HasValue == true && row.BaseValue.HasValue && row.Equipment.HasValue;
        EquipmentDetail.Visibility = hasEquipment ? Visibility.Visible : Visibility.Collapsed;
        if (hasEquipment)
            EquipmentDetail.Text = $"基础 {row!.BaseValue}　装备 {row.Equipment:+0;-0;0}";
        FormulaText.Text = row?.Formula ?? "";
        FormulaPanel.Visibility = FormulaText.Text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
        WriteControls.Visibility = row?.Editable == true ? Visibility.Visible : Visibility.Collapsed;
        TargetValue.IsEnabled = writable && row?.HasValue == true && row.Editable;
        if (!dirty)
        {
            string text = row?.HasValue == true && row.Editable ? Format(row.Value) : "";
            if (text != TargetValue.Text)
            {
                updating = true;
                TargetValue.Text = text;
                updating = false;
            }
        }
        ValidateInput();
    }

    private void ValidateInput()
    {
        var row = Selected;
        bool valid = int.TryParse(TargetValue.Text, out int value) && row != null && value >= row.Min && value <= row.Max;
        ApplyButton.IsEnabled = TargetValue.IsEnabled && dirty && valid && row!.Value != value;
        bool showError = TargetValue.IsEnabled && dirty && !valid && row != null;
        Validation.Visibility = showError ? Visibility.Visible : Visibility.Collapsed;
        if (showError) Validation.Text = $"请输入 {Format(row!.Min)} 至 {Format(row.Max)} 之间的整数。";
    }

    public void MarkApplied(string key)
    {
        if (editingKey != key) return;
        dirty = false;
        ValidateInput();
    }

    private void GroupChanged(object sender, SelectionChangedEventArgs e)
    {
        if (!updating) RefreshList();
    }

    private void SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (!updating) ShowSelection();
    }

    private void TargetChanged(object sender, TextChangedEventArgs e)
    {
        if (updating) return;
        dirty = true;
        ValidateInput();
    }

    private void ApplyClicked(object sender, RoutedEventArgs e)
    {
        if (ApplyButton.IsEnabled && Selected is { } row && int.TryParse(TargetValue.Text, out int value))
            Apply?.Invoke(row.Key, value);
    }

    private void TargetKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter)
        {
            ApplyClicked(sender, e);
            e.Handled = true;
        }
        else if (e.Key == Key.Escape)
        {
            dirty = false;
            ShowSelection();
            TargetValue.SelectAll();
            e.Handled = true;
        }
    }

    private void ViewSizeChanged(object sender, SizeChangedEventArgs e)
    {
        bool narrow = e.NewSize.Width < 560;
        PageScroll.VerticalScrollBarVisibility = narrow ? ScrollBarVisibility.Auto : ScrollBarVisibility.Disabled;
        ListRow.Height = narrow ? GridLength.Auto : new GridLength(1, GridUnitType.Star);
        ListColumn.Width = new GridLength(narrow ? 1 : 1.25, GridUnitType.Star);
        GapColumn.Width = new GridLength(narrow ? 0 : 14);
        EditorColumn.Width = narrow ? new GridLength(0) : new GridLength(1, GridUnitType.Star);
        Grid.SetColumn(EditorCard, narrow ? 0 : 2);
        Grid.SetRow(EditorCard, narrow ? 1 : 0);
        EditorCard.Margin = narrow ? new Thickness(0, 12, 0, 0) : new Thickness(0);
        Values.MaxHeight = narrow ? 165 : 550;
    }

    private void ListMouseWheel(object sender, MouseWheelEventArgs e)
    {
        if (PageScroll.ScrollableHeight <= 0 || e.OriginalSource is not Visual hit) return;
        for (DependencyObject? element = hit; element != null && element != Values; element = VisualTreeHelper.GetParent(element))
        {
            if (element is not ScrollViewer listScroll) continue;
            if (e.Delta > 0 ? listScroll.VerticalOffset > 0 : listScroll.VerticalOffset < listScroll.ScrollableHeight)
                return;
            e.Handled = true;
            PageScroll.RaiseEvent(new MouseWheelEventArgs(e.MouseDevice, e.Timestamp, e.Delta)
            {
                RoutedEvent = Mouse.MouseWheelEvent
            });
            return;
        }
    }
}
