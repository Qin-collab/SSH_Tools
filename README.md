# SSH Tools

基于 Python + tkinter + paramiko 的 SSH 远程连接图形客户端，支持暗色主题、多标签会话、SFTP 文件管理及中英文双语界面。

## 功能

- **SSH 终端** — 交互式 Shell，支持 ANSI 颜色 / 样式 / 256 色渲染
- **多标签会话** — 同时管理多个连接，一键切换或关闭
- **SFTP 文件浏览器** — 上传、下载，树形目录浏览
- **连接配置** — 密码或私钥认证，配置文件保存 / 加载（JSON）
- **暗色主题** — Catppuccin Mocha 风格，护眼舒适
- **中英文双语** — 自动检测系统语言，支持 `--lang` 手动切换
- **终端操作** — 滚动缓冲区、字体缩放（Ctrl+滚轮）、窗口大小自适应
- **单文件 EXE** — PyInstaller 打包，解压即用

## 快速开始

### 方式一：直接运行 EXE（Windows）

从 [Releases](../../releases) 下载 `SSHTools.exe`，双击运行。

```bash
# 强制中文
SSHTools.exe --lang zh_CN

# 强制英文
SSHTools.exe --lang en
```

### 方式二：从源码运行

```bash
# 克隆仓库
git clone <repo-url>
cd SSH_Tools

# 安装依赖
pip install -r requirements.txt

# 启动
python ssh_gui.py
```

## 从源码构建 EXE

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name SSHTools --hidden-import i18n --hidden-import paramiko ssh_gui.py
```

构建产物位于 `dist/SSHTools.exe`。

## 项目结构

```
SSH_Tools/
├── ssh_gui.py          # 主程序（GUI + SSH 客户端）
├── i18n.py             # 国际化模块（中英文翻译）
├── requirements.txt    # Python 依赖
├── SSHTools.spec       # PyInstaller 规格文件
├── _syntax_check.py    # 语法检查脚本
└── dist/
    └── SSHTools.exe    # 打包后的可执行文件
```

## 依赖

| 包 | 用途 |
|---|------|
| [paramiko](https://www.paramiko.org/) ≥ 3.0 | SSH 协议实现 |
| tkinter | GUI 框架（Python 自带） |

## 快捷键

| 快捷键 | 操作 |
|--------|------|
| `Ctrl + N` | 新建连接 |
| `Ctrl + W` | 关闭当前标签 |
| `Ctrl + 滚轮` | 缩放终端字体 |
| `Ctrl + C` | 复制选中文本 |

## 配置文件

连接配置保存在 `%USERPROFILE%\.ssh_gui_profiles.json`，可手动编辑或通过程序界面管理。

## License

MIT
