namespace TaiwuModifier;

public sealed partial class MainForm
{
    private readonly Dictionary<string, Button> filterButtons = new();
    private readonly Label emptyTraits = new();
    private int U(int dip) => (int)Math.Round(dip * DeviceDpi / 96.0);
    private Padding Space(int x, int y) => new(U(x), U(y), U(x), U(y));
    private static Font Face(float size, bool bold = false) =>
        new("Microsoft YaHei UI", size, bold ? FontStyle.Bold : FontStyle.Regular);

    private TableLayoutPanel Table(Color color, int columns, int rows) =>
        new() { Dock = DockStyle.Fill, ColumnCount = columns, RowCount = rows,
            BackColor = color, Margin = Padding.Empty, Padding = Padding.Empty };

    private static Label FieldLabel(string text, float size, Color color, bool bold = false) =>
        new() { Text = text, Font = Face(size,bold), ForeColor = color, Dock = DockStyle.Fill,
            TextAlign = ContentAlignment.MiddleLeft, Margin = Padding.Empty, AutoEllipsis = true };

    private RoundedPanel Card() => new() { Dock = DockStyle.Fill, Radius = U(20), BorderColor = Border,
        BackColor = Surface, Padding = Space(19,13), Margin = Padding.Empty };

    private RoundedButton Pill(string text, Color fill, Color ink, int width) =>
        new() { Text = text, BackColor = fill, ForeColor = ink, HoverColor = fill == Accent ? AccentHover : Selected,
            Font = Face(9.5F,true), Width = U(width), Height = U(33), Radius = U(16),
            Margin = Padding.Empty, Anchor = AnchorStyles.Left };

