from pathlib import Path
import os,re,sys,shutil,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build_tools import TOOLS,OUT,WORK,copy,edit,run,PALETTE
home=Path(__file__).resolve().parent
root=WORK/"embedded-dotnet"
root.mkdir(exist_ok=True)
dest=OUT/"组件"
dest.mkdir(exist_ok=True)

def save(f,s):
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(s,encoding="utf-8")
def source(src,dst,exclude=()):
    dst.mkdir(parents=True,exist_ok=True)
    for f in src.iterdir():
        if f.name in exclude or f.is_dir() or f.suffix not in (".cs",".xaml",".js"):continue
        copy(f,dst/f.name)
def dotnet(project,*more):
    run(["dotnet","build",project,"-c","Release","-p:NuGetAudit=false",*more],root,root/"build.log")
def native_page(file,loose=False):
    s=file.read_text(encoding="utf-8-sig")
    start,tail=s.split(">",1)
    start=re.sub(r'\s+(?:Title|Icon|Width|Height|MinWidth|MinHeight|WindowStartupLocation|ShowActivated|ThemeMode|ResizeMode)="[^"]*"',"",start)
    start=start.replace("<Window ", '<h:GamePage xmlns:h="clr-namespace:Traveler'+(';assembly=TravelerPanels' if loose else '')+'" ',1)
    save(file,(start+">"+tail).replace("</Window>","</h:GamePage>").replace("Window.Resources","h:GamePage.Resources"))

