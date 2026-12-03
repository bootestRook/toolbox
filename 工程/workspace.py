from pathlib import Path
import json
import uuid
from PySide6.QtCore import Qt,QSize,QRectF,QTimer
from PySide6.QtGui import QIcon,QPixmap,QPainter,QPainterPath,QColor,QLinearGradient
from PySide6.QtWidgets import (QWidget,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QStackedWidget,
                               QScrollArea,QCheckBox,QSizePolicy,QMessageBox)
from catalog import GAMES,BY_ID,MODS
from game_pages import PageStack

STYLE="""
QWidget#Workspace,QWidget#Detail,QWidget#Settings,QStackedWidget#Contents{background:#f3f3f8;color:#191a23;}
QFrame#Rail{background:#fafafe;border-right:1px solid #dfe0e9;}
QLabel{color:#191a23;}QLabel#Muted{color:#595c70;font-size:13px;}QLabel#Title{font-size:20px;font-weight:bold;}
QPushButton{border:0;background:#edeef8;color:#5142ad;font-size:13px;font-weight:600;padding:7px 13px;border-radius:15px;}
QPushButton:hover{background:#e1def6;}QPushButton:disabled{color:#777381;background:#e4e3eb;}
QPushButton#RailItem{text-align:left;background:transparent;color:#282638;padding:7px 8px;border-radius:10px;}
QPushButton#RailItem:hover,QPushButton#RailItem:checked,QPushButton#Section:checked{background:#e6e1fb;color:#5142ad;}
QPushButton#Section{background:transparent;color:#595c70;}QPushButton#Section:hover{background:#edeef8;}
QPushButton#Primary{background:#5948b7;color:white;}QPushButton#Primary:disabled{background:#dfdce9;color:#706d79;}
QFrame#Card{background:white;border:1px solid #dfe0e9;border-radius:19px;}
QScrollArea,QStackedWidget{border:0;}
QCheckBox{font-size:14px;color:#22212c;spacing:8px;}QCheckBox:focus,QPushButton:focus{outline:1px solid #6552cd;}
QWidget#Settings QCheckBox::indicator{width:16px;height:16px;border:1px solid #858294;border-radius:5px;background:#fff;}
QWidget#Settings QCheckBox::indicator:checked{background:#5948b7;border-color:#5948b7;image:url("__CHECK_ICON__");}
"""
def label(text,name=""):
    obj=QLabel(text);obj.setObjectName(name);obj.setWordWrap(True);return obj
def button(text,fn,name=""):
    b=QPushButton(text);b.setObjectName(name);b.setCursor(Qt.CursorShape.PointingHandCursor);b.clicked.connect(lambda checked=False:fn());return b
