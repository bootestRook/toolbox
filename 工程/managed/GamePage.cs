using System.ComponentModel;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

namespace Traveler;

public class GamePage : ContentControl
{
    public event CancelEventHandler? Closing;
    public event EventHandler? Closed;
    internal bool End()
    {
        var arg=new CancelEventArgs();
        Closing?.Invoke(this,arg);
        if(arg.Cancel)return false;
        Closed?.Invoke(this,EventArgs.Empty);
        return true;
    }
}

public static class PanelHost
{
    public static string Home { get; set; } = "";
    public static string DreamRoot { get; set; } = "";
    public static string EpochRoot { get; set; } = "";
    private sealed record Mounted(HwndSource Source,GamePage Page);
    private static readonly Dictionary<string,Mounted> pages=new();
    private static void AppReady()
    {
        if(Application.Current==null)new Application { ShutdownMode=ShutdownMode.OnExplicitShutdown };
    }
    public static long Mount(string id,long parent,string folder)
    {
        AppReady();
        GamePage view;
        switch(id)
        {
            case "princess": view=new Princess.PrincessPage();break;
            case "dream": DreamRoot=folder;view=new RunEditor.MainWindow();break;
            case "stars": DreamRoot=folder;view=new StarTrack.MainWindow();break;
            case "meteor": view=new MeteoritefallTrainer.Panel(new MeteoritefallTrainer.Connection(Path.Combine(folder,"Game"),false)).Window;break;
            case "epoch": EpochRoot=folder;view=new EpochTrainer.Desktop.MainWindow();break;
            default:throw new ArgumentException(id);
        }
        var options=new HwndSourceParameters("Traveler."+id){ParentWindow=(nint)parent,WindowStyle=0x56010000,Width=640,Height=450};
        var src=new HwndSource(options);
        src.CompositionTarget.BackgroundColor=SystemParameters.HighContrast
            ? SystemColors.WindowColor : Color.FromRgb(243,243,248);
        src.RootVisual=view;
        pages.Add(id,new Mounted(src,view));
        return src.Handle.ToInt64();
    }
    public static bool Close(string id)
    {
        if(!pages.TryGetValue(id,out var mounted))return true;
        if(!mounted.Page.End())return false;
        mounted.Source.RootVisual=null;mounted.Source.Dispose();pages.Remove(id);return true;
    }
    public static void Install(string id,string root)
    {
        if(id=="meteor"){_ = new MeteoritefallTrainer.Connection(Path.Combine(root,"Game"),true);return;}
        if(id!="epoch")throw new ArgumentException(id);
        EpochRoot=root;
        Task.Run(EpochTrainer.Desktop.GameLauncher.PrepareAsync).GetAwaiter().GetResult();
    }
}

