# -*- coding: utf-8 -*-
"""
一格清单 — Windows 桌面小组件
========================================
展开约 390x326，收起为 390x40 横条；置顶可拖动；
目标待办（单次/每日重复、打钩、顺延）+ 灵感手记；
每日提醒（默认 21:00，响铃弹窗，10 分钟后再提醒）；
数据本地保存，系统托盘常驻，支持开机自启。
"""
import sys
import os
import json
import uuid
import ctypes
import time
from pathlib import Path
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QTimer, QPoint, QSize, QRect, QByteArray, QMimeData, QEvent, QUrl
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QAction, QPen, QDrag
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QCheckBox, QScrollArea, QStackedWidget,
    QComboBox, QSystemTrayIcon, QMenu, QSizePolicy, QGraphicsDropShadowEffect,
    QProgressBar, QInputDialog
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

APP_NAME = "一格清单"
VERSION = "1.1.0"
# 每日 AI 选题（可选）：数据源由用户自己配置，默认不联网、不读取任何个人路径。
# 配置方式：在 %APPDATA%/DailyGrid/topics_config.json 写入：
#   {"local_js": "你的本地 daily-topics.js 路径",
#    "entry_url": "入口页地址（会先访问以取得会话 Cookie）",
#    "js_url": "选题 JS 地址"}
TOPICS_CONFIG = Path(os.environ.get("APPDATA", str(Path.home()))) / "DailyGrid" / "topics_config.json"


def _topics_setting(key, default=""):
    try:
        if TOPICS_CONFIG.exists():
            raw = json.loads(TOPICS_CONFIG.read_text(encoding="utf-8"))
            v = raw.get(key, default)
            return v if isinstance(v, str) else default
    except Exception:
        pass
    return default


LOCAL_TOPICS_JS = _topics_setting("local_js", "")
TOPICS_ENTRY_URL = _topics_setting("entry_url", "")
TOPICS_JS_URL = _topics_setting("js_url", "")
CARD_W, CARD_H, MINI_H = 390, 326, 40
PAD = 10
WIN_W, WIN_H, WIN_MIN_H = CARD_W + PAD * 2, CARD_H + PAD * 2, MINI_H + PAD * 2
SQUARE_SIZE = 46

DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "DailyGrid"
DATA_FILE = DATA_DIR / "data.json"

GREEN = "#2f6b4f"
DEEP = "#1d4a36"
SOFT = "#e4efe8"
INK = "#1c2a22"
INK2 = "#44564b"
MUTED = "#7b8d82"
LINE = "#e7ece7"
PAGE = "#f7f9f6"
AMBER = "#c9953b"
CORAL = "#d97456"
BLUE = "#5b84a8"
CARD = "#ffffff"
HOVER = "#eef2ee"
DANGER_BG = "#fbece7"
CHECK_BORDER = "#c9d5cc"

# 候选皮肤：切换时整体更新上面的颜色变量，再重建界面
THEMES = {
    "松绿": dict(GREEN="#2f6b4f", DEEP="#1d4a36", SOFT="#e4efe8", INK="#1c2a22",
               INK2="#44564b", MUTED="#7b8d82", LINE="#e7ece7", PAGE="#f7f9f6",
               AMBER="#c9953b", CORAL="#d97456", BLUE="#5b84a8", CARD="#ffffff",
               HOVER="#eef2ee", DANGER_BG="#fbece7", CHECK_BORDER="#c9d5cc"),
    "夜幕": dict(GREEN="#4f8fb0", DEEP="#1b2a38", SOFT="#263b4b", INK="#e9f1f6",
               INK2="#b9cbd6", MUTED="#8299a8", LINE="#32485a", PAGE="#1b2935",
               AMBER="#d2a657", CORAL="#e08a6d", BLUE="#6fa8c4", CARD="#233442",
               HOVER="#2d4353", DANGER_BG="#49332f", CHECK_BORDER="#4a6070"),
    "暖杏": dict(GREEN="#b4703c", DEEP="#7a4526", SOFT="#f6e9dc", INK="#3a2a20",
               INK2="#6b5040", MUTED="#9b8574", LINE="#ecdfd2", PAGE="#fdf7f0",
               AMBER="#c08a45", CORAL="#c96b4c", BLUE="#6d8ba0", CARD="#fffaf5",
               HOVER="#f4ebe1", DANGER_BG="#f9e3db", CHECK_BORDER="#dfcdbb"),
    "雾蓝": dict(GREEN="#4b6f94", DEEP="#2b4a68", SOFT="#e5eef5", INK="#1f3142",
               INK2="#476078", MUTED="#7c92a5", LINE="#dfe9f1", PAGE="#f4f8fb",
               AMBER="#bd9047", CORAL="#c97461", BLUE="#5b84a8", CARD="#ffffff",
               HOVER="#edf3f8", DANGER_BG="#faeae5", CHECK_BORDER="#c8d7e4"),
}


def apply_theme_vars(name):
    """把主题颜色写回模块级变量，供所有 f-string QSS 读取。"""
    globals().update(THEMES.get(name, THEMES["松绿"]))


# ---------------------------------------------------------------- 数据层
def default_data():
    return {
        "app_name": APP_NAME,
        "theme": "松绿",
        "goals": [
            {"id": "g1", "name": "总目标 1", "todos": [], "folded_todos": False},
            {"id": "g2", "name": "总目标 2", "todos": [], "folded_todos": False},
            {"id": "g3", "name": "总目标 3", "todos": [], "folded_todos": False},
        ],
        "notes": [],
        "settings": {
            "remind_time": "21:00",
            "autostart": False,
            "last_remind": "",
            "snooze_until": "",
        },
    }


def load_data():
    d = default_data()
    if DATA_FILE.exists():
        try:
            raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            if isinstance(raw.get("goals"), list) and raw["goals"]:
                # 目标数量不再固定为 3，允许动态新增
                d["goals"] = [g for g in raw["goals"]
                              if isinstance(g, dict) and isinstance(g.get("name"), str)
                              and isinstance(g.get("todos", []), list)]
            if isinstance(raw.get("notes"), list):
                d["notes"] = raw["notes"]
            if isinstance(raw.get("settings"), dict):
                d["settings"].update(raw["settings"])
            if isinstance(raw.get("app_name"), str) and raw["app_name"].strip():
                d["app_name"] = raw["app_name"].strip()
            if raw.get("theme") in THEMES:
                d["theme"] = raw["theme"]
        except Exception:
            pass
    return d


def save_data(d):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def parse_topics_js(text):
    """把 daily-topics.js 里的 window.WB_DAILY_TOPICS 解析成 dict。"""
    try:
        s = str(text)
        a, b = s.find("{"), s.rfind("}")
        if a < 0 or b <= a:
            return None
        obj = json.loads(s[a:b + 1])
        return obj if isinstance(obj, dict) and isinstance(obj.get("items"), list) else None
    except Exception:
        return None


def load_topics_cache():
    p = DATA_DIR / "daily_topics.json"
    try:
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            return obj if isinstance(obj, dict) and isinstance(obj.get("items"), list) else None
    except Exception:
        pass
    return None