def build():
    panels=root/"panels"
    d=panels/"Dream";e=panels/"Epoch";m=panels/"Meteor";s=panels/"Star"
    dream=TOOLS/"梦之形";epoch=TOOLS/"最后纪元"
    source(dream/"src/Desktop",d,["Program.cs"]);source(dream/"src/Shared",d/"Shared")
    source(epoch/"src/Desktop",e,["App.xaml","App.xaml.cs"]);source(epoch/"src/Shared",e/"Shared")
    source(TOOLS/"落星/src",m);source(dream/"星轨修改器/工程",s,["Program.cs","App.xaml","App.xaml.cs"])
    copy(home/"GamePage.cs",panels/"GamePage.cs")
    for file in home.glob("Princess*"):
        copy(file,panels/"Princess"/file.name)
    copy(home.parent/"MagicalPrincess/PrincessField.cs",panels/"Princess/PrincessField.cs")
    for f in (d/"MainWindow.xaml",e/"MainWindow.xaml",s/"MainWindow.xaml"):native_page(f)
    for f in (d/"MainWindow.xaml.cs",e/"MainWindow.xaml.cs",s/"MainWindow.xaml.cs"):edit(f,[("MainWindow : Window","MainWindow : Traveler.GamePage")])
    for f in d.glob("MainWindow*.cs"):
        t=f.read_text(encoding="utf-8-sig").replace(" { Owner = this }","").replace('AppContext.BaseDirectory','Path.Combine(Traveler.PanelHost.Home,"资料","梦之形")')
        save(f,t)
    edit(d/"MainWindow.xaml.cs",[(r'private const string GameDirectory = @"D:\Steam\steamapps\common\Shape of Dreams";','private static string GameDirectory => Traveler.PanelHost.DreamRoot;')])
    edit(d/"Connection.cs",[('AppContext.BaseDirectory, "连接模组", "通信"','Traveler.PanelHost.DreamRoot, "Mods", "DreamRunEditor", "通信"')])
    edit(d/"MainWindow.xaml.cs",[('Process.GetProcessesByName("Shape of Dreams");','Process.GetProcessesByName("Shape of Dreams").Concat(Process.GetProcessesByName("StarTrackPlayer")).ToArray();')])
    edit(d/"PresetBook.cs",[('Directory.CreateDirectory(directory);','if (!File.Exists(Path.Combine(directory,"..","DreamBridge.dll"))) return;\n        Directory.CreateDirectory(directory);')])
    f=d/"GuideAppearance.cs"
    edit(f,[("Window window","FrameworkElement window"),("window.Closed +=","window.Unloaded +=")])
    t=(s/"MainWindow.Visuals.cs").read_text(encoding="utf-8-sig").replace("SourceInitialized += (_, _) => StyleCaption();","").replace("Deactivated += (_, _) => Hold(null);","LostKeyboardFocus += (_, _) => Hold(null);").replace("var hwnd = new WindowInteropHelper(this).Handle;", "var hwnd = (nint)0;")
    save(s/"MainWindow.Visuals.cs",t)
    edit(s/"MainWindow.xaml.cs",[("dialog.ShowDialog(this)","dialog.ShowDialog()"),("Environment.ProcessPath!",'Path.Combine(Traveler.PanelHost.Home, "组件", "星轨游戏会话.exe")')])
    edit(s/"Session.cs",[("var steam = Registry", "if (ValidGame(Traveler.PanelHost.DreamRoot)) return Traveler.PanelHost.DreamRoot;\n        var steam = Registry")])
    copy(home/"EpochView.xaml",e/"MainWindow.xaml")
    copy(home/"EpochLayout.cs",e/"EpochLayout.cs")
    f=e/"MainWindow.xaml.cs"
    layout=f.read_text(encoding="utf-8-sig")
    old_header=layout.index("            var host = group.Key")
    rows=layout.index("            foreach (var feature in group)",old_header)
    save(f,layout[:old_header]+"            var host = FeatureGroup(group.Key);\n"+layout[rows:])
    edit(f,[
        ("InitializeComponent();","InitializeComponent();\n        RunEditor.GuideAppearance.ApplyPalette(this,false,SystemParameters.HighContrast,SystemParameters.ClientAreaAnimation,false);"),
        ('Brush("Muted")','Brush("Secondary")'),
        ("new SolidColorBrush(Color.FromRgb(255, 166, 149))",'Brush("DangerInk")'),
        ("Tabs.IsEnabled = Ready;","FeatureHost.IsEnabled = ItemPage.IsEnabled = EquipmentPage.IsEnabled = Ready;"),
        ("new GridLength(52)","new GridLength(46)"),
        ("MinHeight = 44","MinHeight = 50"),
        ("Width = feature.Action ? 84 : 67", "Width = feature.Action ? 98 : 82, Padding = new Thickness(4, 3, 4, 3), TextAlignment = TextAlignment.Center"),
        ("Text = feature.Unit, Foreground", "Text = feature.Unit, VerticalAlignment = VerticalAlignment.Center, Foreground"),
        ("Text = feature.Name }","Text = feature.Name, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap }"),
        ("FontSize = 11, Margin = new Thickness(0, 3, 4, 0)","FontSize = 12, Margin = new Thickness(0, 3, 5, 2)"),
        ("row.Children.Add(toggle);","System.Windows.Automation.AutomationProperties.SetName(toggle,feature.Name);\n                row.Children.Add(toggle);"),
        ("values.Children.Add(value);","System.Windows.Automation.AutomationProperties.SetName(value,feature.Name);\n                    values.Children.Add(value);")
    ])
    edit(e/"GameLauncher.cs",[(r'public const string GameDirectory = @"D:\Steam\steamapps\common\Last Epoch";','public static string GameDirectory => Traveler.PanelHost.EpochRoot;')])
    edit(e/"RuntimeInstaller.cs",[("var folder=AppContext.BaseDirectory;",'var folder=Path.Combine(Traveler.PanelHost.Home,"资料","最后纪元");')])
    # Installing a loader is an explicit library action. Idle polling only reads the connection.
    f=e/"MainWindow.xaml.cs";t=f.read_text(encoding="utf-8-sig")
    start=t.index("else if (!runtimePrepared)");end=t.index("LaunchButton.IsEnabled = !running;",start)
    save(f,t[:start]+t[end:])
    native_page(m/"Main.xaml",True);edit(m/"Main.xaml",[('CornerRadius="3"','CornerRadius="14"'),('CornerRadius="4"','CornerRadius="18"')],True)
    f=m/"App.cs";t=f.read_text(encoding="utf-8-sig")
    t=t[:t.index("    static class Program")]+t[t.index("    class StatRow"):]
    save(f,t.replace("readonly Window Window","readonly Traveler.GamePage Window").replace("(Window)XamlReader.Load","(Traveler.GamePage)XamlReader.Load"))
    edit(m/"Connection.cs",[("using System.Web.Script.Serialization;","using System.Text.Json;"),("var json = new JavaScriptSerializer { MaxJsonLength = 4194304 };",""),("json.Deserialize","JsonSerializer.Deserialize"),("json.Serialize","JsonSerializer.Serialize"),("public Connection(string folder)","public Connection(string folder,bool install=false)"),("Install(folder);","if (install) Install(folder);")])
    edit(m/"Connection.cs",[("if (!IsGame(folder)) throw", "if (!install && !IsGame(folder)) return;\n            if (!IsGame(folder)) throw"),("var request = args == null", 'if (pipeName == null) throw new IOException("请设置游戏目录并部署连接模组。");\n            var request = args == null')])
    srcs=[(dream/"src/Desktop/Assets/Descriptions.zip","RunEditor.Descriptions"),(epoch/"artifacts/runtime-package/runtime.zip","EpochTrainer.Runtime.zip"),(epoch/"artifacts/runtime-package/runtime-manifest.json","EpochTrainer.RuntimeManifest.json"),(dream/"星轨修改器/工程/Catalog.json","Catalog.json")]
    for nm in ("Main.xaml","Bridge.js","MonsterNames.js","BattleAutosave.js","AutoBattle.js"):srcs.append((m/nm,nm))
    refs="".join(f'<EmbeddedResource Include="{f}" LogicalName="{n}"/>' for f,n in srcs)
    copy(dream/"星轨修改器/工程/Assets",s/"Assets")
    save(panels/"TravelerPanels.csproj",f'''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0-windows</TargetFramework><UseWPF>true</UseWPF><ImplicitUsings>enable</ImplicitUsings><AllowUnsafeBlocks>true</AllowUnsafeBlocks><Nullable>annotations</Nullable></PropertyGroup><ItemGroup><Page Remove="Meteor/Main.xaml"/><Resource Include="Star/Assets/Orbit.jpg;Star/Assets/StarTrack.ico"/>{refs}</ItemGroup></Project>''')
    dotnet(panels/"TravelerPanels.csproj")
    copy(panels/"bin/Release/net10.0-windows/TravelerPanels.dll",dest/"TravelerPanels.dll")
    tai=root/"taiwu";source(TOOLS/"太吾异世劫/src",tai,["Program.cs"])
    edit(tai/"Catalog.cs",[('AppContext.BaseDirectory, "data", "catalog.json"','MainForm.DataDirectory, "catalog.json"')])
    f=tai/"MainForm.cs";t=f.read_text(encoding="utf-8-sig").replace("internal sealed class MainForm","public sealed class MainForm").replace("internal MainForm()",'''public static string DataDirectory = "";
    public static string GameDirectory = "";
    public MainForm()''').replace(r'@"D:\Steam\steamapps\common\Realm of Taiwu\Realm of Taiwu.exe"','Path.Combine(GameDirectory,"Realm of Taiwu.exe")')
    values=dict(zip("Background Surface SurfaceRaised Border Foreground Muted Accent AccentHover AccentText Selected Danger".split(),"F3F3F8 FFFFFF F6F6FA DFE0E9 191A23 595C70 5948B7 49399F FFFFFF EFEDFD B22E35".split()))
    t=re.sub(r"(private static readonly Color (\w+) = )Color.FromArgb\([^\n;]+\)",lambda m:m[1]+'ColorTranslator.FromHtml("#'+values[m[2]]+'")',t)
    t=t[:t.index("    private void BuildUi()")]+t[t.index("    private void ConfigureTraitGrid()"):]
    t=t[:t.index("    private Panel PageHeading(")]+t[t.index("    private async void BeginRefresh()"):]
    save(f,t)
    edit(f,[
        ("public sealed class MainForm","public sealed partial class MainForm"),
        ("AutoScaleMode = AutoScaleMode.Dpi","AutoScaleMode = AutoScaleMode.None"),
        ("MinimumSize = new Size(900, 600);","MinimumSize = Size.Empty;"),
        ("readonly ComboBox equipmentPicker = new();","readonly ComboBox equipmentPicker = new HandbookChoice();"),
        ("readonly ComboBox candidateCombo = new();","readonly ComboBox candidateCombo = new HandbookChoice();"),
        ("等待已装备装备","尚未读取穿戴装备"),
        ("private readonly Button applyTraitButton = new();","private Button applyTraitButton = null!;"),
        ("traitGrid.BorderStyle = BorderStyle.FixedSingle","traitGrid.BorderStyle = BorderStyle.None"),
        ("DataGridViewHeaderBorderStyle.Single","DataGridViewHeaderBorderStyle.None"),
        ("traitGrid.ColumnHeadersHeight = 34","traitGrid.ColumnHeadersHeight = U(34)"),
        ("traitGrid.RowTemplate.Height = 42","traitGrid.RowTemplate.Height = U(40)"),
        ("BackColor = Color.FromArgb(22, 40, 44)","BackColor = SurfaceRaised"),
        ('$"当前 {pair.Item2:N0}"','$"{pair.Item2:N0}"'),
        ("processLabel.Text = result.Error;",'processLabel.Text = "载入角色后自动读取";'),
        ("processLabel.Text = footerLabel.Text = ex.Message;",'processLabel.Text = "稍后将自动重试"; footerLabel.Text = ex.Message;'),
        ("connectionLabel.ForeColor = color;",'connectionLabel.ForeColor = color == Muted ? Foreground : color;\n        if(!snapshot.HasValue) foreach(var value in currencyValues.Values)value.Text="—";\n        SetWriteBusy(writeBusy);'),
        ("button.Enabled = !busy;","button.Enabled = !busy && snapshot.HasValue;"),
        ("applyTraitButton.Enabled = !busy;","applyTraitButton.Enabled = !busy && snapshot.HasValue && candidateCombo.SelectedItem is TraitOption;"),
        ("private void SelectCandidate()\n    {","private void SelectCandidate()\n    {\n        SetWriteBusy(writeBusy);"),
        ("e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;\n        using var path = RoundedPath(ClientRectangle, Radius);","e.Graphics.Clear(Parent?.BackColor ?? BackColor);\n        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;\n        using var path = RoundedPath(ClientRectangle, Radius);"),
        ("using var path = RoundedPanel.RoundedPath(rect, Radius);","e.Graphics.Clear(Parent?.BackColor ?? BackColor);\n        using var path = RoundedPanel.RoundedPath(rect, Radius);"),
        ("new SolidBrush(hovered && HoverColor != Color.Empty ? HoverColor : BackColor)","new SolidBrush(!Enabled ? ColorTranslator.FromHtml(\"#EDEEF8\") : hovered && HoverColor != Color.Empty ? HoverColor : BackColor)"),
        ("rect, ForeColor, TextFormatFlags.HorizontalCenter","rect, Enabled ? ForeColor : ColorTranslator.FromHtml(\"#686576\"), TextFormatFlags.HorizontalCenter"),
        ("e.Graphics.FillPath(brush, path);\n        TextRenderer","e.Graphics.FillPath(brush, path);\n        if(Focused && ShowFocusCues){ using var focus = new Pen(ColorTranslator.FromHtml(\"#6552CD\"),2); e.Graphics.DrawPath(focus,path); }\n        TextRenderer")
    ])
    copy(home/"TaiwuLayout.cs",tai/"TaiwuLayout.cs")
    save(tai/"TaiwuPanel.csproj",'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0-windows</TargetFramework><UseWindowsForms>true</UseWindowsForms><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>')
    dotnet(tai/"TaiwuPanel.csproj")
    copy(tai/"bin/Release/net10.0-windows/TaiwuPanel.dll",dest/"TaiwuPanel.dll")
    copy(TOOLS/"太吾异世劫/data/catalog.json",OUT/"资料/太吾异世劫/catalog.json")
    player=root/"player";source(dream/"星轨修改器/工程",player,["App.xaml","App.xaml.cs","Program.cs","MainWindow.xaml","MainWindow.xaml.cs","MainWindow.Visuals.cs","Controls.xaml","Appearance.cs"])
    t=(dream/"星轨修改器/工程/Program.cs").read_text(encoding="utf-8-sig")
    save(player/"Program.cs",t[:t.index("        var app=")]+"        return 2;\n    }\n}\n")
    save(player/"Player.csproj",'''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>WinExe</OutputType><TargetFramework>net10.0-windows</TargetFramework><UseWPF>true</UseWPF><ImplicitUsings>enable</ImplicitUsings><AllowUnsafeBlocks>true</AllowUnsafeBlocks><AssemblyName>星轨游戏会话</AssemblyName><Nullable>enable</Nullable></PropertyGroup><ItemGroup><EmbeddedResource Include="Catalog.json" LogicalName="Catalog.json"/></ItemGroup></Project>''')
    copy(dream/"星轨修改器/工程/Catalog.json",player/"Catalog.json")
    run(["dotnet","publish",player/"Player.csproj","-c","Release","-r","win-x64","--self-contained","false","-p:PublishSingleFile=true","-p:NuGetAudit=false","-o",player/"publish"],root,root/"build.log")
    copy(player/"publish/星轨游戏会话.exe",dest/"星轨游戏会话.exe")
    save(dest/"desktop.runtimeconfig.json",'{"runtimeOptions":{"tfm":"net10.0","framework":{"name":"Microsoft.WindowsDesktop.App","version":"10.0.0"}}}')

if __name__=="__main__":build()