def clear(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
def tabs(g):
    groups={"dream":[("dream","旅人手册"),("stars","星轨进度")],"desk":[("desk","离线编辑"),("effects","仆从与药水"),("attributes","属性与耗蓝")],"blade":[]}
    return [*groups.get(g["id"],[(g["id"],"修改功能")]),("settings","模组与目录" if g.get("mods") else "游戏目录")]

class Cover(QFrame):
    def __init__(self,home):
        super().__init__();self.home=home;self.picture=QPixmap();self.setFixedHeight(86)
        row=QHBoxLayout(self);row.setContentsMargins(21,9,18,9);v=QVBoxLayout();v.setSpacing(0);row.addLayout(v,1)
        self.en=QLabel();self.en.setStyleSheet("color:#eae8f9;font-size:11px;letter-spacing:1px;background:transparent")
        self.name=QLabel();self.name.setStyleSheet("color:white;font-weight:bold;font-size:27px;background:transparent")
        v.addWidget(self.en);v.addWidget(self.name);self.play=QPushButton("▷　启动游戏");self.play.setCursor(Qt.CursorShape.PointingHandCursor);row.addWidget(self.play)
    def select(self,g,installed):
        self.picture=QPixmap(str(self.home/"界面/封面"/(g["id"]+"-hero.jpg")))
        self.name.setText(g["name"]);self.en.setText(g["en"].upper());self.play.setVisible(bool(installed and g["id"]!="epoch"));self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect=QRectF(self.rect());clip=QPainterPath();clip.addRoundedRect(rect,19,19);p.setClipPath(clip);p.fillRect(rect,QColor("#29263f"))
        if not self.picture.isNull():
            pw,ph=self.picture.width(),self.picture.height()
            scale=max(self.width()/pw,self.height()/ph)
            sw,sh=self.width()/scale,self.height()/scale
            p.drawPixmap(rect,self.picture,QRectF((pw-sw)/2,(ph-sh)*.43,sw,sh))
        shade=QLinearGradient(0,0,self.width(),0);shade.setColorAt(0,QColor(26,23,50,235));shade.setColorAt(.56,QColor(44,34,65,120));shade.setColorAt(1,QColor(40,32,65,65));p.fillRect(rect,shade);p.end()

class Workspace(QWidget):
    def __init__(self,owner,home):
        super().__init__();self.owner=owner;self.home=home;self.current=None;self.active_key=None;self.loading=False;self.selections={};self.pending={}
        self.setObjectName("Workspace");self.setStyleSheet(STYLE.replace("__CHECK_ICON__",(home/"界面/勾选.svg").as_posix()));outer=QHBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        rail=QFrame();rail.setObjectName("Rail");rail.setFixedWidth(174);outer.addWidget(rail)
        side=QVBoxLayout(rail);side.setContentsMargins(12,18,12,14);side.setSpacing(5)
        brand=QHBoxLayout();logo=QLabel();logo.setPixmap(QIcon(str(home/"界面/手册.ico")).pixmap(31,31));brand.addWidget(logo);brand.addWidget(label("旅人工具箱","Title"));brand.addStretch();side.addLayout(brand);side.addSpacing(10)
        side.addWidget(button("‹　返回游戏库",owner.go_home));side.addSpacing(15);side.addWidget(label("我的游戏","Muted"));self.links={}
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setStyleSheet("background:transparent;");lst=QWidget();ls=QVBoxLayout(lst);ls.setContentsMargins(0,0,0,0);ls.setSpacing(3)
        for g in GAMES:
            b=button(g["name"],lambda g=g:self.select(g["id"]),"RailItem");b.setIcon(QIcon(str(home/"界面/封面"/(g["id"]+"-card.jpg"))));b.setIconSize(QSize(34,25));b.setCheckable(True);ls.addWidget(b);self.links[g["id"]]=b
        ls.addStretch();scroll.setWidget(lst);side.addWidget(scroll,1)
        detail=QWidget();detail.setObjectName("Detail");outer.addWidget(detail,1)
        col=QVBoxLayout(detail);col.setContentsMargins(15,12,15,11);col.setSpacing(7)
        self.cover=Cover(home);col.addWidget(self.cover);self.cover.play.clicked.connect(lambda:self.perform("play",[self.current["id"]]))
        self.nav=QHBoxLayout();col.addLayout(self.nav)
        self.contents=QStackedWidget();self.contents.setObjectName("Contents");col.addWidget(self.contents,1)
        self.meta=QScrollArea();self.meta.setWidgetResizable(True);self.contents.addWidget(self.meta)
        self.pages=PageStack(home,self.contents)
        self.note=label("","Muted");self.note.hide();col.addWidget(self.note)
    def perform(self,action,args):
        try:return self.owner.api.action(action,args)
        except Exception as e:self.tell(str(e));return False
    def tell(self,text):
        self.note.setText(text);self.note.setVisible(bool(text))
    def select(self,ident,key=None):
        if self.loading:return
        self.loading=True
        before=self.pages.active
        try:
            g=BY_ID[ident];key=key or tabs(g)[0][0];root=self.owner.api.path(g)
            self.current=g;self.active_key=key;self.owner.deck.setCurrentWidget(self)
            self.displayed_root=root
            self.cover.select(g,root);self.tell("")
            for k,b in self.links.items():b.setChecked(k==ident)
            clear(self.nav)
            for k,title in tabs(g):
                b=button(title,lambda k=k:self.select(ident,k),"Section");b.setCheckable(True);b.setChecked(k==key);self.nav.addWidget(b)
            self.nav.addStretch();self.nav.addWidget(label(g["version"],"Muted"))
            if key=="settings":
                self.pages.hide();self.contents.setCurrentWidget(self.meta);self.settings(g,root)
            else:
                self.pages.open(key,root or self.home/"资料"/g["name"]/"未安装")
            if self.owner.api.settings.data.get("recent",[])[:1]!=[ident]:
                recent=self.owner.api.settings.data.get("recent",[]);self.owner.api.settings.put("recent",[ident,*[n for n in recent if n!=ident]][:10])
        except Exception as e:
            self.pages.hide();self.contents.setCurrentWidget(self.meta);self.settings(g,root);self.tell("功能页载入失败。"+str(e))
        finally:self.loading=False
    def settings(self,g,root):
        panel=QWidget();panel.setObjectName("Settings");box=QVBoxLayout(panel);box.setAlignment(Qt.AlignmentFlag.AlignTop);box.setContentsMargins(4,5,4,8);box.setSpacing(12)
        def card():
            f=QFrame();f.setObjectName("Card");box.addWidget(f);c=QVBoxLayout(f);c.setContentsMargins(19,15,19,15);c.setSpacing(8);return c
        c=card();bar=QHBoxLayout();c.addLayout(bar);bar.addWidget(label("游戏目录","Title"),1)
        def choose():
            if self.perform("select_folder",[g["id"]]):self.select(g["id"],"settings")
        api=self.owner.api
        scan=button("正在检测…" if api.scanning else "重新检测",api.rescan)
        scan.setDisabled(api.scanning);bar.addWidget(scan)
        bar.addWidget(button("选择目录",choose))
        path_label=label(str(root or ("正在本机查找游戏安装目录…" if api.scanning else "尚未找到游戏安装目录。")),"Muted")
        path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        c.addWidget(path_label)
        if api.scan_error:c.addWidget(label(api.scan_error,"Muted"))
        c.addWidget(label(g["intro"],"Muted"))
        if g.get("mods"):
            c=card();c.addWidget(label("模组部署","Title"));status=self.perform("details",[g["id"]]) or {"mods":{},"running":False}
            chosen=self.selections.setdefault(g["id"],{g["mods"][0]});checks=[]
            for k in g["mods"]:
                name,ver,desc=MODS[k];q=QCheckBox(name+"　"+ver);q.setChecked(k in chosen);checks.append(q)
                row=QHBoxLayout();row.addWidget(q,1);row.addWidget(label("已部署" if status["mods"].get(k) else "待部署","Muted"));c.addLayout(row);c.addWidget(label(desc,"Muted"))
                def changed(on,k=k):
                    (chosen.add if on else chosen.discard)(k)
                    apply.setEnabled(bool(root and chosen and not status["running"] and not self.owner.api.installing))
                q.toggled.connect(changed)
            def deploy():
                token=uuid.uuid4().hex;self.pending[token]=g["id"]
                apply.setDisabled(True);apply.setText("正在部署并校验…")
                if self.perform("deploy",[g["id"],list(chosen),token]) is False:self.pending.pop(token,None);apply.setEnabled(True)
            apply=button("一键部署所选模组",deploy,"Primary");apply.setEnabled(bool(root and chosen and not status["running"] and not self.owner.api.installing));c.addWidget(apply,0,Qt.AlignmentFlag.AlignLeft)
            if status["running"]:c.addWidget(label("请先正常退出游戏，再部署模组。","Muted"))
        prior=self.meta.takeWidget()
        if prior:prior.deleteLater()
        self.meta.setWidget(panel)
    def locations_changed(self):
        if self.current is None or not self.isVisible() or self.loading:return
        root=self.owner.api.path(self.current)
        self.cover.select(self.current,root)
        if self.active_key=="settings":
            self.settings(self.current,root)
        elif self.active_key=="princess" and root and root!=self.displayed_root:
            self.select("princess")
        elif root!=self.displayed_root:
            self.tell("游戏安装目录已更新，重新进入此功能页即可使用新位置。")
    def installed(self,token,raw):
        ident=self.pending.pop(token,None)
        if ident and self.current and self.current["id"]==ident and self.active_key=="settings":
            self.select(ident,"settings");data=json.loads(raw);self.tell(data.get("value") or data["message"])

