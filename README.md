# 一格清单 · WorkBuddy 技能包

把 Windows 桌面悬浮待办组件「一格清单」交给 AI 助手安装、配置和二次开发。

## 一键安装提示词

复制下面这段发给 WorkBuddy / Codex / Claude Code / Trae 等 AI 助手：

```text
帮我安装 https://github.com/Rjj-579587/yige-qingdan 的技能包（一格清单 Windows 桌面待办组件）。只下载这个子目录，不要克隆整个仓库。安装后请读取 SKILL.md，并帮我把组件安装好、创建桌面快捷方式。
```

## 手动安装

从 GitHub 仓库安装时，先 `python scripts/build.py` 构建 exe（仓库不收录 exe），再运行 `python scripts/install.py --run`；从商品交付 ZIP 安装时 exe 已附带。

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
| `assets/一格清单.exe` | 打包产物；仓库按 `.gitignore` 不收录，商品交付 ZIP 附带 |
| `scripts/install.py` | 安装 + 桌面快捷方式 + 可选开机自启 |
| `scripts/build.py` | 从源码重新打包 exe（仓库版安装前先运行） |
| `docs/使用说明.md` | 最终用户手册 |
| `docs/商品化指南.md` | 小红书上架文案、交付与定价 |
| `安装提示词.md` | 一键安装指令（中英双语） |

## 功能一览

- 桌面置顶悬浮、可拖动、四边四角可缩放、收起为横条
- 多目标管理，待办无限层级细分、同级拖拽排序、单次/每日重复、顺延
- 每条待办支持正计时与倒计时，到点响铃 + 托盘 + 弹窗
- 灵感手记 + 可选每日 AI 选题（联网/本地，可一键记入灵感）
- 4 套主题皮肤、双击改名、进度条、每日提醒、开机自启
- 数据全部本地保存（`%APPDATA%\DailyGrid\`）

## 商品版说明

商品版默认**不联网、不读取任何个人路径**。如需每日 AI 选题，按 `SKILL.md` 的
「每日 AI 选题配置」写入自己的 `topics_config.json` 即可。

## License

MIT
