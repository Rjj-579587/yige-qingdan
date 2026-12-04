# 一格清单 · WorkBuddy 技能包

> 当前版本：v1.1.0（新增标题栏小窗模式和待办备注）

把 Windows 桌面悬浮待办组件「一格清单」交给 AI 助手安装、配置和二次开发。

## 一键安装提示词

复制下面这段发给 WorkBuddy / Codex / Claude Code / Trae 等 AI 助手：

```text
帮我安装 https://github.com/Rjj-579587/yige-qingdan 的技能包（一格清单 Windows 桌面待办组件）。只下载这个子目录，不要克隆整个仓库。安装后请读取 SKILL.md，并帮我把组件安装好、创建桌面快捷方式。
```

## 手动安装

GitHub 仓库和商品交付 ZIP 都附带 exe，直接运行 `python scripts/install.py --run` 安装；改代码后可用 `python scripts/build.py` 重新打包。

把整个 `workbuddy-skill-yigeqingdan/` 目录放到：

- WorkBuddy 用户技能目录：`~/.workbuddy/skills/`
- Codex 项目技能目录：`<项目>/.codex/skills/`
- Claude Code 项目技能目录：`<项目>/.claude/skills/`
- Trae 项目技能目录：`<项目>/.trae/skills/`

重启客户端，新会话发送「帮我安装一格清单」验证。

## 包内文件

| 文件 | 用途 |
| --- | --- |
| `SKILL.md` | 技能入口，AI 助手按此执行 |
| `icon.png` | 技能图标 |
| `assets/daily_grid_widget.py` | 商品版源码（已去除个人路径与分享码） |
| `assets/一格清单.exe` | 打包产物；GitHub 仓库和商品交付 ZIP 均附带 |
| `scripts/install.py` | 安装 + 桌面快捷方式 + 可选开机自启 |
| `scripts/build.py` | 从源码重新打包 exe（仓库版安装前先运行） |
| `docs/使用说明.md` | 最终用户手册 |
| `docs/商品化指南.md` | 小红书上架文案、交付与定价 |
| `安装提示词.md` | 一键安装指令（中英双语） |

## 功能一览

- 桌面置顶悬浮、可拖动、四边四角可缩放、收起为横条、点标题栏四格图标缩成 46×46 小方块
- 多目标管理，待办无限层级细分、同级拖拽排序、单次/每日重复、顺延
- 每条待办支持正计时与倒计时，到点响铃 + 托盘 + 弹窗；每条待办还有内联备注
- 灵感手记 + 可选每日 AI 选题（联网/本地，可一键记入灵感）
- 4 套主题皮肤、双击改名、进度条、每日提醒、开机自启
- 数据全部本地保存（`%APPDATA%\DailyGrid\`）

## 商品版说明

商品版默认**不联网、不读取任何个人路径**。如需每日 AI 选题，按 `SKILL.md` 的
「每日 AI 选题配置」写入自己的 `topics_config.json` 即可。

## License

MIT
