# ScreenPin

一个基于 Python 开发、运行于 Windows 的截图贴图工具原型项目。

当前项目目标是实现一套类似高频截图工具的核心体验，包括：

- 全局快捷键截图
- 区域选择截图
- 复制到剪贴板
- 保存为图片
- 桌面贴图置顶显示
- 基础标注能力

## 当前状态

本项目目前已经从最初的原型框架发展为一个功能基本完备的截图贴图工具，实现了主链路闭环。

已完成的核心能力：
- 全局快捷键唤起（默认 `Ctrl+Alt+A`）
- 截图区域选择（支持多屏）
- 截原位标注（矩形、椭圆、箭头、自由画笔、可编辑文字）
- 工具栏智能吸附，支持颜色、线宽调整和撤销（`Ctrl+Z`）
- 贴图置顶窗口（带阴影、支持拖拽缩放、右键美化菜单）
- Windows 系统托盘驻留与系统原生菜单
- 一键打包为独立的 `exe` 执行文件

## 技术栈

- Python 3.11+
- PySide6
- Pillow
- mss
- pywin32

## 目录结构

```text
snipaste/
├─ docs/
├─ src/
│  └─ screenpin/
│     ├─ __init__.py
│     ├─ app.py
│     ├─ capture.py
│     ├─ config.py
│     ├─ hotkey.py
│     ├─ main.py
│     └─ tray.py
├─ REQUIREMENTS.md
├─ README.md
└─ pyproject.toml
```

## 快速开始

### 1. 创建虚拟环境

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. 安装依赖

```powershell
pip install -e .
```

### 3. 开发运行

```powershell
python -m screenpin.main
```

### 4. 打包为 EXE

项目已配置好 PyInstaller 打包配置：
```powershell
python -m PyInstaller screenpin.spec
```
生成的独立执行文件位于 `dist/ScreenPin.exe`。

## 当前架构说明

代码模块说明：

- `app.py`: 应用主控制器，负责调度各个模块。
- `capture.py`: 封装 mss 与剪贴板操作，处理图像获取。
- `editor.py`: 截图后的核心编辑器，处理标注、工具栏渲染和文本输入。
- `pin_window.py`: 桌面贴图窗口，处理缩放、右键菜单等独立逻辑。
- `tray.py`: 系统托盘图标及原生菜单支持。
- `overlay.py`: 全屏截图遮罩及选区划分。
- `hotkey.py`: 调用 Windows 原生 API 注册全局快捷键。
- `config.py`: 用户配置管理。

## 下一步建议

当前阶段已满足基础办公诉求，如需继续深化可考虑：

1. 添加局部放大镜（辅助高精度选区）
2. 增加序号标注工具
3. 增加马赛克/模糊标注
4. 支持长截图/滚动截图
5. 实现完整的设置控制面板（可视化调节快捷键和保存路径）

## 说明

这是一个旨在还原 Snipaste 核心交互体验的开源项目练习，重点在于验证 Python 构建现代化桌面截图工具的可用性与效率。