    private void BuildUi()
    {
        var root = Table(Background,1,4);
        root.Padding = Space(8,3);
        root.RowStyles.Add(new RowStyle(SizeType.Absolute,U(38)));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute,U(49)));
        root.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute,U(32)));
        Controls.Add(root);
        var status = Table(Background,2,1);
        status.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        status.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        connectionLabel.Font = Face(12,true); connectionLabel.ForeColor = Foreground;
        connectionLabel.AutoSize = true; connectionLabel.Anchor = AnchorStyles.Left;
        connectionLabel.Text = "正在检测游戏"; connectionLabel.Margin = new Padding(0,0,U(15),0);
        processLabel.Font = Face(9); processLabel.ForeColor = Muted; processLabel.AutoEllipsis = true;
        processLabel.Dock = DockStyle.Fill; processLabel.TextAlign = ContentAlignment.MiddleLeft;
        status.Controls.Add(connectionLabel,0,0); status.Controls.Add(processLabel,1,0);
        root.Controls.Add(status,0,0);

        var nav = new RoundedPanel { Anchor=AnchorStyles.Left, Width=U(211), Height=U(39),
            Padding=Space(3,3), Margin=Padding.Empty, BackColor=ControlFill, Radius=U(19) };
        var rail = Table(ControlFill,2,1);
        rail.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));
        rail.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));
        tabBasic=Pill("基础功能",Surface,Accent,100);tabEquipment=Pill("装备词缀",ControlFill,Muted,100);
        tabBasic.Click+=(_,_)=>ShowPage("basic");tabEquipment.Click+=(_,_)=>ShowPage("equipment");
        rail.Controls.Add(tabBasic,0,0);rail.Controls.Add(tabEquipment,1,0);nav.Controls.Add(rail);
        root.Controls.Add(nav,0,1);
        var host=new Panel{Dock=DockStyle.Fill, BackColor=Background, Margin=Padding.Empty};
        basicPage=Basic(); equipmentPage=Equipment();
        host.Controls.Add(basicPage);host.Controls.Add(equipmentPage);root.Controls.Add(host,0,2);
        footerLabel.Font=Face(9);footerLabel.ForeColor=Muted;footerLabel.Dock=DockStyle.Fill;
        footerLabel.TextAlign=ContentAlignment.MiddleLeft;footerLabel.AutoEllipsis=true;
        root.Controls.Add(footerLabel,0,3);ShowPage("basic");
    }

    private static Color ControlFill => ColorTranslator.FromHtml("#EDEEF8");
    private void ShowPage(string key)
    {
        bool basic=key=="basic";
        basicPage.Visible=basic;equipmentPage.Visible=!basic;
        (basic ? basicPage : equipmentPage).BringToFront();
        tabBasic.BackColor=basic ? Surface : ControlFill;tabBasic.ForeColor=basic ? Accent : Muted;
        tabEquipment.BackColor=basic ? ControlFill : Surface;tabEquipment.ForeColor=basic ? Muted : Accent;
    }

    private RoundedPanel Field(TextBox input, string placeholder, string accessible)
    {
        var shell=new RoundedPanel {Dock=DockStyle.Fill,Radius=U(11),BorderColor=Border,BackColor=SurfaceRaised,
            Padding=Space(10,0),Margin=new Padding(0,U(6),U(12),U(6))};
        input.BorderStyle=BorderStyle.None;input.BackColor=SurfaceRaised;input.ForeColor=Foreground;
        input.Font=Face(10);input.PlaceholderText=placeholder;input.AccessibleName=accessible;
        input.Anchor=AnchorStyles.Left|AnchorStyles.Right;input.Margin=Padding.Empty;
        var align=Table(SurfaceRaised,1,1);align.Controls.Add(input,0,0);shell.Controls.Add(align);
        input.Enter+=(_,_)=>{shell.BorderColor=Accent;shell.Invalidate();};
        input.Leave+=(_,_)=>{shell.BorderColor=Border;shell.Invalidate();};
        return shell;
    }

    private Panel Basic()
    {
        var page=Table(Background,1,2);
        page.RowStyles.Add(new RowStyle(SizeType.Absolute,U(270)));
        page.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        var card=Card();page.Controls.Add(card,0,0);
        var grid=Table(Surface,4,6);
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,51));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,49));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,U(194)));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,U(72)));
        foreach(int height in new[]{33,28,25,50,50,50})grid.RowStyles.Add(new RowStyle(SizeType.Absolute,U(height)));
        grid.Controls.Add(FieldLabel("存档资源",15,Foreground,true),0,0);grid.SetColumnSpan(grid.GetControlFromPosition(0,0)!,4);
        var subtitle=FieldLabel("载入存档后可查看当前数量，并分别调整三种资源。",9.5F,Muted);
        grid.Controls.Add(subtitle,0,1);grid.SetColumnSpan(subtitle,4);
        string[] titles={"资源","当前数量","目标数量"};
        for(int i=0;i<3;i++)grid.Controls.Add(FieldLabel(titles[i],9,Muted),i,2);
        int row=3;
        foreach(var (name,key) in new[]{("银钱","silver"),("金石","goldstone"),("灵玉","spiritJade")})
        {
            var value=FieldLabel("—",12,Foreground,true);
            var input=new TextBox();var action=Pill("应用",Accent,AccentText,70);
            action.Enabled=false;action.AccessibleName="应用"+name;action.Click+=(_,_)=>ApplyCurrency(key);
            currencyValues[key]=value;currencyInputs[key]=input;currencyButtons[key]=action;
            grid.Controls.Add(FieldLabel(name,10.5F,Foreground,true),0,row);grid.Controls.Add(value,1,row);
            grid.Controls.Add(Field(input,"输入数量",name+"目标数量"),2,row);grid.Controls.Add(action,3,row++);
        }
        card.Controls.Add(grid);return page;
    }

    private Panel Equipment()
    {
        var page=Table(Background,1,5);
        page.RowStyles.Add(new RowStyle(SizeType.Absolute,U(55)));
        page.RowStyles.Add(new RowStyle(SizeType.Absolute,U(45)));
        page.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        page.RowStyles.Add(new RowStyle(SizeType.Absolute,U(10)));
        page.RowStyles.Add(new RowStyle(SizeType.Absolute,U(157)));
        var selector=Card();selector.Padding=Space(16,6);
        var top=Table(Surface,3,1);top.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,U(80)));
        top.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,55));top.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,45));
        top.Controls.Add(FieldLabel("穿戴装备",10,Foreground,true),0,0);
        SetupCombo(equipmentPicker,"穿戴装备");equipmentPicker.SelectedIndexChanged+=(_,_)=>{if(!updatingEquipmentPicker)SelectEquipment();};
        top.Controls.Add(equipmentPicker,1,0);
        selectedEquipmentLabel.Font=Face(9);selectedEquipmentLabel.ForeColor=Muted;selectedEquipmentLabel.Dock=DockStyle.Fill;
        selectedEquipmentLabel.TextAlign=ContentAlignment.MiddleLeft;selectedEquipmentLabel.AutoEllipsis=true;
        top.Controls.Add(selectedEquipmentLabel,2,0);selector.Controls.Add(top);page.Controls.Add(selector,0,0);
        var filters=Table(Background,4,1);
        int col=0;
        foreach(var (title,key) in new[]{("全部词条","all"),("数值词条","numeric"),("特殊词条","special")})
        {
            filters.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,U(95)));
            var b=Pill(title,key=="all"? Selected:Background,key=="all"? Accent:Muted,90);
            b.Click+=(_,_)=>{traitFilter=key;
                foreach(var pair in filterButtons){pair.Value.ForeColor=pair.Key==key?Accent:Muted;pair.Value.BackColor=pair.Key==key?Selected:Background;}
                FilterTraitRows();};
            filterButtons[key]=b;filters.Controls.Add(b,col++,0);
        }
        filters.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));page.Controls.Add(filters,0,1);
        var tableCard=Card();tableCard.Padding=Space(12,7);ConfigureTraitGrid();tableCard.Controls.Add(traitGrid);
        emptyTraits.Text="选择已穿戴的装备后，这里会显示词条。";emptyTraits.ForeColor=Muted;
        emptyTraits.Font=Face(10);emptyTraits.TextAlign=ContentAlignment.MiddleCenter;emptyTraits.BackColor=Surface;
        emptyTraits.AutoSize=false;tableCard.Controls.Add(emptyTraits);emptyTraits.BringToFront();
        void PositionEmpty() => emptyTraits.SetBounds(U(12),Math.Max(U(43),(tableCard.Height-U(28))/2),
            Math.Max(0,tableCard.Width-2*U(12)),U(28));
        tableCard.SizeChanged+=(_,_)=>PositionEmpty();PositionEmpty();
        traitGrid.RowsAdded+=(_,_)=>emptyTraits.Visible=false;
        traitGrid.RowsRemoved+=(_,_)=>emptyTraits.Visible=traitGrid.Rows.Count==0;
        page.Controls.Add(tableCard,0,2);
        var editor=Card();var grid=Table(Surface,3,4);
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,62));grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,38));grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,U(125)));
        foreach(var h in new[]{28,23,46,28})grid.RowStyles.Add(new RowStyle(SizeType.Absolute,U(h)));
        var heading=FieldLabel("编辑词条",13,Foreground,true);grid.Controls.Add(heading,0,0);grid.SetColumnSpan(heading,3);
        grid.Controls.Add(FieldLabel("替换词条",9,Muted),0,1);grid.Controls.Add(FieldLabel("目标数值",9,Muted),1,1);
        SetupCombo(candidateCombo,"替换词条");candidateCombo.SelectedIndexChanged+=(_,_)=>SelectCandidate();
        grid.Controls.Add(candidateCombo,0,2);grid.Controls.Add(Field(traitValueBox,"输入数值","词条目标数值"),1,2);
        applyTraitButton=Pill("应用并读回",Accent,AccentText,116);applyTraitButton.Enabled=false;
        applyTraitButton.Click+=(_,_)=>ApplyTrait();grid.Controls.Add(applyTraitButton,2,2);
        traitHelpLabel.Dock=rangeLabel.Dock=DockStyle.Fill;traitHelpLabel.AutoEllipsis=rangeLabel.AutoEllipsis=true;
        traitHelpLabel.TextAlign=rangeLabel.TextAlign=ContentAlignment.MiddleLeft;
        traitHelpLabel.Font=rangeLabel.Font=Face(9);traitHelpLabel.ForeColor=Muted;rangeLabel.ForeColor=Accent;
        grid.Controls.Add(traitHelpLabel,0,3);grid.Controls.Add(rangeLabel,1,3);grid.SetColumnSpan(rangeLabel,2);
        editor.Controls.Add(grid);page.Controls.Add(editor,0,4);
        return page;
    }

    private void SetupCombo(ComboBox combo,string title)
    {
        combo.DropDownStyle=ComboBoxStyle.DropDownList;combo.FlatStyle=FlatStyle.Flat;combo.Font=Face(10);
        combo.DrawMode=DrawMode.OwnerDrawFixed;combo.ItemHeight=U(28);
        combo.Anchor=AnchorStyles.Left|AnchorStyles.Right;combo.Margin=new Padding(0,0,U(12),0);
        combo.BackColor=SurfaceRaised;combo.ForeColor=Foreground;combo.AccessibleName=title;
    }
}

