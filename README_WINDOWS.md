# Windows 运行指南

这是一个本地运行的 Flask 项目，不需要服务器。把完整项目发给对方后，对方只要在自己的 Windows 电脑上启动 `app.py`，再用浏览器访问本机地址就能使用。

## 先把这些文件一起发过去

建议直接把整个项目文件夹打包。至少要保留这些内容：

- `app.py`
- `card_vision.py`
- `templates/`
- `static/`
- `data/`
- `pic/`

## 1. 先尝试一键启动

双击项目里的：

```text
start_windows.bat
```

这个脚本会自动完成：

- 检查 Python
- 如果没有 Python，就用 `winget` 自动安装 Python 3.9
- 创建 `.venv` 虚拟环境
- 安装依赖
- 启动项目

## 2. 打开项目目录

如果双击窗口一闪而过，可以把项目解压到一个本地路径，比如：

```text
D:\ka_you\
```

然后打开 `cmd`，进入项目目录：

```bat
cd /d D:\ka_you
```

然后执行：

```bat
start_windows.bat
```

启动成功后，浏览器打开：

```text
http://127.0.0.1:5000
```

## 3. 如果提示没有 winget

`winget` 是 Windows 自带的软件安装工具。脚本需要它来自动安装 Python。

如果提示 `winget was not found`，打开 Microsoft Store，搜索并安装：

```text
App Installer
```

安装完后重新双击 `start_windows.bat`。

## 4. 手动启动方式

如果不想用一键脚本，也可以先手动安装 Python，然后执行下面几步。

### 创建虚拟环境

```bat
python -m venv .venv
```

如果系统里有 `py` 启动器，也可以：

```bat
py -3 -m venv .venv
```

### 激活虚拟环境

```bat
.venv\Scripts\activate
```

如果前面成功了，命令行前面会出现 `(.venv)`。

### 安装依赖

```bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 启动后端

```bat
python app.py
```

启动成功后，浏览器打开：

```text
http://127.0.0.1:5000
```

## 7. 第一次运行的说明

如果 `data/card_index.json` 已经在项目里，页面会直接可用。

如果没有这个文件，程序会自动根据 `pic/` 里的图片重建卡库。第一次启动可能会慢一点，这是正常的。

## 8. 常见问题

如果提示 `python 不是内部或外部命令`：

- 重新运行 `start_windows.bat`
- 脚本会尝试用 `winget` 自动安装 Python 3.9

如果提示 `winget was not found`：

- 打开 Microsoft Store
- 搜索并安装 `App Installer`
- 安装后重新运行 `start_windows.bat`

如果依赖安装失败：

- 先确认网络正常
- 再重新执行 `pip install -r requirements.txt`

如果页面能打开但识别很慢：

- 第一次加载 OCR 模型会慢一点
- 等它跑完再试一次

## 一句话版本

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

然后打开 `http://127.0.0.1:5000`