def save_topics_cache(obj):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        (DATA_DIR / "daily_topics.json").write_text(
            json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def topic_text(it):
    return (f"【{it.get('platform', 'AI')}｜每日AI选题】{it.get('title', '')}\n\n"
            f"为什么：{it.get('why', '')}\n\n怎么做：{it.get('how', '')}\n\n"
            f"热度：{it.get('heat', '')} · 工具：{it.get('tools', '')} · "
            f"难度：{it.get('difficulty', '低')}\n依据：{it.get('source', '')}")


def todo_visible(t, today):
    if t.get("repeat"):
        return True
    return t.get("created") == today or today not in t.get("done_dates", [])


def todo_done(t, today):
    return today in t.get("done_dates", [])


def overdue_days(t, today):
    if t.get("repeat"):
        return 0
    try:
        a = datetime.strptime(t.get("created", today), "%Y-%m-%d")
        b = datetime.strptime(today, "%Y-%m-%d")
        return max(0, (b - a).days)
    except Exception:
        return 0


# ---------------------------------------------------------------- 递归待办树
def node_children(node):
    """节点的子待办列表（任意层级同构）。"""
    return node.get("subs", []) or []


def node_stats(node, today):
    """递归统计节点下所有叶子待办的 (完成数, 总数)。有子项时按子项算。"""
    kids = node_children(node)
    if kids:
        done = total = 0
        for k in kids:
            kd, kt = node_stats(k, today)
            done += kd
            total += kt
        return done, total
    return (1 if today in node.get("done_dates", []) else 0), 1


def node_done(node, today):
    done, total = node_stats(node, today)
    return total > 0 and done == total


def node_at(todos, path):
    """按索引路径 [顶层, 子层, ...] 定位节点。"""
    node = todos[path[0]]
    for idx in path[1:]:
        node = node_children(node)[idx]
    return node


def parent_list(todos, path):
    """返回包含 path 所指节点的那个列表。"""
    lst = todos
    for idx in path[:-1]:
        lst = node_children(lst[idx])
    return lst


def walk_nodes(goals):
    """遍历所有目标下任意层级的待办，产出 (目标索引, 路径, 节点)。"""
    for gi, g in enumerate(goals):
        stack = [(t, [ti]) for ti, t in enumerate(g.get("todos", []))]
        while stack:
            node, path = stack.pop()
            yield gi, path, node
            for ci, child in enumerate(node_children(node)):
                stack.append((child, path + [ci]))


# ---------------------------------------------------------------- 计时
def timer_elapsed(state, now=None):
    """累计已计秒数：暂停期间不计，运行中按启动时间累加。"""
    if not state:
        return 0.0
    base = float(state.get("elapsed", 0) or 0)
    if state.get("running") and state.get("started_at"):
        base += max(0.0, (now or time.time()) - float(state["started_at"]))
    return base


def timer_text(state, now=None):
    """行内显示文案：正计时 MM:SS / 倒计时剩 MM:SS。"""
    if not state:
        return ""
    def fmt(sec):
        sec = int(max(0, sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    mode = state.get("mode", "stopwatch")
    elapsed = timer_elapsed(state, now)
    if mode == "countdown":
        left = max(0.0, float(state.get("duration", 0) or 0) - elapsed)
        text = "时间到" if state.get("fired") else "剩 " + fmt(left)
    else:
        text = fmt(elapsed)
    if not state.get("running") and not state.get("fired") and elapsed > 0:
        text = "⏸ " + text
    return text


# ---------------------------------------------------------------- 图标
def svg_icon(svg, size=16):
    r = QSvgRenderer(svg.encode("utf-8"))
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    r.render(p)
    p.end()
    return QIcon(pix)


def make_logo(color="#ffffff", size=18):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
    <g fill="none" stroke="{color}" stroke-width="2">
    <rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/>
    <rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/>
    </g></svg>'''
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    r = QSvgRenderer(svg.encode("utf-8"))
    p = QPainter(pix)
    r.render(p)
    p.end()
    return pix


# ---------------------------------------------------------------- 拖拽排序
DRAG_MIME = "application/x-dailygrid-item"


def make_drag_payload(kind, gi, path=None):
    """kind: 'goal' 目标卡片 / 'todo' 待办行；path 为待办的索引路径。"""
    return json.dumps({"kind": kind, "gi": gi, "path": path or []})


class DragHandle(QPushButton):
    """六点拖拽手柄：按住上下拖动触发 QDrag，携带来源信息。"""
    def __init__(self, payload, host, size=13):
        super().__init__()
        self.payload = payload
        self.host = host
        self.setIcon(svg_icon(ICON_GRIP.format(c="#9aa89f"), size))
        self.setIconSize(QSize(size, size))
        self.setFixedSize(16, 22)
        self.setCursor(Qt.SizeVerCursor)
        self.setToolTip("拖动调整顺序")
        self.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:4px;}"
            f"QPushButton:hover{{background:{HOVER};}}"
        )
        self._start = None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start = e.globalPosition().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._start is not None and e.buttons() & Qt.LeftButton:
            pos = e.globalPosition().toPoint()
            if (pos - self._start).manhattanLength() >= 6:
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData(DRAG_MIME, QByteArray(self.payload.encode("utf-8")))
                drag.setMimeData(mime)
                drag.setPixmap(self.grab())
                drag.setHotSpot(QPoint(8, 11))
                drag.exec(Qt.MoveAction)
                self._start = None
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._start = None
        super().mouseReleaseEvent(e)


class DropAreaMixin:
    """放置目标：接受同源拖拽，按鼠标在 widget 上半/下半决定插到前面/后面。"""
    def _init_drop(self, payload, host, kind, gi, path=None):
        self._payload = payload
        self._host = host
        self._kind = kind
        self._gi = gi
        self._path = path or []
        self.setAcceptDrops(True)
        self._drop_edge = None  # -1 插到前面, 1 插到后面

    def _src_ok(self, e):
        if not e.mimeData().hasFormat(DRAG_MIME):
            return None
        try:
            src = json.loads(bytes(e.mimeData().data(DRAG_MIME)).decode("utf-8"))
        except Exception:
            return None
        if src.get("kind") != self._kind:
            return None
        if self._kind == "todo" and src.get("gi") != self._gi:
            return None
        return src

    def dragEnterEvent(self, e):
        if self._src_ok(e) is not None:
            e.acceptProposedAction()
            return
        e.ignore()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(DRAG_MIME):
            self._drop_edge = -1 if e.position().y() < self.height() / 2 else 1
            self.update()
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._drop_edge = None
        self.update()

    def dropEvent(self, e):
        self._drop_edge = None
        self.update()
        src = self._src_ok(e)
        if src is not None:
            edge = -1 if e.position().y() < self.height() / 2 else 1
            self._host.apply_drop(src, self._kind, self._gi, self._path, edge)
            e.acceptProposedAction()
            return
        e.ignore()

    def paintEvent(self, e):
        super().paintEvent(e)
        edge = getattr(self, "_drop_edge", None)
        if edge is not None:
            p = QPainter(self)
            p.setPen(QPen(QColor(GREEN), 2))
            y = 1 if edge < 0 else self.height() - 2
            p.drawLine(QPoint(4, y), QPoint(self.width() - 4, y))
            p.end()


class GoalCard(DropAreaMixin, QFrame):
    """可作为放置目标的目标卡片。"""


class TodoRowWidget(DropAreaMixin, QWidget):
    """可作为放置目标的待办行。"""


ICON_BELL = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></g></svg>'''

ICON_GRIP = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="{c}"><circle cx="9" cy="5" r="1.5"/><circle cx="15" cy="5" r="1.5"/>
<circle cx="9" cy="12" r="1.5"/><circle cx="15" cy="12" r="1.5"/>
<circle cx="9" cy="19" r="1.5"/><circle cx="15" cy="19" r="1.5"/></g></svg>'''

ICON_DOWN = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<path d="M6 9l6 6 6-6" fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'''

ICON_UP = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<path d="M6 15l6-6 6 6" fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'''

ICON_CLOSE = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<path d="M6 6l12 12M18 6L6 18" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/></svg>'''

ICON_PLUS = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<path d="M12 5v14M5 12h14" fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round"/></svg>'''

ICON_EDIT = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></g></svg>'''

ICON_TRASH = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6"/></g></svg>'''

ICON_CHECK = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<path d="M5 12l5 5 9-10" fill="none" stroke="{c}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'''

ICON_SUB = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
<path d="M4 6h16M8 12h12M12 18h8"/></g></svg>'''

ICON_PLAY = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<path d="M8 4.8v14.4L19 12z" fill="{c}"/></svg>'''

ICON_PAUSE = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="{c}"><rect x="6.5" y="5" width="4" height="14" rx="1.2"/>
<rect x="13.5" y="5" width="4" height="14" rx="1.2"/></g></svg>'''

ICON_TIMER = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M9 2h6"/></g></svg>'''

ICON_NOTE = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
<path d="M5 3h10l4 4v14H5z"/><path d="M15 3v4h4"/><path d="M8 11h8M8 15h8M8 18h5"/></g></svg>'''


def make_check_png():
    """生成白色对勾图片，供 QSS 勾选框使用。"""
    path = DATA_DIR / "check.png"
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            pix = QPixmap(16, 16)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#ffffff"), 2.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(4, 8, 7, 11)
            p.drawLine(7, 11, 12, 5)
            p.end()
            pix.save(str(path))
    except Exception:
        pass
    return path


def tray_icon():
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(GREEN))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 16, 16)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#ffffff"), 3))
    for x, y in ((14, 14), (34, 14), (14, 34), (34, 34)):
        p.drawRoundedRect(x, y, 16, 16, 4, 4)
    p.end()
    return QIcon(pix)


# ---------------------------------------------------------------- 待办计时按钮
class TimerButton(QPushButton):
    """左键开始/暂停计时，右键设置倒计时或重置。"""
    def __init__(self, host, gi, path):
        super().__init__()
        self.host = host
        self.gi = gi
        self.path = list(path)
        self.setFixedSize(20, 22)
        self.setIcon(svg_icon(ICON_TIMER.format(c="#8fa396"), 13))
        self.setIconSize(QSize(13, 13))
        self.setToolTip("左键：开始/暂停计时\n右键：设置倒计时、重置")
        self.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:5px;}"
            f"QPushButton:hover{{background:{HOVER};}}"
        )
        self.clicked.connect(lambda checked=False: self.host.toggle_timer(self.gi, self.path))

    def contextMenuEvent(self, e):
        self.host.show_timer_menu(self.gi, self.path, e.globalPos())


# ---------------------------------------------------------------- 可双击改名的输入
class EditableName(QLineEdit):
    def __init__(self, text, on_commit, parent=None):
        super().__init__(text, parent)
        self.on_commit = on_commit
        self.setReadOnly(True)
        self.setFrame(False)
        self.setStyleSheet(
            f"QLineEdit{{background:transparent;border:none;color:{INK};"
            f"font-size:12px;font-weight:700;padding:2px 3px;}}"
            f"QLineEdit:focus{{background:{CARD};border:1px solid {GREEN};border-radius:5px;}}"
        )

    def mouseDoubleClickEvent(self, e):
        self.setReadOnly(False)
        self.setFocus()
        self.selectAll()

    def focusOutEvent(self, e):
        if not self.isReadOnly():
            self.setReadOnly(True)
            v = self.text().strip()
            if v:
                self.on_commit(v)
            else:
                self.setText("总目标")
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.setReadOnly(True)
            v = self.text().strip()
            if v:
                self.on_commit(v)
            self.clearFocus()
        else:
            super().keyPressEvent(e)


# ---------------------------------------------------------------- 标题栏双击改名
class TitleName(QLineEdit):
    def __init__(self, text, host):
        super().__init__(text, host)
        self.host = host
        self.setReadOnly(True)
        self.setFrame(False)
        self.setToolTip("双击改名")
        self.setStyleSheet(f"""
            QLineEdit{{background:transparent;border:none;color:#fff;
            font-size:14px;font-weight:700;letter-spacing:1px;padding:2px 3px;}}
            QLineEdit:focus{{background:{CARD};border:1px solid {DEEP};border-radius:5px;color:{INK};}}
        """)
        self.adjust_width()

    def adjust_width(self):
        self.setFixedWidth(min(150, max(68, len(self.text()) * 15 + 16)))

    def mouseDoubleClickEvent(self, e):
        self.setReadOnly(False)
        self.setFocus()
        self.selectAll()

    def focusOutEvent(self, e):
        if not self.isReadOnly():
            self.setReadOnly(True)
            v = self.text().strip()
            if v:
                self.host.rename_app(v)
            else:
                self.setText(self.host.app_name)
        self.adjust_width()
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.setReadOnly(True)
            v = self.text().strip()
            if v:
                self.host.rename_app(v)
            self.clearFocus()
        elif e.key() == Qt.Key_Escape:
            self.setReadOnly(True)
            self.setText(self.host.app_name)
            self.clearFocus()
        else:
            super().keyPressEvent(e)


# ---------------------------------------------------------------- 提醒弹窗
class ReminderDialog(QWidget):
    def __init__(self, parent, items, on_snooze):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(360, 300)
        self.on_snooze = on_snooze

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        card = QFrame()
        card.setObjectName("rcard")
        card.setStyleSheet(f"""
            QFrame#rcard{{background:{CARD};border-radius:16px;border:1px solid {LINE};}}
            QLabel{{color:{INK};}}
        """)
        sh = QGraphicsDropShadowEffect()
        sh.setBlurRadius(20)
        sh.setOffset(0, 4)
        sh.setColor(QColor(20, 45, 30, 55))
        card.setGraphicsEffect(sh)
        root.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(8)

        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(make_logo(GREEN, 20))
        head.addWidget(icon)
        t = QLabel("今天还有未完成的事")
        t.setStyleSheet(f"font-size:15px;font-weight:700;color:{INK};")
        head.addWidget(t)
        head.addStretch()
        lay.addLayout(head)

        sub = QLabel(f"共 {len(items)} 件还没打钩，把它做掉吧")
        sub.setStyleSheet(f"font-size:12px;color:{MUTED};")
        lay.addWidget(sub)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;}")
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 4, 0, 4)
        il.setSpacing(6)
        for goal, text in items[:12]:
            row = QLabel(f"•  {goal} · {text}")
            row.setStyleSheet(f"font-size:12px;color:{INK2};padding:4px 6px;background:{PAGE};border-radius:6px;")
            row.setWordWrap(True)
            il.addWidget(row)
        il.addStretch()
        scroll.setWidget(inner)
        scroll.setMaximumHeight(150)
        lay.addWidget(scroll)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        later = QPushButton("10 分钟后提醒")
        later.setStyleSheet(f"""
            QPushButton{{background:{PAGE};border:1px solid {LINE};border-radius:10px;
            padding:9px 12px;color:{INK2};font-size:12px;font-weight:600;}}
            QPushButton:hover{{background:{SOFT};}}
        """)
        later.clicked.connect(self.snooze)
        ok = QPushButton("知道了")
        ok.setStyleSheet(f"""
            QPushButton{{background:{GREEN};border:none;border-radius:10px;
            padding:9px 18px;color:white;font-size:12px;font-weight:700;}}
            QPushButton:hover{{background:{DEEP};}}
        """)
        ok.clicked.connect(self.close)
        btns.addWidget(later)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def snooze(self):
        self.on_snooze()
        self.close()


# ---------------------------------------------------------------- 计时结束提醒
class TimerAlertDialog(QWidget):
    def __init__(self, parent, text, detail, on_show_todo=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(330, 158)
        self.on_show_todo = on_show_todo

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        card = QFrame()
        card.setObjectName("tcard")
        card.setStyleSheet(f"QFrame#tcard{{background:{CARD};border-radius:15px;border:1px solid {LINE};}}")
        sh = QGraphicsDropShadowEffect()
        sh.setBlurRadius(22)
        sh.setOffset(0, 4)
        sh.setColor(QColor(20, 45, 30, 70))
        card.setGraphicsEffect(sh)
        root.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 13)
        lay.setSpacing(7)
        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(svg_icon(ICON_TIMER.format(c=GREEN), 18).pixmap(18, 18))
        head.addWidget(icon)
        title = QLabel("计时结束")
        title.setStyleSheet(f"font-size:14px;font-weight:700;color:{INK};")
        head.addWidget(title)
        head.addStretch()
        lay.addLayout(head)

        body = QLabel(text)
        body.setWordWrap(True)
        body.setStyleSheet(f"font-size:12px;color:{INK2};font-weight:600;")
        lay.addWidget(body)
        sub = QLabel(detail)
        sub.setStyleSheet(f"font-size:11px;color:{MUTED};")
        lay.addWidget(sub)
        lay.addStretch()

        btns = QHBoxLayout()
        btns.setSpacing(8)
        show = QPushButton("看看待办")
        show.setStyleSheet(f"""
            QPushButton{{background:{PAGE};border:1px solid {LINE};border-radius:9px;
            padding:7px 12px;color:{INK2};font-size:11px;font-weight:600;}}
            QPushButton:hover{{background:{SOFT};}}
        """)
        show.clicked.connect(self.show_todo)
        ok = QPushButton("知道了")
        ok.setStyleSheet(f"""
            QPushButton{{background:{GREEN};border:none;border-radius:9px;
            padding:7px 14px;color:white;font-size:11px;font-weight:700;}}
            QPushButton:hover{{background:{DEEP};}}
        """)
        ok.clicked.connect(self.close)
        btns.addStretch()
        btns.addWidget(show)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def show_todo(self):
        if self.on_show_todo:
            self.on_show_todo()
        self.close()


# ---------------------------------------------------------------- 设置弹窗
class SettingsDialog(QWidget):
    def __init__(self, parent, settings, on_save, is_frozen, theme="松绿", on_theme=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(330, 312)
        self.settings = settings
        self.on_save = on_save
        self.on_theme = on_theme
        self.is_frozen = is_frozen

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        card = QFrame()
        card.setObjectName("scard")
        card.setStyleSheet(f"QFrame#scard{{background:{CARD};border-radius:16px;border:1px solid {LINE};}}")
        sh = QGraphicsDropShadowEffect()
        sh.setBlurRadius(20)
        sh.setOffset(0, 4)
        sh.setColor(QColor(20, 45, 30, 55))
        card.setGraphicsEffect(sh)
        root.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        title = QLabel("提醒与启动")
        title.setStyleSheet(f"font-size:15px;font-weight:700;color:{INK};")
        lay.addWidget(title)
        ver = QLabel(f"一格清单 v{VERSION}")
        ver.setStyleSheet(f"font-size:10px;color:{MUTED};margin-top:-8px;")
        lay.addWidget(ver)

        row1 = QHBoxLayout()
        lb = QLabel("每日检查时间")
        lb.setStyleSheet(f"font-size:12px;color:{INK2};")
        self.time_edit = QLineEdit(settings.get("remind_time", "21:00"))
        self.time_edit.setMaxLength(5)
        self.time_edit.setStyleSheet(f"""
            QLineEdit{{border:1px solid {LINE};border-radius:8px;padding:7px 10px;
            font-size:12px;color:{INK};background:{PAGE};}}
        """)
        row1.addWidget(lb)
        row1.addStretch()
        row1.addWidget(self.time_edit)
        lay.addLayout(row1)

        hint = QLabel("到点检查当天勾选，有未完成就响铃弹窗")
        hint.setStyleSheet(f"font-size:11px;color:{MUTED};")
        lay.addWidget(hint)

        row_theme = QHBoxLayout()
        lb_theme = QLabel("皮肤")
        lb_theme.setStyleSheet(f"font-size:12px;color:{INK2};")
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES.keys()))
        self.theme_combo.setCurrentText(theme if theme in THEMES else "松绿")
        self.theme_combo.setFixedWidth(120)
        self.theme_combo.setStyleSheet(f"""
            QComboBox{{background:{CARD};border:1px solid {LINE};border-radius:8px;
            padding:5px 9px;font-size:12px;color:{INK};}}
            QComboBox QAbstractItemView{{background:{CARD};color:{INK};
            border:1px solid {LINE};selection-background-color:{SOFT};}}
        """)
        self.theme_combo.currentTextChanged.connect(
            lambda t: self.on_theme(t) if self.on_theme else None
        )
        row_theme.addWidget(lb_theme)
        row_theme.addStretch()
        row_theme.addWidget(self.theme_combo)
        lay.addLayout(row_theme)

        self.auto = QCheckBox("登录 Windows 时自动启动")
        self.auto.setChecked(bool(settings.get("autostart")))
        self.auto.setStyleSheet(f"QCheckBox{{font-size:12px;color:{INK2};spacing:8px;}}")
        lay.addWidget(self.auto)

        if not is_frozen:
            tip = QLabel("提示：打包成 exe 后此开关才会写入自启项")
            tip.setStyleSheet(f"font-size:10px;color:{CORAL};")
            lay.addWidget(tip)

        lay.addStretch()
        btns = QHBoxLayout()
        cancel = QPushButton("取消")
        cancel.setStyleSheet(f"""
            QPushButton{{background:{PAGE};border:1px solid {LINE};border-radius:9px;
            padding:8px 16px;color:{INK2};font-size:12px;}}
        """)
        cancel.clicked.connect(self.close)
        save = QPushButton("保存")
        save.setStyleSheet(f"""
            QPushButton{{background:{GREEN};border:none;border-radius:9px;
            padding:8px 18px;color:white;font-size:12px;font-weight:700;}}
        """)
        save.clicked.connect(self.do_save)
        btns.addStretch()
        btns.addWidget(cancel)
        btns.addWidget(save)
        lay.addLayout(btns)

    def do_save(self):
        v = self.time_edit.text().strip()
        try:
            h, m = v.split(":")
            if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59):
                raise ValueError
        except Exception:
            self.time_edit.setText(self.settings.get("remind_time", "21:00"))
            return
        self.settings["remind_time"] = v
        self.settings["autostart"] = self.auto.isChecked()
        set_autostart(self.settings["autostart"])
        if self.on_theme:
            self.on_theme(self.theme_combo.currentText())
        self.on_save()
        self.close()


def set_autostart(enable):
    """写/删 HKCU Run 项。打包后exe路径，源码调试时用 pythonw + 脚本。"""
    if os.name != "nt":
        return
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_WRITE
        )
        if enable:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}"'
            else:
                pyw = sys.executable.replace("python.exe", "pythonw.exe")
                cmd = f'"{pyw}" "{os.path.abspath(__file__)}"'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception:
        pass


def ring():
    if os.name != "nt":
        return
    try:
        import winsound
        for f in (880, 1100, 880):
            winsound.Beep(f, 160)
    except Exception:
        try:
            ctypes.windll.user32.MessageBeep(0)
        except Exception:
            pass


# ---------------------------------------------------------------- 主窗口
class DailyGridWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.data = load_data()
        self.app_name = self.data.get("app_name") or APP_NAME
        apply_theme_vars(self.data.get("theme") or "松绿")
        self.check_img = make_check_png()
        self.collapsed = False
        self.square_mode = False
        self._square_prev_collapsed = False
        self._square_prev_size = QSize(WIN_W, WIN_H)
        self.current_view = "todo"
        self._new_goal_pending = False   # ＋ 新建目标：下拉末尾占位项等待改名回车
        self._new_goal_edited = False
        self._drag_pos = None
        self._reminder = None
        self._settings_dialog = None
        self.timer_views = {}       # (gi, 路径元组) -> (时间标签, 按钮)
        self._timer_alerts = []     # 防止提醒弹窗被回收
        self.daily_topics = None    # 每日 AI 选题数据
        self.net = QNetworkAccessManager(self)
        self.net.finished.connect(self.on_network_reply)
        self._net_step = None

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(self.app_name)
        self.setMinimumSize(300, WIN_MIN_H)
        self.resize(WIN_W, WIN_H)
        self.setMouseTracking(True)
        QApplication.instance().installEventFilter(self)
        self._resize_edge = None
        self._resize_geo = None
        self._resize_pos = None
        self.expanded_size = QSize(WIN_W, WIN_H)

        self.build_ui()
        self.render_all()
        self.place_top_right()
        self.build_tray()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_tick)
        self.timer.start(10000)
        self.second_timer = QTimer(self)
        self.second_timer.timeout.connect(self.on_second_tick)
        self.second_timer.start(1000)
        self._last_date = today_str()
        QTimer.singleShot(600, self.load_daily_topics)
        QTimer.singleShot(3000, self.check_remind)

    def on_second_tick(self):
        """每秒刷新待办计时显示，并处理倒计时到点。"""
        now = time.time()
        changed = False
        for gi, path, node in walk_nodes(self.data["goals"]):
            state = node.get("timer")
            key = (gi, tuple(path))
            if state and state.get("running"):
                elapsed = timer_elapsed(state, now)
                if state.get("mode") == "countdown" and elapsed >= float(state.get("duration", 0) or 0):
                    state["elapsed"] = float(state.get("duration", 0) or 0)
                    state["running"] = False
                    state["started_at"] = None
                    state["fired"] = True
                    changed = True
                    self.notify_timer_done(node.get("text", "待办"), state["elapsed"])
            self.refresh_timer_view(key, state, now)
        if changed:
            save_data(self.data)

    def on_tick(self):
        """每 10 秒检查：跨天则刷新日期与待办顺延，同时做提醒检查。"""
        today = today_str()
        if today != self._last_date:
            self._last_date = today
            self.render_all()
            self.load_daily_topics()
        self.check_remind()

    # ---------- 构建界面 ----------
    def build_ui(self):
        root = self.layout()
        if root is None:
            root = QVBoxLayout(self)
        else:
            while root.count():
                item = root.takeAt(0)
                old = item.widget()
                if old:
                    old.setParent(None)
                    old.deleteLater()
        root.setContentsMargins(PAD, PAD, PAD, PAD)
        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setStyleSheet(f"""
            QFrame#card{{background:{PAGE};border-radius:16px;border:1px solid {LINE};}}
        """)
        sh = QGraphicsDropShadowEffect()
        sh.setBlurRadius(24)
        sh.setOffset(0, 6)
        sh.setColor(QColor(20, 45, 30, 60))
        self.card.setGraphicsEffect(sh)
        root.addWidget(self.card)

        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        self.title_bar = self.build_title()
        cl.addWidget(self.title_bar)
        self.square_widget = self.build_square_widget()
        cl.addWidget(self.square_widget)
        self.tabs_widget = self.build_tabs()
        cl.addWidget(self.tabs_widget)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.build_todo_page())
        self.stack.addWidget(self.build_note_page())
        cl.addWidget(self.stack)

    def build_title(self):
        bar = QWidget()
        bar.setFixedHeight(MINI_H)
        bar.setStyleSheet(f"""
            QWidget{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {DEEP}, stop:1 {GREEN});border-radius:15px 15px 0 0;}}
        """)
        h = QHBoxLayout(bar)
        h.setContentsMargins(12, 0, 9, 0)
        h.setSpacing(7)

        self.logo_btn = QPushButton()
        self.logo_btn.setIcon(QIcon(make_logo("#ffffff", 16)))
        self.logo_btn.setIconSize(QSize(16, 16))
        self.logo_btn.setFixedSize(24, 24)
        self.logo_btn.setToolTip("缩成小方块（再点方块还原）")
        self.logo_btn.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:8px;}"
            "QPushButton:hover{background:rgba(255,255,255,.18);}")
        self.logo_btn.clicked.connect(self.toggle_square)
        h.addWidget(self.logo_btn)

        self.title_edit = TitleName(self.app_name, self)
        h.addWidget(self.title_edit)

        self.date_label = QLabel()
        self.date_label.setStyleSheet("color:rgba(255,255,255,.78);font-size:11px;margin-left:4px;")
        self.refresh_date()
        h.addWidget(self.date_label)

        h.addStretch()

        bell = QPushButton()
        bell.setIcon(svg_icon(ICON_BELL.format(c="#ffffff"), 16))
        bell.setIconSize(QSize(16, 16))
        bell.setToolTip("提醒设置")
        bell.setFixedSize(28, 28)
        bell.setStyleSheet("QPushButton{background:transparent;border:none;border-radius:8px;}"
                           "QPushButton:hover{background:rgba(255,255,255,.18);}")
        bell.clicked.connect(self.open_settings)
        h.addWidget(bell)

        self.collapse_btn = QPushButton()
        self.collapse_btn.setIcon(svg_icon(ICON_UP.format(c="#ffffff"), 16))
        self.collapse_btn.setIconSize(QSize(16, 16))
        self.collapse_btn.setToolTip("收起 / 展开")
        self.collapse_btn.setFixedSize(28, 28)
        self.collapse_btn.setStyleSheet("QPushButton{background:transparent;border:none;border-radius:8px;}"
                                        "QPushButton:hover{background:rgba(255,255,255,.18);}")
        self.collapse_btn.clicked.connect(self.toggle_collapse)
        h.addWidget(self.collapse_btn)

        close = QPushButton()
        close.setIcon(svg_icon(ICON_CLOSE.format(c="#ffffff"), 15))
        close.setIconSize(QSize(15, 15))
        close.setToolTip("隐藏到托盘（仍会提醒）")
        close.setFixedSize(28, 28)
        close.setStyleSheet("QPushButton{background:transparent;border:none;border-radius:8px;}"
                            "QPushButton:hover{background:rgba(255,255,255,.18);}")
        close.clicked.connect(self.hide_to_tray)
        h.addWidget(close)
        return bar

    def build_square_widget(self):
        """只显示一个四格按钮的小窗形态，点击还原为完整窗口。"""
        w = QWidget()
        w.setObjectName("squareHost")
        w.setStyleSheet(f"""
            QWidget#squareHost{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {DEEP}, stop:1 {GREEN});border-radius:12px;}}
        """)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setAlignment(Qt.AlignCenter)
        btn = QPushButton()
        btn.setIcon(QIcon(make_logo("#ffffff", 22)))
        btn.setIconSize(QSize(22, 22))
        btn.setFixedSize(38, 38)
        btn.setToolTip("还原窗口")
        btn.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:10px;}"
            "QPushButton:hover{background:rgba(255,255,255,.18);}")
        btn.clicked.connect(self.toggle_square)
        h.addWidget(btn)
        self.square_restore_btn = btn
        w.hide()
        return w

    def build_tabs(self):
        w = QWidget()
        w.setFixedHeight(36)
        h = QHBoxLayout(w)
        h.setContentsMargins(12, 0, 12, 0)
        h.setSpacing(6)
        self.tab_btns = {}
        for key, text in (("todo", "目标待办"), ("note", "灵感手记")):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setFixedHeight(28)
            b.clicked.connect(lambda checked=False, k=key: self.switch_view(k))
            h.addWidget(b)
            self.tab_btns[key] = b
        h.addStretch()

        # 进度栏：今日完成进度
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedSize(78, 6)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet(f"""
            QProgressBar{{background:#e8eee9;border:none;border-radius:3px;}}
            QProgressBar::chunk{{background:{GREEN};border-radius:3px;}}
        """)
        h.addWidget(self.progress_bar)
        self.progress_text = QLabel("0/0")
        self.progress_text.setStyleSheet(f"font-size:10.5px;color:{MUTED};font-weight:600;min-width:34px;")
        h.addWidget(self.progress_text)
        self.update_progress()
        self.update_tab_style()
        return w

    def update_progress(self):
        """递归统计今日所有叶子待办的完成进度。"""
        today = today_str()
        total = done = 0
        for g in self.data["goals"]:
            for t in g["todos"]:
                if not todo_visible(t, today):
                    continue
                d, n = node_stats(t, today)
                done += d
                total += n
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(done)
        self.progress_text.setText(f"{done}/{total}")

    def update_tab_style(self):
        for key, b in self.tab_btns.items():
            active = key == self.current_view
            b.setChecked(active)
            if active:
                b.setStyleSheet(f"""
                    QPushButton{{background:{SOFT};color:{DEEP};border:none;
                    border-radius:9px;padding:0 14px;font-size:12px;font-weight:700;}}
                """)
            else:
                b.setStyleSheet(f"""
                    QPushButton{{background:transparent;color:{MUTED};border:none;
                    border-radius:9px;padding:0 14px;font-size:12px;font-weight:600;}}
                    QPushButton:hover{{background:{HOVER};}}
                """)

    def switch_view(self, key):
        self.current_view = key
        self.stack.setCurrentIndex(0 if key == "todo" else 1)
        self.update_tab_style()

    def build_todo_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        self.goal_scroll = QScrollArea()
        self.goal_scroll.setWidgetResizable(True)
        self.goal_scroll.setFrameShape(QFrame.NoFrame)
        self.goal_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.goal_scroll.setStyleSheet(f"""
            QScrollArea{{background:transparent;}}
            QScrollBar:vertical{{width:9px;background:transparent;margin:3px 1px;}}
            QScrollBar::handle:vertical{{background:#c3cec5;border-radius:4px;min-height:34px;}}
            QScrollBar::handle:vertical:hover{{background:#a9b9ad;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
        """)
        self.goal_container = QWidget()
        self.goal_container.setStyleSheet("background:transparent;")
        self.goal_layout = QVBoxLayout(self.goal_container)
        self.goal_layout.setContentsMargins(12, 4, 12, 4)
        self.goal_layout.setSpacing(9)
        self.goal_scroll.setWidget(self.goal_container)
        # 滚动条往内收，给窗口右边缘留出专门的缩放区
        scroll_wrap = QWidget()
        sw = QHBoxLayout(scroll_wrap)
        sw.setContentsMargins(0, 0, 6, 0)
        sw.addWidget(self.goal_scroll)
        v.addWidget(scroll_wrap, 1)

        add = QWidget()
        add.setFixedHeight(52)
        ah = QHBoxLayout(add)
        ah.setContentsMargins(12, 3, 12, 7)
        ah.setSpacing(6)
        goal_new_btn = QPushButton("＋")
        goal_new_btn.setToolTip("新建目标：点这里在下拉列表末尾加一条“新目标”，直接改名回车即可")
        goal_new_btn.setFixedSize(28, 30)
        goal_new_btn.setStyleSheet(
            f"QPushButton{{background:{CARD};border:1px solid {GREEN};border-radius:9px;"
            f"font-size:15px;font-weight:bold;color:{GREEN};}}"
            f"QPushButton:hover{{background:{SOFT};}}")
        goal_new_btn.clicked.connect(self.prompt_new_goal)
        self.add_goal = QComboBox()
        self.add_goal.setEditable(True)          # 可直接输入新目标名
        self.add_goal.setInsertPolicy(QComboBox.NoInsert)
        self.add_goal.setMaximumWidth(95)
        self.add_goal.setToolTip("选已有目标；点左侧 ＋ 在列表末尾新增可编辑目标")
        self.sync_goal_combo()
        self.add_goal.setStyleSheet(f"""
            QComboBox{{background:{CARD};border:1px solid {LINE};border-radius:9px;
            padding:6px 8px;font-size:11px;color:{INK2};min-width:76px;}}
            QComboBox QLineEdit{{background:transparent;border:none;
            padding:0 2px;font-size:11px;color:{INK};min-height:18px;}}
            QComboBox QAbstractItemView{{background:{CARD};color:{INK};
            border:1px solid {LINE};border-radius:6px;}}
        """)
        # 下拉列表：最多显示 4 行，超出出现浅灰圆角滚动条
        self.add_goal.setMaxVisibleItems(4)
        gv = self.add_goal.view()
        gv.setMinimumWidth(150)
        gv.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        gv.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        gv.setStyleSheet(f"""
            QScrollBar:vertical{{width:9px;background:transparent;margin:3px 1px;}}
            QScrollBar::handle:vertical{{background:#c3cec5;border-radius:4px;min-height:28px;}}
            QScrollBar::handle:vertical:hover{{background:#a9b9ad;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
        """)
        self.add_goal.lineEdit().returnPressed.connect(self.on_goal_enter)
        self.add_goal.lineEdit().textChanged.connect(self.on_goal_text_changed)
        self.add_goal.installEventFilter(self)              # 回车由 eventFilter 兜底（QComboBox 会吃掉 Return）
        self.add_goal.lineEdit().installEventFilter(self)
        self.add_goal.lineEdit().editingFinished.connect(self.restore_goal_text)
        self.add_type = QComboBox()
        self.add_type.addItems(["单次", "每日重复"])
        self.add_type.setStyleSheet(f"""
            QComboBox{{background:{CARD};border:1px solid {LINE};border-radius:9px;
            padding:6px 6px;font-size:11px;color:{INK2};min-width:64px;}}
        """)
        self.add_input = QLineEdit()
        self.add_input.setPlaceholderText("添加一件要做的事…")
        self.add_input.setStyleSheet(f"""
            QLineEdit{{background:{CARD};border:1px solid {LINE};border-radius:9px;
            padding:7px 10px;font-size:11.5px;color:{INK};}}
            QLineEdit:focus{{border:1px solid {GREEN};}}
        """)
        self.add_input.returnPressed.connect(self.add_todo)
        add_btn = QPushButton()
        add_btn.setIcon(svg_icon(ICON_PLUS.format(c="#ffffff"), 15))
        add_btn.setIconSize(QSize(15, 15))
        add_btn.setFixedSize(34, 30)
        add_btn.setStyleSheet(f"QPushButton{{background:{GREEN};border:none;border-radius:9px;}}"
                              f"QPushButton:hover{{background:{DEEP};}}")
        add_btn.clicked.connect(self.add_todo)
        ah.addWidget(goal_new_btn)
        ah.addWidget(self.add_goal)
        ah.addWidget(self.add_type)
        ah.addWidget(self.add_input, 1)
        ah.addWidget(add_btn)
        v.addWidget(add)
        return page

    def build_note_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        intro = QLabel("随时记一条，自动按日期和时间保存")
        intro.setStyleSheet(f"font-size:11px;color:{MUTED};padding:6px 14px 4px;")
        v.addWidget(intro)

        self.note_scroll = QScrollArea()
        self.note_scroll.setWidgetResizable(True)
        self.note_scroll.setFrameShape(QFrame.NoFrame)
        self.note_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.note_scroll.setStyleSheet(f"""
            QScrollArea{{background:transparent;}}
            QScrollBar:vertical{{width:9px;background:transparent;margin:3px 1px;}}
            QScrollBar::handle:vertical{{background:#c3cec5;border-radius:4px;min-height:34px;}}
            QScrollBar::handle:vertical:hover{{background:#a9b9ad;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
        """)
        self.note_container = QWidget()
        outer = QVBoxLayout(self.note_container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        # 每日 AI 选题（联网 / 本地自动化数据），放在灵感区最上方
        self.daily_section = QFrame()
        self.daily_section.setStyleSheet(
            f"QFrame{{background:{CARD};border:1px solid {LINE};border-radius:11px;}}")
        ds = QVBoxLayout(self.daily_section)
        ds.setContentsMargins(10, 8, 10, 8)
        ds.setSpacing(5)
        dh = QHBoxLayout()
        dtitle = QLabel("每日 AI 选题")
        dtitle.setStyleSheet(f"font-size:12px;font-weight:700;color:{INK};")
        dh.addWidget(dtitle)
        self.daily_status = QLabel("加载中…")
        self.daily_status.setStyleSheet(f"font-size:10px;color:{MUTED};")
        dh.addWidget(self.daily_status, 1)
        refresh = QPushButton("刷新")
        refresh.setFixedHeight(22)
        refresh.setStyleSheet(
            f"QPushButton{{background:{SOFT};border:none;border-radius:6px;"
            f"font-size:10px;color:{DEEP};padding:0 8px;}}"
            f"QPushButton:hover{{background:{HOVER};}}")
        refresh.clicked.connect(self.refresh_daily_topics)
        dh.addWidget(refresh)
        ds.addLayout(dh)
        self.daily_cards = QVBoxLayout()
        self.daily_cards.setSpacing(6)
        ds.addLayout(self.daily_cards)
        outer.addWidget(self.daily_section)

        # 灵感笔记单独放在自己的容器里，重建笔记时不会影响上面的选题卡片
        notes_host = QWidget()
        self.note_layout = QVBoxLayout(notes_host)
        self.note_layout.setContentsMargins(12, 0, 12, 4)
        self.note_layout.setSpacing(8)
        outer.addWidget(notes_host, 1)

        self.note_scroll.setWidget(self.note_container)
        scroll_wrap = QWidget()
        sw = QHBoxLayout(scroll_wrap)
        sw.setContentsMargins(0, 0, 6, 0)
        sw.addWidget(self.note_scroll)
        v.addWidget(scroll_wrap, 1)

        add = QWidget()
        add.setFixedHeight(52)
        ah = QHBoxLayout(add)
        ah.setContentsMargins(12, 3, 12, 7)
        ah.setSpacing(6)
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("刚才冒出的一个想法…")
        self.note_input.setStyleSheet(f"""
            QLineEdit{{background:{CARD};border:1px solid {LINE};border-radius:9px;
            padding:7px 10px;font-size:11.5px;color:{INK};}}
            QLineEdit:focus{{border:1px solid {AMBER};}}
        """)
        self.note_input.returnPressed.connect(self.add_note)
        btn = QPushButton("记一条")
        btn.setFixedSize(66, 30)
        btn.setStyleSheet(f"QPushButton{{background:{AMBER};border:none;border-radius:9px;"
                          f"color:white;font-size:11px;font-weight:700;}}"
                          f"QPushButton:hover{{background:#b6872f;}}")
        btn.clicked.connect(self.add_note)
        ah.addWidget(self.note_input, 1)
        ah.addWidget(btn)
        v.addWidget(add)
        return page

    # ---------- 渲染 ----------
    def refresh_date(self):
        now = datetime.now()
        wk = "一二三四五六日"[now.weekday()]
        self.date_label.setText(f"{now.month}月{now.day}日 周{wk}")

    def render_goals(self):
        self.timer_views.clear()
        while self.goal_layout.count():
            item = self.goal_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        today = today_str()
        for gi, g in enumerate(self.data["goals"]):
            visible = [t for t in g["todos"] if todo_visible(t, today)]
            folded_all = bool(g.get("folded_todos"))
            card = GoalCard()
            card._init_drop(None, self, "goal", gi)
            card.setStyleSheet(f"""
                GoalCard{{background:{CARD};border:1px solid {LINE};border-radius:12px;}}
            """)
            gl = QVBoxLayout(card)
            gl.setContentsMargins(10, 8, 10, 8)
            gl.setSpacing(5)

            head = QHBoxLayout()
            dot = QLabel()
            dot.setFixedSize(7, 7)
            colors = [BLUE, AMBER, GREEN, CORAL]
            dot.setStyleSheet(f"background:{colors[gi % len(colors)]};border-radius:4px;")
            head.addWidget(dot)

            # 目标卡片拖拽手柄（放在点后面），path 存自身索引
            gh = DragHandle(make_drag_payload("goal", gi, [gi]), self)
            head.addWidget(gh)

            name = EditableName(g["name"], lambda v, i=gi: self.rename_goal(i, v))
            head.addWidget(name, 1)

            # 统计口径与进度栏一致：递归按叶子待办算
            done_n = total_n = 0
            for t in g["todos"]:
                if not todo_visible(t, today):
                    continue
                d, n = node_stats(t, today)
                done_n += d
                total_n += n
            # 目标级一键收起：箭头向上=已收起，向下=展开
            if visible:
                gfold = QPushButton()
                gfold.setIcon(svg_icon((ICON_UP if folded_all else ICON_DOWN).format(c="#8fa396"), 12))
                gfold.setIconSize(QSize(12, 12))
                gfold.setFixedSize(18, 18)
                gfold.setToolTip("展开该目标下全部待办" if folded_all else "收起该目标下全部待办")
                gfold.setStyleSheet(
                    "QPushButton{background:transparent;border:none;border-radius:5px;}"
                    f"QPushButton:hover{{background:{HOVER};}}")
                gfold.clicked.connect(lambda checked=False, i=gi: self.toggle_goal_fold(i))
                head.addWidget(gfold)

            cnt = QLabel(f"{done_n}/{total_n}")
            cnt.setStyleSheet(f"font-size:11px;color:{MUTED};font-weight:600;")
            head.addWidget(cnt)

            # 目标右侧删除按钮：删除该目标及其全部待办
            gdel = QPushButton()
            gdel.setIcon(svg_icon(ICON_TRASH.format(c="#a9b7ad"), 12))
            gdel.setIconSize(QSize(12, 12))
            gdel.setFixedSize(18, 18)
            gdel.setToolTip("删除该目标及其全部待办")
            gdel.setStyleSheet(
                "QPushButton{background:transparent;border:none;border-radius:5px;}"
                f"QPushButton:hover{{background:{DANGER_BG};}}")
            gdel.clicked.connect(lambda checked=False, i=gi: self.delete_goal(i))
            head.addWidget(gdel)
            gl.addLayout(head)

            if not visible:
                empty = QLabel("还没有待办，用下面输入框添加")
                empty.setStyleSheet(f"font-size:10.5px;color:{MUTED};padding:3px 0;")
                gl.addWidget(empty)
            elif folded_all:
                hint = QPushButton(f"已收起 {len(visible)} 条待办 · 点击展开")
                hint.setStyleSheet(
                    f"QPushButton{{background:{SOFT};border:none;border-radius:6px;"
                    f"padding:3px 8px;font-size:10.5px;color:{MUTED};}}"
                    f"QPushButton:hover{{color:{DEEP};}}")
                hint.clicked.connect(lambda checked=False, i=gi: self.toggle_goal_fold(i))
                gl.addWidget(hint)
            else:
                for ti, t in enumerate(g["todos"]):
                    if not todo_visible(t, today):
                        continue
                    gl.addWidget(self.make_node_row(gi, [ti], t, today, 0))
            self.goal_layout.addWidget(card)
        self.goal_layout.addStretch()

    def make_check_button(self, done, callback):
        """自定义圆形勾选按钮，点击区域固定 18x18，反馈明确。"""
        btn = QPushButton()
        btn.setCheckable(True)
        btn.setChecked(done)
        btn.setFixedSize(18, 18)
        self.apply_check_style(btn, done)
        btn.clicked.connect(lambda checked=False: callback(checked))
        return btn

    def apply_check_style(self, btn, done):
        if done:
            btn.setStyleSheet(f"""
                QPushButton{{background:{GREEN};border:1.6px solid {GREEN};border-radius:9px;
                image:url({self.check_img.as_posix()});}}
            """)
        else:
            btn.setStyleSheet("""
                QPushButton{background:{CARD};border:1.6px solid {CHECK_BORDER};border-radius:9px;}
                QPushButton:hover{border-color:#8fae98;}
            """)

    def make_node_row(self, gi, path, node, today, depth):
        """递归渲染任意层级待办：勾选 + 文本 + 标签 + 细分 + 删除，下方可继续细分。"""
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(3)

        row = TodoRowWidget()
        row._init_drop(None, self, "todo", gi, list(path))
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 1, 0, 1)
        h.setSpacing(7)
        if depth:
            h.addSpacing(min(depth, 8) * 14)

        # 待办拖拽手柄：按住上下拖动调整同级顺序
        h.addWidget(DragHandle(make_drag_payload("todo", gi, list(path)), self))

        kids = node_children(node)
        done_n, total_n = node_stats(node, today)
        is_done = total_n > 0 and done_n == total_n
        folded = bool(node.get("folded"))
        # 折叠时收起该节点下全部直接子待办，未完成的也一起收起
        folded_kids = len(kids) if folded else 0

        # 有子项时父节点勾选由后代决定；叶子节点可直接勾选
        if kids:
            check = self.make_check_button(is_done, lambda checked=False: None)
            check.setEnabled(False)
        else:
            check = self.make_check_button(
                is_done,
                lambda checked=False, i=gi, p=list(path): self.toggle_node(i, p, checked)
            )
        h.addWidget(check)

        # 计时按钮：左键开始/暂停，右键设置倒计时
        tbtn = TimerButton(self, gi, path)
        h.addWidget(tbtn)

        text = QLabel(node["text"])
        text.setStyleSheet(
            f"font-size:11.5px;color:{MUTED if is_done else INK};"
            + ("text-decoration:line-through;" if is_done else "")
        )
        text.setWordWrap(True)
        h.addWidget(text, 1)

        # 计时显示：正计时 MM:SS / 倒计时 剩 MM:SS
        tlabel = QLabel()
        tlabel.setAlignment(Qt.AlignCenter)
        tlabel.hide()
        h.addWidget(tlabel)
        self.timer_views[(gi, tuple(path))] = (tlabel, tbtn)
        self.refresh_timer_view((gi, tuple(path)), node.get("timer"))

        if kids:
            # 折叠按钮（有子项的节点才有），箭头向上=已折叠可展开，向下=可折叠
            fold_btn = QPushButton()
            fold_btn.setIcon(svg_icon((ICON_UP if folded else ICON_DOWN).format(c="#8fa396"), 12))
            fold_btn.setIconSize(QSize(12, 12))
            fold_btn.setFixedSize(18, 18)
            fold_btn.setToolTip(f"展开下方 {len(kids)} 条小待办" if folded else f"收起下方 {len(kids)} 条小待办")
            fold_btn.setStyleSheet(
                "QPushButton{background:transparent;border:none;border-radius:4px;}"
                f"QPushButton:hover{{background:{HOVER};}}"
            )
            fold_btn.clicked.connect(
                lambda checked=False, i=gi, p=list(path): self.toggle_fold(i, p)
            )
            h.addWidget(fold_btn)

            tag_text = f"收起{folded_kids}" if folded and folded_kids else f"{done_n}/{total_n}"
            tag = QLabel(tag_text)
            tag.setStyleSheet(f"font-size:9px;color:{GREEN};background:{SOFT};"
                              f"border-radius:5px;padding:2px 5px;")
            h.addWidget(tag)
        elif depth == 0:
            over = overdue_days(node, today)
            if over > 0:
                tag = QLabel(f"顺延{over}天")
                tag.setStyleSheet(f"font-size:9px;color:{CORAL};background:{DANGER_BG};"
                                  f"border-radius:5px;padding:2px 5px;")
                h.addWidget(tag)
            elif node.get("repeat"):
                tag = QLabel("每日")
                tag.setStyleSheet(f"font-size:9px;color:{GREEN};background:{SOFT};"
                                  f"border-radius:5px;padding:2px 5px;")
                h.addWidget(tag)

        # 备注按钮：点开在待办下方内联编辑，不弹窗、不打断拖拽
        note_text = str(node.get("note") or "")
        note_btn = QPushButton()
        note_btn.setIcon(svg_icon(ICON_NOTE.format(c=GREEN if note_text else "#8fa396"), 13))
        note_btn.setIconSize(QSize(13, 13))
        note_btn.setFixedSize(18, 18)
        note_btn.setToolTip(("备注：" + note_text) if note_text else "添加备注")
        note_btn.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:5px;}"
            f"QPushButton:hover{{background:{HOVER};}}")
        note_edit = QLineEdit(note_text)
        note_edit.setPlaceholderText("备注…（回车保存）")
        note_edit.setStyleSheet(f"""
            QLineEdit{{background:{PAGE};border:1px solid {LINE};border-radius:7px;
            padding:4px 8px;font-size:10.5px;color:{INK};margin-left:32px;}}
        """)
        note_edit.hide()

        def toggle_note(checked=False, ed=note_edit):
            ed.setVisible(not ed.isVisible())
            if ed.isVisible():
                ed.setFocus()
                ed.selectAll()

        note_btn.clicked.connect(toggle_note)
        note_edit.editingFinished.connect(
            lambda gi=gi, p=list(path), b=note_btn, ed=note_edit:
                self.save_node_note(gi, p, ed.text(), b))
        h.addWidget(note_btn)

        # 任意层级都可继续细分
        sub_btn = QPushButton()
        sub_btn.setIcon(svg_icon(ICON_SUB.format(c="#8fa396"), 13))
        sub_btn.setIconSize(QSize(13, 13))
        sub_btn.setFixedSize(22, 22)
        sub_btn.setToolTip("继续细分为小待办")
        sub_btn.setStyleSheet("QPushButton{background:transparent;border:none;border-radius:5px;}"
                              f"QPushButton:hover{{background:{HOVER};}}")
        sub_btn.clicked.connect(
            lambda checked=False, i=gi, p=list(path): self.add_sub_todo(i, p)
        )
        h.addWidget(sub_btn)

        dele = QPushButton()
        dele.setIcon(svg_icon(ICON_TRASH.format(c="#a9b7ad"), 13))
        dele.setIconSize(QSize(13, 13))
        dele.setFixedSize(22, 22)
        dele.setStyleSheet("QPushButton{background:transparent;border:none;border-radius:5px;}"
                           f"QPushButton:hover{{background:{DANGER_BG};}}")
        dele.clicked.connect(
            lambda checked=False, i=gi, p=list(path): self.delete_node(i, p)
        )
        h.addWidget(dele)
        wl.addWidget(row)
        wl.addWidget(note_edit)

        for ci, child in enumerate(kids):
            # 折叠时隐藏该父节点下全部直接子待办；父节点本身始终可见，点击箭头可展开。
            if folded:
                continue
            wl.addWidget(self.make_node_row(gi, path + [ci], child, today, depth + 1))
        return wrap

    def render_notes(self):
        while self.note_layout.count():
            item = self.note_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        if not self.data["notes"]:
            e = QLabel("还没有灵感。想到什么就随手记一条。")
            e.setStyleSheet(f"font-size:11.5px;color:{MUTED};padding:22px 6px;")
            self.note_layout.addWidget(e)
        for n in reversed(self.data["notes"]):
            card = QFrame()
            card.setStyleSheet(f"QFrame{{background:{CARD};border:1px solid {LINE};border-radius:11px;"
                               f"border-left:3px solid {AMBER};}}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(4)
            txt = QLabel(n["text"])
            txt.setWordWrap(True)
            txt.setStyleSheet(f"font-size:11.5px;color:{INK};line-height:150%;")
            cl.addWidget(txt)
            foot = QHBoxLayout()
            tm = QLabel(n["time"])
            tm.setStyleSheet(f"font-size:10px;color:{MUTED};")
            foot.addWidget(tm)
            foot.addStretch()
            dele = QPushButton()
            dele.setIcon(svg_icon(ICON_TRASH.format(c="#a9b7ad"), 12))
            dele.setIconSize(QSize(12, 12))
            dele.setFixedSize(20, 20)
            dele.setStyleSheet("QPushButton{background:transparent;border:none;}")
            dele.clicked.connect(lambda checked=False, nid=n["id"]: self.delete_note(nid))
            foot.addWidget(dele)
            cl.addLayout(foot)
            self.note_layout.addWidget(card)
        self.note_layout.addStretch()

    # ---------- 每日 AI 选题 ----------
    def render_daily_section(self):
        if not hasattr(self, "daily_cards"):
            return
        while self.daily_cards.count():
            item = self.daily_cards.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        status = getattr(self, "daily_status", None)
        if status is None:
            return
        obj = getattr(self, "daily_topics", None)
        if not obj:
            status.setText("未加载")
            e = QLabel("点「刷新」获取今日 AI 选题")
            e.setStyleSheet(f"font-size:10.5px;color:{MUTED};padding:6px 2px;")
            self.daily_cards.addWidget(e)
            return
        d = str(obj.get("date", ""))
        items = obj.get("items", [])
        status.setText(f"{d[5:] if len(d) >= 10 else d} · {len(items)}条")
        for it in items[:5]:
            row = QFrame()
            row.setStyleSheet(f"QFrame{{background:{HOVER};border:1px solid {LINE};border-radius:8px;}}")
            rl = QVBoxLayout(row)
            rl.setContentsMargins(8, 6, 8, 6)
            rl.setSpacing(3)
            h = QHBoxLayout()
            h.setSpacing(5)
            tag = QLabel(str(it.get("platform", "AI")))
            tag.setFixedHeight(18)
            tag.setStyleSheet(
                f"font-size:9px;color:{DEEP};background:{SOFT};border-radius:5px;"
                f"padding:1px 5px;font-weight:600;")
            h.addWidget(tag)
            title = QLabel(str(it.get("title", "")))
            title.setWordWrap(True)
            title.setStyleSheet(f"font-size:11px;font-weight:700;color:{INK};")
            h.addWidget(title, 1)
            rl.addLayout(h)
            heat = str(it.get("heat", ""))
            if len(heat) > 60:
                heat = heat[:60] + "…"
            lb = QLabel("热度 " + heat)
            lb.setWordWrap(True)
            lb.setStyleSheet(f"font-size:9.5px;color:{MUTED};")
            rl.addWidget(lb)
            foot = QHBoxLayout()
            copy = QPushButton("复制")
            copy.setFixedHeight(20)
            copy.setStyleSheet(
                f"QPushButton{{background:{CARD};border:1px solid {LINE};border-radius:5px;"
                f"font-size:9.5px;color:{INK2};padding:0 7px;}}"
                f"QPushButton:hover{{background:{HOVER};}}")
            copy.clicked.connect(
                lambda checked=False, i=it: QApplication.clipboard().setText(topic_text(i)))
            add = QPushButton("记入灵感")
            add.setFixedHeight(20)
            add.setStyleSheet(
                f"QPushButton{{background:{AMBER};border:none;border-radius:5px;"
                f"font-size:9.5px;color:white;padding:0 8px;font-weight:600;}}"
                f"QPushButton:hover{{background:#b6872f;}}")
            add.clicked.connect(lambda checked=False, i=it: self.add_topic_to_notes(i))
            foot.addStretch()
            foot.addWidget(copy)
            foot.addWidget(add)
            rl.addLayout(foot)
            self.daily_cards.addWidget(row)

    def add_topic_to_notes(self, it):
        text = topic_text(it)
        if any(n.get("text") == text for n in self.data["notes"]):
            if getattr(self, "tray", None):
                self.tray.showMessage(self.app_name, "这条选题已经在灵感里了", tray_icon(), 1800)
            return
        self.data["notes"].append({
            "id": uuid.uuid4().hex,
            "text": text,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        save_data(self.data)
        self.render_notes()
        if getattr(self, "tray", None):
            self.tray.showMessage(self.app_name, "已记入灵感手记", tray_icon(), 1800)

    def load_daily_topics(self):
        """先读本地自动化数据，再尝试联网取更新的内容（均未配置时只显示引导）。"""
        local = None
        try:
            if LOCAL_TOPICS_JS and Path(LOCAL_TOPICS_JS).exists():
                local = parse_topics_js(Path(LOCAL_TOPICS_JS).read_text(encoding="utf-8"))
        except Exception:
            pass
        cached = load_topics_cache()
        candidates = [x for x in (local, cached) if x]
        if candidates:
            self.daily_topics = max(candidates, key=lambda o: str(o.get("date", "")))
            self.render_daily_section()
        elif hasattr(self, "daily_status"):
            self.daily_status.setText("未配置选题源（见 topics_config.json）")
        self.refresh_daily_topics(silent=True)

    def refresh_daily_topics(self, silent=False):
        if not getattr(self, "net", None) or not TOPICS_ENTRY_URL or not TOPICS_JS_URL:
            return
        if not silent and hasattr(self, "daily_status"):
            self.daily_status.setText("联网中…")
        self._net_step = "entry"
        self.net.get(QNetworkRequest(QUrl(TOPICS_ENTRY_URL)))

    def on_network_reply(self, reply):
        try:
            if self._net_step == "entry":
                self._net_step = "js"
                self.net.get(QNetworkRequest(QUrl(TOPICS_JS_URL)))
                return
            text = bytes(reply.readAll()).decode("utf-8", "ignore")
            obj = parse_topics_js(text)
            if obj:
                old = getattr(self, "daily_topics", None)
                if not old or str(obj.get("date", "")) >= str(old.get("date", "")):
                    self.daily_topics = obj
                    save_topics_cache(obj)
                    self.render_daily_section()
                elif hasattr(self, "daily_status"):
                    self.daily_status.setText(str(old.get("date", ""))[5:] + " · 已是最新")
            elif hasattr(self, "daily_status"):
                self.daily_status.setText("联网失败，用本地数据")
        except Exception:
            if hasattr(self, "daily_status"):
                self.daily_status.setText("联网失败")
        finally:
            reply.deleteLater()

    def render_all(self):
        self.refresh_date()
        self.render_goals()
        self.render_notes()
        self.update_progress()
        self.sync_goal_combo()

    # ---------- 目标下拉框 ----------
    def sync_goal_combo(self, keep_index=None):
        """按当前数据重建目标下拉框，尽量保留当前选中项。"""
        names = [g["name"] for g in self.data["goals"]]
        old_text = self.add_goal.currentText().strip() if self.add_goal.lineEdit() else ""
        if keep_index is None:
            keep_index = self.add_goal.currentIndex()
        self.add_goal.blockSignals(True)
        self.add_goal.clear()
        if names:
            self.add_goal.addItems(names)
        idx = keep_index if keep_index is not None and 0 <= keep_index < len(names) else -1
        if idx < 0 and old_text in names:
            idx = names.index(old_text)
        if idx < 0 and names:
            idx = 0
        if idx >= 0:
            self.add_goal.setCurrentIndex(idx)
        self.add_goal.blockSignals(False)

    def create_goal(self, name):
        """新建一个目标，返回它的索引。"""
        name = name.strip()
        self.data["goals"].append({
            "id": uuid.uuid4().hex, "name": name, "todos": [], "folded_todos": False
        })
        save_data(self.data)
        self.render_goals()
        self.update_progress()
        return len(self.data["goals"]) - 1

    def on_goal_enter(self):
        """回车：＋ 占位项改名后新建；已有目标则选中；新名字则新建目标。"""
        name = self.add_goal.currentText().strip()
        if not name:
            return
        names = [g["name"] for g in self.data["goals"]]
        if self._new_goal_pending:
            self._new_goal_pending = False
            self._new_goal_edited = False
            self.add_goal.hidePopup()
            if name in names:
                gi = names.index(name)
                self.sync_goal_combo(keep_index=gi)
            else:
                gi = self.create_goal(name)
                self.sync_goal_combo(keep_index=gi)
            self.add_input.setFocus()
            return
        if name in names:
            self.add_goal.setCurrentIndex(names.index(name))
        else:
            gi = self.create_goal(name)
            self.sync_goal_combo(keep_index=gi)
        self.add_input.setFocus()

    def prompt_new_goal(self):
        """点 ＋：在目标下拉列表末尾插入一条“新目标”，展开列表让用户直接改名回车。"""
        cur = self.add_goal.currentIndex()
        self.sync_goal_combo(keep_index=cur)
        idx = self.add_goal.count()
        self.add_goal.addItem("新目标")
        item = self.add_goal.model().item(idx)
        if item:
            item.setForeground(QColor(MUTED))
            f = item.font()
            f.setItalic(True)
            item.setFont(f)
        self.add_goal.blockSignals(True)
        self.add_goal.setCurrentIndex(idx)
        self.add_goal.blockSignals(False)
        self._new_goal_pending = True
        self._new_goal_edited = False
        le = self.add_goal.lineEdit()
        le.setFocus()
        le.selectAll()
        self.add_goal.showPopup()
        # 弹层默认抢走键盘焦点，转回输入框才能直接改名
        QTimer.singleShot(0, self.focus_goal_editor)
        # 若用户没输入就点走，稍后自动撤掉占位项
        QTimer.singleShot(1200, self.cleanup_pending_goal)

    def focus_goal_editor(self):
        if self._new_goal_pending:
            le = self.add_goal.lineEdit()
            le.setFocus()
            le.selectAll()

    def on_goal_text_changed(self, text):
        if self._new_goal_pending and text.strip() != "新目标":
            self._new_goal_edited = True

    def cleanup_pending_goal(self):
        if not self._new_goal_pending or self._new_goal_edited:
            return
        if self.add_goal.view().isVisible() or self.add_goal.lineEdit().hasFocus():
            return
        self._new_goal_pending = False
        self.sync_goal_combo()

    def restore_goal_text(self):
        """放弃输入时恢复当前目标名；＋ 占位项按已输入内容创建或取消。"""
        name = self.add_goal.currentText().strip()
        if self._new_goal_pending:
            if not self._new_goal_edited:
                return   # 刚点＋展开列表造成的失焦，不算提交
            self._new_goal_pending = False
            self._new_goal_edited = False
            self.add_goal.hidePopup()
            names = [g["name"] for g in self.data["goals"]]
            if name and name not in names:
                gi = self.create_goal(name)
                self.sync_goal_combo(keep_index=gi)
            else:
                keep = names.index(name) if name in names else min(
                    self.add_goal.currentIndex(), len(names) - 1)
                self.sync_goal_combo(keep_index=keep)
            return
        if name:
            return
        gi = self.add_goal.currentIndex()
        names = [g["name"] for g in self.data["goals"]]
        if not names:
            return
        if not (0 <= gi < len(names)):
            gi = 0
        self.add_goal.blockSignals(True)
        self.add_goal.setEditText(names[gi])
        self.add_goal.blockSignals(False)

    # ---------- 操作 ----------
    def rename_goal(self, i, v):
        self.data["goals"][i]["name"] = v
        save_data(self.data)
        self.render_all()

    def toggle_node(self, gi, path, checked):
        """勾选任意层级的叶子待办。"""
        today = today_str()
        node = node_at(self.data["goals"][gi]["todos"], path)
        dd = node.setdefault("done_dates", [])
        if checked and today not in dd:
            dd.append(today)
        elif not checked and today in dd:
            dd.remove(today)
        save_data(self.data)
        self.render_goals()
        self.update_progress()

    # ---------- 待办计时 ----------
    def refresh_timer_view(self, key, state=None, now=None):
        """只刷新计时标签与按钮图标，不重建列表，避免打断滚动。"""
        view = self.timer_views.get(key)
        if not view:
            return
        label, btn = view
        state = state or {}
        running = bool(state.get("running"))
        elapsed = timer_elapsed(state, now)
        if running:
            icon, color = ICON_PAUSE, GREEN
        elif elapsed > 0:
            icon, color = ICON_PLAY, AMBER
        else:
            icon, color = ICON_TIMER, "#8fa396"
        mark = (icon, color)
        if getattr(btn, "_timer_icon", None) != mark:
            btn.setIcon(svg_icon(icon.format(c=color), 13))
            btn._timer_icon = mark

        if not state:
            label.hide()
            return
        label.setText(timer_text(state, now))
        label.show()
        dur = float(state.get("duration", 0) or 0)
        if state.get("fired"):
            style = f"font-size:9px;color:{CORAL};background:{DANGER_BG};border-radius:5px;padding:2px 5px;font-weight:700;"
        elif state.get("mode") == "countdown" and dur - elapsed <= 30:
            style = f"font-size:9px;color:{CORAL};background:{DANGER_BG};border-radius:5px;padding:2px 5px;font-weight:700;"
        elif running:
            style = f"font-size:9px;color:{GREEN};background:{SOFT};border-radius:5px;padding:2px 5px;font-weight:700;"
        else:
            style = f"font-size:9px;color:{MUTED};background:{HOVER};border-radius:5px;padding:2px 5px;font-weight:600;"
        label.setStyleSheet(style)

    def toggle_timer(self, gi, path):
        """左键：正计时开始/暂停；倒计时暂停后继续；到点后再点重来。"""
        node = node_at(self.data["goals"][gi]["todos"], path)
        state = node.get("timer") or {}
        now = time.time()
        if state.get("fired"):
            minutes = max(1, round(float(state.get("duration", 0) or 0) / 60))
            self.start_countdown(gi, path, minutes)
            return
        if not state:
            state = {"mode": "stopwatch", "elapsed": 0.0, "duration": 0.0}
            node["timer"] = state
        if state.get("running"):
            state["elapsed"] = timer_elapsed(state, now)
            state["running"] = False
            state["started_at"] = None
        else:
            state["running"] = True
            state["started_at"] = now
            state["fired"] = False
        save_data(self.data)
        self.refresh_timer_view((gi, tuple(path)), state, now)

    def show_timer_menu(self, gi, path, pos):
        """右键菜单：设置倒计时 / 重置 / 清除。"""
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu{{background:{CARD};border:1px solid {LINE};border-radius:9px;padding:5px;}}
            QMenu::item{{padding:7px 20px;font-size:11px;color:{INK};border-radius:6px;}}
            QMenu::item:selected{{background:{SOFT};color:{DEEP};}}
        """)
        set_cd = menu.addAction("设置倒计时…")
        reset = menu.addAction("重置计时")
        clear = menu.addAction("清除计时")
        picked = menu.exec(pos)
        if picked == set_cd:
            mins, ok = QInputDialog.getInt(
                self, self.app_name, "倒计时时长（分钟）：", 25, 1, 240, 1
            )
            if ok:
                self.start_countdown(gi, path, mins)
        elif picked == reset:
            self.reset_timer(gi, path)
        elif picked == clear:
            self.clear_timer(gi, path)

    def start_countdown(self, gi, path, minutes):
        node = node_at(self.data["goals"][gi]["todos"], path)
        node["timer"] = {
            "mode": "countdown",
            "elapsed": 0.0,
            "duration": float(minutes) * 60,
            "running": True,
            "started_at": time.time(),
            "fired": False,
        }
        save_data(self.data)
        self.refresh_timer_view((gi, tuple(path)), node["timer"])

    def reset_timer(self, gi, path):
        node = node_at(self.data["goals"][gi]["todos"], path)
        state = node.get("timer")
        if not state:
            return
        state.update({"elapsed": 0.0, "running": False, "started_at": None, "fired": False})
        save_data(self.data)
        self.refresh_timer_view((gi, tuple(path)), state)

    def clear_timer(self, gi, path):
        node = node_at(self.data["goals"][gi]["todos"], path)
        node.pop("timer", None)
        save_data(self.data)
        self.refresh_timer_view((gi, tuple(path)), None)

    def notify_timer_done(self, text, seconds):
        """到点：响铃 + 托盘消息 + 置顶弹窗。"""
        ring()
        if self.tray.isSystemTrayAvailable():
            self.tray.showMessage(self.app_name, f"计时结束：{text}", tray_icon(), 6000)
        detail = f"倒计时 {int(seconds // 60)} 分钟到点，去把它做掉吧"
        dlg = TimerAlertDialog(self, text, detail, self.bring_front)
        self._timer_alerts.append(dlg)
        dlg.destroyed.connect(lambda *a, d=dlg: self._timer_alerts.remove(d) if d in self._timer_alerts else None)
        dlg.show()
        dlg.raise_()

    def bring_front(self):
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()

    def rename_app(self, name):
        name = name.strip()
        if not name or name == self.app_name:
            return
        self.app_name = name
        self.data["app_name"] = name
        save_data(self.data)
        self.setWindowTitle(name)
        if getattr(self, "tray", None):
            self.tray.setToolTip(f"{name} v{VERSION}")

    def set_theme(self, name):
        """切换皮肤：更新全局配色并重建界面，尺寸/展开状态保持不变。"""
        if name not in THEMES or name == self.data.get("theme"):
            return
        self.data["theme"] = name
        apply_theme_vars(name)
        save_data(self.data)
        view, size, was_collapsed, was_square = (
            self.current_view, self.size(), self.collapsed, self.square_mode)
        self.build_ui()
        self.collapsed = was_collapsed
        self.square_mode = False
        self.switch_view(view)
        if was_square:
            self._square_prev_collapsed = was_collapsed
            self._square_prev_size = size
            self._apply_square_mode(True, force=True)
        elif was_collapsed:
            self.tabs_widget.hide()
            self.stack.hide()
            self.resize(size.width(), WIN_MIN_H)
            self.collapse_btn.setIcon(svg_icon(ICON_DOWN.format(c="#ffffff"), 16))
        else:
            self.resize(size)
        self.render_all()

    def add_sub_todo(self, gi, path):
        """在任意层级的节点下继续细分一层。"""
        node = node_at(self.data["goals"][gi]["todos"], path)
        dlg = QInputDialog(self)
        dlg.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        dlg.setFixedSize(320, 120)
        dlg.setLabelText("细分为小待办（输入一条）")
        dlg.setOkButtonText("添加")
        dlg.setCancelButtonText("取消")
        dlg.setStyleSheet(f"""
            QInputDialog{{background:{CARD};}}
            QLabel{{color:{INK};font-size:12px;}}
            QLineEdit{{border:1px solid {LINE};border-radius:8px;padding:7px 9px;font-size:12px;}}
            QPushButton{{background:{GREEN};color:#fff;border:none;border-radius:8px;
            padding:7px 14px;font-size:12px;min-width:56px;}}
        """)
        ok = dlg.exec()
        val = dlg.textValue().strip()
        if ok and val:
            today = today_str()
            # 父节点当前完成时，新增子项继承完成态；清掉父节点自身勾选避免双重口径
            inherited = [today] if node_done(node, today) else []
            node["done_dates"] = [d for d in node.get("done_dates", []) if d != today]
            node.setdefault("subs", []).append({
                "id": uuid.uuid4().hex,
                "text": val,
                "done_dates": inherited,
            })
            save_data(self.data)
            self.render_goals()
            self.update_progress()

    def delete_node(self, gi, path):
        """删除任意层级的节点（含其下全部细分）。"""
        lst = parent_list(self.data["goals"][gi]["todos"], path)
        idx = path[-1]
        if 0 <= idx < len(lst):
            lst.pop(idx)
        save_data(self.data)
        self.render_goals()
        self.update_progress()

    def delete_goal(self, gi):
        """删除目标（连同它下面所有待办），不弹窗；删完自动选中相邻目标。"""
        if not (0 <= gi < len(self.data["goals"])):
            return
        self.data["goals"].pop(gi)
        save_data(self.data)
        names = [g["name"] for g in self.data["goals"]]
        keep = min(gi, len(names) - 1) if names else -1
        self.render_all()
        if keep >= 0:
            self.add_goal.blockSignals(True)
            self.add_goal.setCurrentIndex(keep)
            self.add_goal.blockSignals(False)

    def toggle_goal_fold(self, gi):
        """一键收起/展开该目标下全部待办，状态保存到数据文件。"""
        if not (0 <= gi < len(self.data["goals"])):
            return
        g = self.data["goals"][gi]
        g["folded_todos"] = not bool(g.get("folded_todos"))
        save_data(self.data)
        self.render_goals()

    def toggle_fold(self, gi, path):
        """折叠/展开该节点下全部子待办。"""
        node = node_at(self.data["goals"][gi]["todos"], path)
        node["folded"] = not bool(node.get("folded"))
        save_data(self.data)
        self.render_goals()

    def save_node_note(self, gi, path, text, btn):
        """保存任意层级待办的备注，更新按钮提示与颜色，不重建列表。"""
        if not (0 <= gi < len(self.data["goals"])):
            return
        node = node_at(self.data["goals"][gi]["todos"], path)
        note = text.strip()
        node["note"] = note
        save_data(self.data)
        btn.setIcon(svg_icon(ICON_NOTE.format(c=GREEN if note else "#8fa396"), 13))
        btn.setToolTip(("备注：" + note) if note else "添加备注")

    def apply_drop(self, src, kind, gi, target_path, edge):
        """把来源项移动到目标位置（仅限同级），edge=-1 插到前面，1 插到后面。"""
        if src.get("kind") != kind:
            return
        # 待办要求同一目标内；目标卡片的 gi 是目标索引，来源 gi 是来源索引，不比较
        if kind == "todo" and src.get("gi") != gi:
            return
        goals = self.data["goals"]

        if kind == "goal":
            from_i = src.get("path", [None])[0] if src.get("path") else None
            # 目标卡片用 gi 自身作为索引
            to_i = gi
            if from_i is None or from_i == to_i:
                return
            if not (0 <= from_i < len(goals)):
                return
            item = goals.pop(from_i)
            insert = to_i if edge < 0 else to_i + 1
            if from_i < insert:
                insert -= 1
            goals.insert(insert, item)
        else:
            from_path = src.get("path") or []
            to_path = list(target_path)
            if not from_path or not to_path:
                return
            # 只允许同级（父路径相同）重排
            if from_path[:-1] != to_path[:-1]:
                return
            if from_path == to_path:
                return
            siblings = parent_list(goals[gi]["todos"], from_path)
            from_i = from_path[-1]
            to_i = to_path[-1]
            if not (0 <= from_i < len(siblings)) or not (0 <= to_i < len(siblings)):
                return
            item = siblings.pop(from_i)
            insert = to_i if edge < 0 else to_i + 1
            if from_i < insert:
                insert -= 1
            siblings.insert(insert, item)

        save_data(self.data)
        self.render_all()

    def add_todo(self):
        text = self.add_input.text().strip()
        if not text:
            return
        name = self.add_goal.currentText().strip()
        names = [g["name"] for g in self.data["goals"]]
        if name in names:
            gi = names.index(name)
        elif name:
            gi = self.create_goal(name)
            self.sync_goal_combo(keep_index=gi)
        else:
            gi = self.add_goal.currentIndex()
            if not (0 <= gi < len(names)):
                gi = 0
        # 收起状态下新增待办会自动展开，避免看不到刚添加的内容
        if 0 <= gi < len(self.data["goals"]) and self.data["goals"][gi].get("folded_todos"):
            self.data["goals"][gi]["folded_todos"] = False
        repeat = self.add_type.currentIndex() == 1
        self.data["goals"][gi]["todos"].append({
            "id": uuid.uuid4().hex,
            "text": text,
            "repeat": repeat,
            "created": today_str(),
            "done_dates": [],
        })
        self.add_input.clear()
        save_data(self.data)
        self.render_goals()
        self.update_progress()

    def add_note(self):
        text = self.note_input.text().strip()
        if not text:
            return
        self.data["notes"].append({
            "id": uuid.uuid4().hex,
            "text": text,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        self.note_input.clear()
        save_data(self.data)
        self.render_notes()

    def delete_note(self, nid):
        self.data["notes"] = [n for n in self.data["notes"] if n["id"] != nid]
        save_data(self.data)
        self.render_notes()

    # ---------- 窗口行为 ----------
    def place_top_right(self):
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 18, geo.top() + 56)

    def toggle_square(self):
        """左上角四格按钮：在完整窗口和单按钮小方块之间切换。"""
        self._apply_square_mode(not self.square_mode)

    def _apply_square_mode(self, on, saved_size=None, force=False):
        if not force and on == self.square_mode and saved_size is None:
            return
        root = self.layout()
        if on:
            if not self.square_mode:
                self._square_prev_collapsed = self.collapsed
                self._square_prev_size = self.size()
            self.title_bar.hide()
            self.tabs_widget.hide()
            self.stack.hide()
            self.square_widget.show()
            root.setContentsMargins(0, 0, 0, 0)
            self.card.setStyleSheet(
                f"QFrame#card{{background:{PAGE};border-radius:12px;border:1px solid {LINE};}}")
            self.setMinimumSize(SQUARE_SIZE, SQUARE_SIZE)
            self.resize(SQUARE_SIZE, SQUARE_SIZE)
            self.square_mode = True
        else:
            self.square_widget.hide()
            self.title_bar.show()
            root.setContentsMargins(PAD, PAD, PAD, PAD)
            self.card.setStyleSheet(
                f"QFrame#card{{background:{PAGE};border-radius:16px;border:1px solid {LINE};}}")
            self.square_mode = False
            prev = saved_size or self._square_prev_size
            w, h = prev.width(), prev.height()
            was_collapsed = self._square_prev_collapsed
            self.collapsed = was_collapsed
            if was_collapsed:
                self.tabs_widget.hide()
                self.stack.hide()
                self.setMinimumSize(300, WIN_MIN_H)
                self.resize(w, WIN_MIN_H)
                self.collapse_btn.setIcon(svg_icon(ICON_DOWN.format(c="#ffffff"), 16))
            else:
                self.tabs_widget.show()
                self.stack.show()
                self.setMinimumSize(300, 180)
                self.resize(w, max(180, h))
                self.collapse_btn.setIcon(svg_icon(ICON_UP.format(c="#ffffff"), 16))
                self.render_all()

    def toggle_collapse(self):
        if self.square_mode:
            return
        self.collapsed = not self.collapsed
        w = self.width()
        if self.collapsed:
            self.expanded_size = QSize(w, self.height())
            self.tabs_widget.hide()
            self.stack.hide()
            self.setMinimumSize(300, WIN_MIN_H)
            self.resize(w, WIN_MIN_H)
            self.collapse_btn.setIcon(svg_icon(ICON_DOWN.format(c="#ffffff"), 16))
        else:
            self.tabs_widget.show()
            self.stack.show()
            self.setMinimumSize(300, 180)
            self.resize(w, max(180, self.expanded_size.height()))
            self.collapse_btn.setIcon(svg_icon(ICON_UP.format(c="#ffffff"), 16))
            self.render_all()

    def hide_to_tray(self):
        self.hide()
        if self.tray.isSystemTrayAvailable():
            self.tray.showMessage(self.app_name, "已隐藏到托盘，到点仍会提醒你", tray_icon(), 2500)

    def build_tray(self):
        self.tray = QSystemTrayIcon(tray_icon(), self)
        self.tray.setToolTip(f"{self.app_name} v{VERSION}")
        menu = QMenu()
        show = QAction("显示 / 隐藏", self)
        show.triggered.connect(self.toggle_visible)
        menu.addAction(show)
        quit_act = QAction("退出（提醒暂停）", self)
        quit_act.triggered.connect(QApplication.quit)
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray_activated)
        self.tray.show()

    def on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self.toggle_visible()

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def open_settings(self):
        self._settings_dialog = SettingsDialog(
            self, self.data["settings"], lambda: save_data(self.data),
            getattr(sys, "frozen", False),
            self.data.get("theme", "松绿"), self.set_theme
        )
        self._settings_dialog.show()

    # ---------- 提醒 ----------
    def unfinished_today(self):
        today = today_str()
        out = []
        for g in self.data["goals"]:
            for t in g["todos"]:
                if todo_visible(t, today) and not todo_done(t, today):
                    out.append((g["name"], t["text"]))
        return out

    def check_remind(self):
        s = self.data["settings"]
        now = datetime.now()
        today = today_str()
        fire = False

        snooze = s.get("snooze_until", "")
        if snooze:
            try:
                st = datetime.strptime(snooze, "%Y-%m-%d %H:%M")
                if now >= st:
                    s["snooze_until"] = ""
                    fire = True
            except Exception:
                s["snooze_until"] = ""

        if not fire:
            try:
                h, m = [int(x) for x in s.get("remind_time", "21:00").split(":")]
                rt = now.replace(hour=h, minute=m, second=0, microsecond=0)
                if now >= rt and s.get("last_remind") != today:
                    s["last_remind"] = today
                    fire = True
            except Exception:
                pass

        if fire:
            items = self.unfinished_today()
            save_data(self.data)
            if items:
                ring()
                def snooze():
                    s["snooze_until"] = (datetime.now() + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")
                    s["last_remind"] = today
                    save_data(self.data)
                self._reminder = ReminderDialog(self, items, snooze)
                self._reminder.show()
                self._reminder.raise_()

    # ---------- 拖标题栏移动 / 拖四边改大小 ----------
    def edge_at(self, pos):
        """鼠标是否落在窗口边缘（含四角），留出足够命中宽度。"""
        if self.square_mode:
            return Qt.Edges()
        s = 4
        x, y = pos.x(), pos.y()
        edges = Qt.Edges()
        if x <= PAD + s:
            edges |= Qt.LeftEdge
        # 标题栏右侧是铃铛/收起/关闭按钮，不抢它们的点击
        if x >= self.width() - PAD - s and not (y <= MINI_H + PAD and x >= self.width() - 100):
            edges |= Qt.RightEdge
        if not self.collapsed:
            if y <= PAD + s:
                edges |= Qt.TopEdge
            if y >= self.height() - PAD - s:
                edges |= Qt.BottomEdge
        return edges

    def cursor_for_edges(self, edges):
        if not edges:
            return Qt.ArrowCursor
        if (edges & Qt.LeftEdge and edges & Qt.TopEdge) or (edges & Qt.RightEdge and edges & Qt.BottomEdge):
            return Qt.SizeFDiagCursor
        if (edges & Qt.RightEdge and edges & Qt.TopEdge) or (edges & Qt.LeftEdge and edges & Qt.BottomEdge):
            return Qt.SizeBDiagCursor
        if edges & Qt.LeftEdge or edges & Qt.RightEdge:
            return Qt.SizeHorCursor
        return Qt.SizeVerCursor

    def start_resize(self, edges, global_pos):
        self._resize_edge = edges
        self._resize_geo = self.geometry()
        self._resize_pos = global_pos
        self._drag_pos = None
        self.grabMouse()   # 鼠标移出窗口后仍继续接收移动事件
        return True

    def eventFilter(self, obj, e):
        """边缘优先于子控件：滚动条落在右边缘时也能拖动改大小。"""
        if (hasattr(self, "add_goal") and obj in (self.add_goal, self.add_goal.lineEdit())
                and e.type() == QEvent.KeyPress
                and e.key() in (Qt.Key_Return, Qt.Key_Enter)):
            self.on_goal_enter()
            return True
        if (hasattr(self, "add_goal") and obj in (self.add_goal, self.add_goal.lineEdit())
                and e.type() == QEvent.KeyPress and e.key() == Qt.Key_Escape
                and self._new_goal_pending):
            self._new_goal_pending = False
            self._new_goal_edited = False
            self.add_goal.hidePopup()
            self.sync_goal_combo(keep_index=min(
                self.add_goal.currentIndex(), len(self.data["goals"]) - 1))
            return True
        if (e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton
                and isinstance(obj, QWidget) and obj.window() is self):
            pos = self.mapFromGlobal(e.globalPosition().toPoint())
            edges = self.edge_at(pos)
            if edges:
                return self.start_resize(edges, e.globalPosition().toPoint())
        return super().eventFilter(obj, e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            edges = self.edge_at(e.position().toPoint())
            if edges:
                self.start_resize(edges, e.globalPosition().toPoint())
                return
            if e.position().y() <= MINI_H + PAD:
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            else:
                self._drag_pos = None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._resize_edge and e.buttons() & Qt.LeftButton:
            g = QRect(self._resize_geo)
            d = e.globalPosition().toPoint() - self._resize_pos
            mw, mh = self.minimumWidth(), self.minimumHeight()
            if self._resize_edge & Qt.LeftEdge:
                g.setLeft(min(g.right() - mw, g.left() + d.x()))
            if self._resize_edge & Qt.RightEdge:
                g.setRight(max(g.left() + mw, g.right() + d.x()))
            if self._resize_edge & Qt.TopEdge:
                g.setTop(min(g.bottom() - mh, g.top() + d.y()))
            if self._resize_edge & Qt.BottomEdge:
                g.setBottom(max(g.top() + mh, g.bottom() + d.y()))
            self.setGeometry(g)
            return
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            return
        if not self._resize_edge:
            self.setCursor(self.cursor_for_edges(self.edge_at(pos)))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._resize_edge:
            self.releaseMouse()
        self._drag_pos = None
        self._resize_edge = None
        self._resize_geo = None
        self.setCursor(self.cursor_for_edges(self.edge_at(e.position().toPoint())))
        super().mouseReleaseEvent(e)


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("dailygrid.widget.v1")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Microsoft YaHei", 9))
    w = DailyGridWidget()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
