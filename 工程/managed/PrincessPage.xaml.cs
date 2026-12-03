using System.Text.Json;
using System.Windows;
using System.Windows.Controls;

namespace Traveler.Princess;

public sealed record ValueRow(string Key, string Name, string Group, int Value, bool Editable, int Min,
    int Max, string? Formula, int? BaseValue, int? Equipment)
{
    public bool HasValue { get; init; } = true;
}
public sealed record ItemRow(string Id, string Name, string Category, int Count);
internal sealed record Snapshot(bool Ready, string Message, ValueRow[] Values, ValueRow[] Friends);

public partial class PrincessPage : GamePage
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private bool ready, busy;
    private ValueRow[] fields = PrincessField.All.Select(field =>
        new ValueRow(field.Key, field.Name, field.Group, 0, field.Editable, field.Min, field.Max,
            field.Formula, null, null) { HasValue = false }).ToArray();
    private ValueRow[] friends = [];

    public event Action<string,string,int>? Command;
    public bool WantsItems => InventoryTab.IsSelected;

    public PrincessPage()
    {
        InitializeComponent();
        RunEditor.GuideAppearance.ApplyPalette(this, false, SystemParameters.HighContrast, SystemParameters.ClientAreaAnimation, false);
        foreach (var view in new[] { BaseView, StatsView, FriendsView })
            view.Apply += (key, value) => Command?.Invoke("set", key, value);
        ItemsView.Add += (id, quantity) => Command?.Invoke("add", id, quantity);
        SetOffline("正在连接游戏…");
    }

    public void ShowSnapshot(string json)
    {
        var state = JsonSerializer.Deserialize<Snapshot>(json, Json)!;
        if (!state.Ready) { SetOffline(state.Message); return; }
        ready = true;
        fields = state.Values;
        friends = state.Friends;
        Connection.Text = string.IsNullOrEmpty(state.Message) ? "已连接游戏" : "已连接游戏 · " + state.Message;
        RenderFields();
    }

    public void SetOffline(string message)
    {
        Connection.Text = message;
        if (ready)
        {
            fields = fields.Select(row => row with { HasValue = false }).ToArray();
            friends = friends.Select(row => row with { HasValue = false }).ToArray();
            ItemsView.UpdateItems([]);
        }
        ready = false;
        RenderFields();
    }

    public void SetControls(bool located, bool needsInstall, bool pendingWrite)
    {
        RefreshButton.IsEnabled = located && !pendingWrite;
        InstallButton.Visibility = located && needsInstall && !ready ? Visibility.Visible : Visibility.Collapsed;
        InstallButton.IsEnabled = !pendingWrite;
        if (busy == pendingWrite) return;
        busy = pendingWrite;
        RenderFields();
    }

    private void RenderFields()
    {
        bool writable = ready && !busy;
        BaseView.UpdateRows(fields.Where(row => row.Group == "基础").ToArray(), writable);
        StatsView.UpdateRows(fields.Where(row => row.Group != "基础").ToArray(), writable);
        FriendsView.UpdateRows(friends, writable);
        ItemsView.SetWritable(writable);
    }

    public void ShowCatalog(string json) =>
        ItemsView.UpdateItems(JsonSerializer.Deserialize<ItemRow[]>(json, Json)!);

    public void ValueApplied(string key, int value)
    {
        foreach (var rows in new[] { fields, friends })
        {
            int i = Array.FindIndex(rows, row => row.Key == key);
            if (i >= 0) rows[i] = rows[i] with { Value = value };
        }
        foreach (var view in new[] { BaseView, StatsView, FriendsView }) view.MarkApplied(key);
        RenderFields();
    }

    public void ItemAdded(string id, int count) => ItemsView.UpdateCount(id, count);

    public void Tell(string text, bool error)
    {
        Notice.SetResourceReference(TextBlock.ForegroundProperty, error ? "DangerInk" : "Accent");
        Notice.Text = text;
        Notice.Visibility = string.IsNullOrEmpty(text) ? Visibility.Collapsed : Visibility.Visible;
    }

    private void RefreshClick(object sender, RoutedEventArgs e) => Command?.Invoke("refresh", "", 0);
    private void InstallClick(object sender, RoutedEventArgs e) => Command?.Invoke("install", "", 0);
}
