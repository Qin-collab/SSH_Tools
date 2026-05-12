"""
i18n / l10n module for SSH Remote Connection Tool.

Auto-detects system language; supports manual override via
``set_language()`` or the ``--lang`` CLI argument.
"""

from __future__ import annotations

import locale
import sys

# ── language state ───────────────────────────────────────────────────────────
_current_lang: str = "en"


def _detect_system_lang() -> str:
    """Heuristic: return 'zh_CN' when the system locale is Chinese, else 'en'."""
    try:
        loc = locale.getdefaultlocale()
    except Exception:
        loc = None
    if loc and loc[0]:
        low = loc[0].lower()
        if low.startswith("zh"):
            return "zh_CN"
    return "en"


def set_language(lang: str) -> None:
    """Switch to *lang* (``'en'`` or ``'zh_CN'``)."""
    global _current_lang
    _current_lang = lang


def get_language() -> str:
    return _current_lang


def _(text: str, *args: object) -> str:
    """Return the translation of *text* in the current language.

    If *args* are supplied the translated (or original) string is
    formatted with ``str.format(*args)`` — use ``{}`` placeholders
    instead of f-string interpolation so that the lookup key stays
    static.

    Examples
    --------
    >>> set_language("zh_CN")
    >>> _("Connected")
    '已连接'
    >>> _("SSH error: {}", exc)
    'SSH 错误：…'
    """
    if _current_lang == "en":
        s = text
    else:
        s = _TRANSLATIONS.get(_current_lang, {}).get(text, text)
    if args:
        return s.format(*args)
    return s