internal sealed class HandbookChoice : ComboBox
{
    protected override void OnDrawItem(DrawItemEventArgs e)
    {
        string text = e.Index >= 0 && e.Index < Items.Count ? GetItemText(Items[e.Index]) ?? "" : "";
        bool selected = e.State.HasFlag(DrawItemState.Selected);
        using var back = new SolidBrush(selected ? Color.FromArgb(239,237,253) : Color.White);
        e.Graphics.FillRectangle(back,e.Bounds);
        var box = Rectangle.Inflate(e.Bounds,-6,0);
        TextRenderer.DrawText(e.Graphics,text,Font,box,Color.FromArgb(25,26,35),
            TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
        e.DrawFocusRectangle();
    }

    protected override void WndProc(ref Message m)
    {
        base.WndProc(ref m);
        const int paint=0x000F, printClient=0x0318, print=0x0317;
        if (m.Msg!=paint && m.Msg!=printClient && m.Msg!=print) return;
        if (Width<12 || Height<8) return;
        using var g=m.Msg==paint ? CreateGraphics() : Graphics.FromHdc(m.WParam);
        g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
        g.Clear(Parent?.BackColor ?? Color.White);
        float scale=DeviceDpi/96f;
        var bounds=new Rectangle(1,1,Width-3,Height-3);
        using var path=RoundedPanel.RoundedPath(bounds,(int)(11*scale));
        using var bg=new SolidBrush(BackColor);
        using var line=new Pen(Focused?Color.FromArgb(101,82,205):Color.FromArgb(223,224,233),Focused?2:1);
        g.FillPath(bg,path);g.DrawPath(line,path);
        string title=SelectedIndex>=0 ? Text : (AccessibleName=="穿戴装备" ? "选择装备" : "选择词条");
        var textRect=new Rectangle((int)(10*scale),0,Math.Max(0,Width-(int)(38*scale)),Height);
        TextRenderer.DrawText(g,title,Font,textRect,SelectedIndex>=0 ? ForeColor : Color.FromArgb(89,92,112),
            TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
        float x=Width-15*scale,y=Height*.5f;
        using var pen=new Pen(Color.FromArgb(81,66,173),1.5f*scale);
        g.DrawLines(pen,new PointF[]{new(x-4*scale,y-2*scale),new(x,y+2*scale),new(x+4*scale,y-2*scale)});
    }
}

