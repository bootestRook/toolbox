# 旅人工具箱

Windows x64 游戏工具箱，在一个窗口中管理 11 款游戏的工具和模组。《梦幻魔法公主》页面支持实时修改货币、行动力、压力、善恶、属性、人物好感和技能点，也可以按分类搜索并添加道具。

## 下载与运行

从 [GitHub Releases](https://github.com/bootestRook/toolbox/releases/latest) 下载 `TravelerToolbox.exe`，双击运行。首次启动会把约 1.2 GiB 运行文件解压到 `%LOCALAPPDATA%\TravelerWorkshop\单文件版`。后续启动复用缓存。

## 源码与构建

- `工程/` 包含工具箱主程序、面板集成、连接组件源码、打包及验证脚本。
- `界面/`、`组件/pages/` 包含游戏库界面和各游戏的页面。`模组/`、`资料/` 包含模组清单、作者说明、静态目录和随附许可证。
- 完整构建依赖 Windows x64、Python 3.13、.NET 10 SDK、Windows Desktop Runtime、相应游戏程序集和项目同级的各游戏工具源目录。`工程/build_release.py` 构建目录版主程序。准备好完整目录版后，运行 `python 工程/build_single.py` 即可生成 `单文件版/旅人工具箱.exe`。
