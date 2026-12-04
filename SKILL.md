---
name: 一格清单
description: >-
  Windows 桌面悬浮待办小组件「一格清单」的安装、启动、配置、换肤、数据管理与二次开发助手。
  当用户想要安装/打开一格清单、创建或编辑目标与待办、无限层级细分待办、给待办加计时/倒计时、
  登记灵感手记、接入每日 AI 选题、换主题皮肤、调整窗口大小、创建桌面快捷方式、开机自启，
  或想把该组件打包成 exe、改造功能、制作成可售卖的数字商品时使用此技能。
keywords: [一格清单, 桌面待办, 桌面小组件, 待办计时, 每日AI选题, 数字商品, 小红书售卖]
icon: icon.png
license: MIT
metadata:
  version: 1.1.0
  author: yikart
  homepage: https://github.com/Rjj-579587/yige-qingdan
---

# 一格清单（WorkBuddy 技能包）

本技能让 AI 助手帮用户**安装、使用、配置和二次开发**「一格清单」Windows 桌面悬浮组件。
组件为单文件 PySide6 程序，数据保存在本地，不上传云端。

## 何时使用

- 用户说「安装一格清单」「打开一格清单」「桌面待办怎么没了」→ 走「安装与启动」
- 用户想增删改目标/待办、细分层级、排序、勾选、计时 → 走「功能速查」
- 用户想换皮肤、改标题、调窗口大小、设开机自启 → 走「个性化」
- 用户想接入自己的每日 AI 选题数据源 → 走「每日 AI 选题配置」
- 用户想改代码、重新打包 exe、做成商品售卖 → 走「二次开发与商品化」

## 文件说明

- `assets/daily_grid_widget.py` — 商品版源码（不含任何个人路径或分享码）
- `assets/一格清单.exe` — 打包产物；GitHub 仓库与商品交付 ZIP 均附带，可用 `build.py` 重新生成
- `scripts/install.py` — 安装：复制 exe 到目标目录、创建桌面快捷方式、可选开机自启
- `scripts/build.py` — 从源码重新打包 exe（需 PyInstaller）
- `docs/使用说明.md` — 给最终用户的功能手册
- `docs/商品化指南.md` — 小红书上架文案、定价、交付方式与开店注意事项

## 安装与启动

仓库和商品交付 ZIP 都附带已打包的 exe，直接安装即可：

```bash
python scripts/install.py --run  # 安装、建快捷方式并启动
```

要改代码后自行重新打包，再执行：

```bash
pip install PySide6-Essentials PyInstaller pillow
python scripts/build.py          # 重新生成 assets/一格清单.exe
```

优先使用脚本，参数以用户实际环境为准（默认安装到 `%LOCALAPPDATA%\一格清单`）：

```bash
python scripts/install.py                 # 安装 + 桌面快捷方式
python scripts/install.py --autostart     # 同时设置开机自启
python scripts/install.py --run           # 装完立即启动
```

无 Python 环境时，直接把 `assets/一格清单.exe` 复制到用户指定目录，双击运行即可。
创建桌面快捷方式：右键 exe → 发送到 → 桌面快捷方式；或用 PowerShell：

```powershell
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\一格清单.lnk')
$lnk.TargetPath = 'C:\path\to\一格清单.exe'
$lnk.Save()
```

关闭组件：托盘图标右键 → 退出；数据不会丢失。

## 功能速查

- **标题**：双击标题栏改名，回车保存，同步到窗口标题与托盘；点标题栏最左侧四格图标缩成 46×46 小方块，再点方块还原（收起横条状态会保留）。
- **目标**：点底部左侧「＋」按钮，目标下拉列表末尾出现可编辑的「新目标」，输入新名字回车即创建（无弹窗、不锁主窗口）；下拉带滚动条可切目标；双击卡片改名；卡片右上角箭头一键收起/展开该目标全部待办（状态持久化，收起时新增待办会自动展开）；垃圾桶删除该目标。
- **待办**：底部输入回车添加；每条待办可无限层级细分，同级可上下拖拽排序。
- **备注**：每条待办行有备注按钮，点开在下方内联输入，回车/失焦保存；有备注时按钮变绿并悬停显示全文，任意层级都支持。
- **勾选**：点左侧圆形按钮；有子待办的父项由子项完成情况决定，不直接勾选。
- **节点折叠**：父项右侧小箭头可一键收起/展开其下全部小待办（未完成也会收起），父项本身始终可见，状态自动保存。
- **计时**：勾选框右侧时钟按钮，左键开始/暂停正计时，右键设置倒计时（1–240 分钟），到点响铃+托盘+弹窗提醒。
- **皮肤**：标题栏铃铛 → 设置 → 皮肤下拉（松绿/夜幕/暖杏/雾蓝），实时切换并保存。
- **缩放**：鼠标移到窗口四边或四角出现双向箭头，按住拖动改大小；最小宽度 300px。
- **灵感**：切换到「灵感」页登记手记；顶部每日 AI 选题可复制全文或一键记入灵感。
- **数据**：`%APPDATA%\DailyGrid\data.json`（目标、待办、灵感、计时状态、主题、名称）。

## 每日 AI 选题配置（可选）

商品版**默认不联网、不读取任何个人路径**。如需接入自己的选题源，
在 `%APPDATA%\DailyGrid\topics_config.json` 写入：

```json
{
  "local_js": "D:\\我的自动化\\daily-topics.js",
  "entry_url": "https://你的域名/?sharecode=你的分享码",
  "js_url": "https://你的域名/daily-topics.js"
}
```

说明：`entry_url` 用于先访问入口页取得站点会话 Cookie，再请求 `js_url`；
若你的数据源不需要会话，可把 `entry_url` 留空。断网或失败时使用本地 JS 与缓存
（`%APPDATA%\DailyGrid\daily_topics.json`）。选题 JS 格式参考 `docs/商品化指南.md`。

## 个性化

- 开机自启：设置弹窗勾选，或 `scripts/install.py --autostart`。写入注册表
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`。
- 提醒时间：设置弹窗可改（默认 21:00）。
- 主题变量集中在源码顶部 `THEMES` / `apply_theme_vars()`，新增皮肤按同样键名加一组颜色即可。

## 二次开发与商品化

需要 Python 3.10+ 与依赖：

```bash
pip install PySide6-Essentials PyInstaller pillow
python scripts/build.py            # 输出 dist/一格清单.exe
```

改造完成后注意：源码里**不要写入个人绝对路径、分享码或密钥**；用户信息一律走
`%APPDATA%\DailyGrid\` 下的配置文件。上架与交付见 `docs/商品化指南.md`。

## Core Rules

1. 用用户语言回复；执行长任务时报告进度。
2. 工具/文件不存在时如实说明，不虚构执行结果。
3. 修改用户数据文件（`data.json`）前先备份，改完恢复或明确告知；不要清理用户原有目标与待办。
4. 打包或覆盖 exe 前先确认旧进程已退出，避免文件占用。
5. 涉及个人目录的写入需用户确认目标位置；不要擅自删除桌面或文档里的文件。
6. 每次功能迭代都递增版本号（源码 `VERSION`、本文件 `metadata.version`、README、说明文档、商品 ZIP 命名与仓库提交同步更新）。
