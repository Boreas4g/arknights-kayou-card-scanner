# 明日方舟卡游联动拆卡识别工具

这是一个本地运行的拆卡记录工具，用来识别「明日方舟 x 卡游」联动卡片。上传一张拆卡照片后，程序会自动识别照片里的卡片，记录已拥有数量，并在网页里展示卡库、稀有度、编号和识别结果。

项目不需要部署服务器。它是一个本地 Flask Web 应用，启动后在浏览器访问 `http://127.0.0.1:5000` 使用。

## 主要功能

- 上传拆卡照片，自动识别照片中的卡片。
- 自动统计每张卡的拥有数量。
- 展示完整卡库、已拥有种类、已拥有总数。
- 支持按名称或编号搜索。
- 支持按稀有度筛选。
- 支持只看已拥有卡片。
- 支持清空当前数量记录。
- 支持重新构建卡库。
- 识别后生成带框标注图，方便检查识别结果。

## 一键运行脚本

项目里提供了 Windows 一键启动脚本：

```text
start_windows.bat
```

这个脚本负责：

1. 检查电脑里有没有 Python。
2. 如果没有 Python，就通过 `winget` 自动安装 `Python 3.9`。
3. 创建项目专用虚拟环境 `.venv`。
4. 安装 `requirements.txt` 里的依赖。
5. 启动 Flask 后端。
6. 提示用户打开 `http://127.0.0.1:5000`。

对方拿到项目后，正常情况下只需要双击 `start_windows.bat`。

## Windows 从零开始运行

### 方式一：一键启动

1. 下载或克隆本项目。
2. 解压到本地目录，例如：

```text
D:\arknights-card-scanner\
```

3. 双击：

```text
start_windows.bat
```

4. 等命令行窗口安装依赖并启动项目。
5. 浏览器打开：

```text
http://127.0.0.1:5000
```

第一次运行需要安装 Python 和依赖，时间会久一点。后续再次运行会快很多。

### 如果双击窗口一闪而过

在项目文件夹的地址栏输入 `cmd`，回车打开命令行，然后运行：

```bat
start_windows.bat
```

这样可以看到具体报错。

### 如果提示没有 winget

脚本会用 `winget` 自动安装 Python。`winget` 通常随 Windows 10/11 自带。

如果提示：

```text
winget was not found on this computer.
```

请打开 Microsoft Store，搜索并安装：

```text
App Installer
```

安装完成后重新运行 `start_windows.bat`。

## 手动运行

如果你已经有 Python，也可以手动运行。

建议 Python 版本：

```text
Python 3.9+
```

进入项目目录：

```bat
cd /d D:\arknights-card-scanner
```

创建虚拟环境：

```bat
python -m venv .venv
```

激活虚拟环境：

```bat
.venv\Scripts\activate
```

安装依赖：

```bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

启动项目：

```bat
python app.py
```

浏览器访问：

```text
http://127.0.0.1:5000
```

## 项目结构

```text
.
├── app.py                    # Flask 后端入口，提供网页和 API
├── card_vision.py            # 卡片检测、OCR、特征匹配、库存读写逻辑
├── requirements.txt          # Python 依赖
├── start_windows.bat         # Windows 一键启动脚本
├── README_WINDOWS.md         # Windows 运行说明
├── scripts/
│   └── build_card_library.py # 手动重建卡库脚本
├── templates/
│   └── index.html            # 页面模板
├── static/
│   ├── app.js                # 前端交互逻辑
│   └── style.css             # 页面样式
├── pic/                      # 原始卡片图，用于构建卡库
└── data/
    ├── cards/                # 从原始图中裁切出的单卡图片
    ├── uploads/              # 用户上传图片和标注结果
    ├── card_index.json       # 卡库索引
    └── inventory.json        # 已拥有数量记录
```

## 代码原理

### 1. Flask 本地 Web 应用

`app.py` 启动一个 Flask 服务：

- `/` 返回网页。
- `/api/inventory` 返回卡库和当前拥有数量。
- `/api/scan` 接收上传图片并识别卡片。
- `/api/inventory/reset` 清空数量记录。
- `/api/library/rebuild` 重新构建卡库。
- `/cards/<filename>` 返回卡库图片。
- `/uploads/<filename>` 返回上传图片和识别标注图。

默认监听：

```python
127.0.0.1:5000
```

所以它只在本机访问，不会暴露到公网。

### 2. 卡库构建

`card_vision.py` 会从 `pic/` 里的原始图片中提取卡片：

1. 使用 OpenCV 根据颜色块和边缘检测找到可能的卡片区域。
2. 使用 RapidOCR 读取卡片附近的文字。
3. 从文字中解析卡片编号，例如 `ARK01-SSR-001`。
4. 裁切单张卡图，保存到 `data/cards/`。
5. 生成卡库索引 `data/card_index.json`。

如果 `data/card_index.json` 不存在，启动项目时会自动构建卡库。

也可以手动重建：

```bat
python scripts\build_card_library.py
```

或者在网页中点击“重建卡库”。

### 3. 上传图片识别

用户上传拆卡照片后，后端会：

1. 保存原图到 `data/uploads/`。
2. 检测照片中的卡片区域。
3. 对每个候选区域裁切小图。
4. 用 ORB 特征和卡库模板做匹配。
5. 如果区域匹配数量较少，会额外使用 SIFT + Homography 在整张图上做补充识别。
6. 对重复框做抑制，避免同一张卡重复计数。
7. 更新 `data/inventory.json`。
8. 生成一张带识别框和置信度的标注图。

### 4. 前端展示

`static/app.js` 负责调用后端 API，并在页面上展示：

- 卡库总数。
- 已拥有种类。
- 已拥有总数。
- 每张卡的图片、名称、编号、数量。
- 上传识别后的标注图和识别列表。

## 数据说明

本项目的数据主要保存在 `data/` 目录：

- `data/card_index.json`：卡库索引。
- `data/inventory.json`：拥有数量。
- `data/cards/`：卡库单卡图片。
- `data/uploads/`：上传图片和识别结果图。

如果想重置拥有数量，可以在网页点击“清空数量”，或者删除 `data/inventory.json` 后重新运行。

## 依赖

主要依赖：

- Flask：本地 Web 服务。
- OpenCV：图像处理、区域检测、特征匹配。
- NumPy：图像矩阵计算。
- RapidOCR ONNXRuntime：识别原始卡图中的文字，用于构建卡库。

完整依赖见：

```text
requirements.txt
```

## 注意事项

- 第一次运行可能会慢，因为需要安装依赖或初始化 OCR。
- 上传图片越清晰，识别效果越好。
- 如果卡片反光严重、遮挡严重、角度过大，识别准确率会下降。
- 如果卡库索引缺失，程序会尝试从 `pic/` 重新构建卡库。
- 当前项目默认只用于本机访问，不需要公网服务器。

## 上传 GitHub 前建议忽略的文件

建议不要上传本机虚拟环境和缓存文件：

```text
.venv/
__pycache__/
*.pyc
data/uploads/
tmp_*.png
```

其中 `data/uploads/` 是用户运行过程中产生的上传图片和标注结果，通常不需要提交。
