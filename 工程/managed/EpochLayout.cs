using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace EpochTrainer.Desktop;

public partial class MainWindow
{
    private StackPanel FeatureGroup(string name)
    {
        var column = name is "生存" or "战斗" ? FeatureLeft : FeatureRight;
        var rows = new StackPanel();
        rows.Children.Add(new TextBlock {
            Text = name, FontWeight = FontWeights.SemiBold, FontSize = 20,
            Margin = new Thickness(0, 0, 0, 8)
        });
        var card = new Border {
            Style = (Style)FindResource("Card"), Child = rows,
            Padding = new Thickness(18, 13, 18, 10), Margin = new Thickness(0, 0, 0, 12)
        };
        column.Children.Add(card);
        return rows;
    }

    private void FeatureSizeChanged(object sender, SizeChangedEventArgs e)
    {
        if (FeatureRight == null) return;
        bool narrow = e.NewSize.Width < 870;
        Grid.SetColumnSpan(FeatureLeft, narrow ? 3 : 1);
        Grid.SetColumn(FeatureRight, narrow ? 0 : 2);
        Grid.SetColumnSpan(FeatureRight, narrow ? 3 : 1);
        Grid.SetRow(FeatureRight, narrow ? 1 : 0);
    }
}

