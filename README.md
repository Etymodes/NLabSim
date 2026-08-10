# NLabSim

NLabSim（NeuroLab Simulation）是一个本地 Qt 桌面应用，用来集中管理神经工程相关仿真项目、实验参数、运行记录与结果可视化。

首版采用 Python 3.11+ 与 PySide6/Qt Widgets，不使用网页、WebView、Electron 或数据库。数据保存在当前 Windows 用户的 `%LOCALAPPDATA%\NLabSim\data.json`。

## 当前功能

- 欢迎页 → 项目管理 → 项目操作。
- 项目概览、实验记录、参数调整、Qt 原生结果图。
- 新增实验记录，本地 JSON 原子保存，JSON 导入与导出。
- 数据文件损坏时保留 `.corrupt-时间戳.json` 副本并恢复初始数据。
- 内置微泡双频超声项目的冒烟测试与 20 高频周期收敛验收结果。
- 为 k-Wave 1.4.1 与 Proteus-kWave 1.3 预留项目条目；尚未伪装成可直接运行 MATLAB 的浏览器按钮。

## 本地运行

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e .
& .\.venv\Scripts\python.exe -m nlabsim
```

## 验证

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
& .\.venv\Scripts\python.exe -m compileall -q nlabsim tests scripts
```

当前测试包含 9 项模型/存储测试和 9 项安装器/Git 状态回归测试，其中覆盖 Windows CRLF 空分支识别、Python 原生参数排雷、v0.1.5 中断提交的精确升级边界与构建缓存排除。Augusta 的首次空仓库初始化、本地构建、GitHub 推送和桌面快捷方式创建由 `scripts/Setup-Augusta.ps1` 负责。安装器不再通过 Windows PowerShell 向 Python 传递内联 `-c` 源码；解释器版本读取使用 `--version`，Qt 冒烟运行受跟踪的 `scripts/qt_smoke.py`。引导包会完成依赖安装、测试、Qt offscreen 建窗和快捷方式反读，输出 `NLABSIM_LOCAL_SETUP=PASS` 后才检查并推送空远端 `main`；仓库一旦存在正常 upstream，脚本只做安全的快进拉取和构建，不覆盖本地修改，也不强推或合并竞态产生的无关根提交。