# ═══════════════════════════════════════════════════════════════════════════════
# Translation dictionary (key = English template, value = Chinese translation)
# ═══════════════════════════════════════════════════════════════════════════════

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "zh_CN": {
        # ── Window titles ──────────────────────────────────────────────────
        "SSH Remote Connection Tool": "SSH 远程连接工具",
        "Saved Profiles": "已保存的配置",
        "About": "关于",
        "Validation": "验证",
        "Saved": "已保存",
        "Profiles": "配置",
        "Delete": "删除",
        "Select Private Key": "选择私钥",

        # ── ConnectDialog titles ──────────────────────────────────────────
        "SSH Connection": "SSH 连接",
        "Edit Profile": "编辑配置",

        # ── Welcome screen ─────────────────────────────────────────────────
        "Secure shell client with multi-tab sessions":
            "支持多标签会话的 SSH 安全外壳客户端",
        "Quick Connect": "快速连接",
        "or": "或",
        "+  New Connection": "+  新建连接",
        "📁  Saved Profiles": "📁  已保存的配置",
        "Recent Profiles": "最近使用的配置",
        "Ctrl+N  New  •  Ctrl+W  Close tab  •  Ctrl+Scroll  Zoom":
            "Ctrl+N 新建  •  Ctrl+W 关闭标签  •  Ctrl+滚轮 缩放",
        "user@host": "用户@主机",

        # ── Menu bar ───────────────────────────────────────────────────────
        "File": "文件",
        "New Connection...": "新建连接...",
        "Saved Profiles...": "已保存的配置...",
        "Exit": "退出",
        "Connection": "连接",
        "Help": "帮助",
        "(no saved profiles)": "（无已保存的配置）",
        "Language": "语言",
        "English": "English",
        "中文": "中文",

        # ── Toolbar ────────────────────────────────────────────────────────
        "+  New": "+  新建",
        "✕  Close Tab": "✕  关闭标签",
        "SFTP": "SFTP",
        "✕ Disconnect": "✕  断开连接",

        # ── Tab labels ─────────────────────────────────────────────────────
        "🏠 Home": "🏠 首页",

        # ── Terminal / shell messages ──────────────────────────────────────
        "Connected.": "已连接。",
        "Authentication failed.": "认证失败。",
        "Host key verification failed.": "主机密钥验证失败。",
        "SSH error: {}": "SSH 错误：{}",
        "Network error: {}": "网络错误：{}",
        "Error: {}": "错误：{}",
        "Connection closed.": "连接已关闭。",
        "Disconnected.": "已断开连接。",
        "Send error: {}": "发送错误：{}",
        "Connecting to {}@{}:{} ...": "正在连接到 {}@{}:{} ...",
        "Unable to load private key: {}": "无法加载私钥：{}",
        "Key file not found: {}": "密钥文件未找到：{}",

        # ── Status bar messages ────────────────────────────────────────────
        "Connected": "已连接",
        "Auth failed": "认证失败",
        "Bad host key": "主机密钥错误",
        "SSH error": "SSH 错误",
        "Key not found": "密钥未找到",
        "Network error": "网络错误",
        "Error": "错误",
        "Disconnected": "已断开",
        "Welcome — start a new connection or quick-connect":
            "欢迎 — 新建连接或快速连接",
        "Connected to {}": "已连接到 {}",
        "Connecting to {}...": "正在连接到 {}...",
        "Tab closed.": "标签已关闭。",

        # ── SFTP browser ───────────────────────────────────────────────────
        "📂 SFTP Browser": "📂 SFTP 文件浏览器",
        "Go": "前往",
        "Name": "名称",
        "Size": "大小",
        "Type": "类型",
        "Modified": "修改时间",
        "SFTP Error": "SFTP 错误",
        "Downloaded → {}": "已下载 → {}",
        "Uploaded → {}": "已上传 → {}",

        # ── Connect dialog ─────────────────────────────────────────────────
        "Connection Settings": "连接设置",
        "Profile Name:": "配置名称：",
        "Host:": "主机：",
        "Port:": "端口：",
        "Username:": "用户名：",
        "Auth:": "认证方式：",
        "Password": "密码",
        "Key File": "密钥文件",
        "Password:": "密码：",
        "Key File:": "密钥文件：",
        "Browse": "浏览",
        "Passphrase:": "密钥密码：",
        "Cancel": "取消",
        "Save Profile": "保存配置",
        "Connect": "连接",

        # ── Validation / dialogs ───────────────────────────────────────────
        "Host is required.": "主机不能为空。",
        "Username is required.": "用户名不能为空。",
        "Profile '{}' saved.": "配置 '{}' 已保存。",
        "No saved profiles.": "无已保存的配置。",
        "Delete this profile?": "删除此配置？",

        # ── Context menu ───────────────────────────────────────────────────
        "Copy": "复制",
        "Select All": "全选",

        # ── About dialog ───────────────────────────────────────────────────
        "SSH Remote Connection Tool\n\n"
        "Built with Python, tkinter, and paramiko.\n"
        "Dark theme • ANSI / 256-colour • Multi-tab • SFTP":
            "SSH 远程连接工具\n\n"
            "基于 Python、tkinter 和 paramiko 构建。\n"
            "暗色主题 • ANSI / 256色 • 多标签 • SFTP",

        # ── Session tab labels ─────────────────────────────────────────────
        " (disconnected)": "（已断开）",
        " ✕": " ✕",

        # ── Language switch ────────────────────────────────────────────────
        "Language changed to {}. Please restart the application for all changes to take effect.":
            "语言已切换为 {}。请重启应用程序以使所有更改生效。",

        # ── Reconnect ──────────────────────────────────────────────────────
        "Reconnecting in {}s...": "{} 秒后重新连接...",
    }
}


# ── auto-detect on import ────────────────────────────────────────────────────
if _current_lang == "en":
    _current_lang = _detect_system_lang()

# ── allow CLI override ───────────────────────────────────────────────────────
if "--lang" in sys.argv:
    try:
        idx = sys.argv.index("--lang")
        lang = sys.argv[idx + 1]
        if lang in ("en", "zh_CN"):
            _current_lang = lang
    except (IndexError, ValueError):
        pass
