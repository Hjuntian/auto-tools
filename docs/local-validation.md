# 本地验收记录

日期：2026-12-06。输入文档：根目录 `ozon-automation-pipeline.md` v3.0；原目录仅有该文档，无已有代码。用户补充：从当前 VS Code 窗口完成打包，使用 `Hjuntian/auto-tools`，修图统一 3:4。

## 已实现

核心数据模型与默认策略、CSV/XLSX 脏数据导入、多格式表头绑定记忆、规则过滤、多物流和双利润定价、文本增强与估重接口、OCR 分流与数字单位保护、俄文排版和尺寸卡、图片质检/重试/缓存、S3 与 Ozon 协议适配、完整报告与模板导出、可插拔阶段 DAG、目录监听、三页 PySide6 源码、常用参数表单与高级 JSON 同步、启动脚本和 Windows CI/安装器配置。

对原文的必要调整：

- 白名单只豁免所匹配文字；禁止一个通用“支架”放行其他带电、液体、侵权风险。
- 不用“14+”改标题替代真实资质核实。
- 缺数据保留未知；无模型时不编造重量、无尺寸时不编造尺寸图。
- 缺重量的估算必须发生在精确定价前；此时复用同一次增强结果，并强制人工实测。
- 离线图为示意，纯规则俄语标题为占位，演示工作簿不可直接上架。
- 西里尔字体使用本机已有的 DejaVu Sans，随附许可，替代文档的可选 Montserrat / PT Sans。
- 用户补充优先于原文的方图规格：成品图统一为 1728×2304（3:4），原图先等比补白后 OCR，生成和译制结果统一尺寸；不裁切或拉伸，旧方图缓存失效。
- 新增 VS Code 默认构建任务和仅用标准库的构建脚本，连接指定仓库，精确匹配源码提交及构建请求，验证成功任务后取回安装包并保存哈希回执。脚本不会把某个“最新构建”误当成本次结果。

## 本机环境限制

系统 `/usr/bin/python3` 为 3.9，低于项目要求。项目 `.venv` 使用本机 Miniconda Python 3.14 创建，复用现有 pydantic/httpx/Pillow，并从本机已安装运行时复制纯 Python 的 openpyxl/et_xmlfile 到虚拟环境，以完成核心测试；未修改原有环境。

终端无法解析 `pypi.org`，安装依赖失败；未获取 PySide6、pytest、boto3、watchdog 和 PyInstaller。S3 适配器在实际使用时延迟导入 boto3；文件夹监听使用标准库稳定性轮询，因此核心测试和离线演示可运行。完整桌面环境仍需在可访问 PyPI 的终端执行 `./setup.command`。

## 验证证据

- `python -m unittest discover -s tests -v`：81 项测试，78 项通过，3 项 GUI 冒烟测试因缺少 PySide6 明确跳过，不计为已通过；完整结果见同目录 `test-results.txt`。本机未执行 pytest 命令。首次连接用真实本地 Git 仓库验证元数据移入后源码和 README 不被覆盖；GitHub 服务调用仍为模拟。
- `python -m compileall -q app scripts tests`：源码编译检查。
- `zsh -n setup.command start.command demo.command`：Mac 启动脚本语法检查。
- 无网络、无依赖安装模式的 editable 安装与 wheel 构建通过；检查 wheel 包含默认策略、西里尔字体与许可。不代表依赖齐全或 Windows 桌面包已构建。
- 22 条生成样本完整离线运行：8 `review`、12 `rejected`、2 `pricing_fail`、0 `ready`、0 `error`。8 组本地图像各含主图、场景图、俄文尺寸图；零通过项符合演示不可上架的放行条件。
- 图片已目视检查：俄文标题、长宽高及包装重量可正常显示，数字未改变。
- 模拟完整云端链路：注入文本/视觉/图像/图床 Provider，仅正常商品成为 `ready` 并导出 HTTPS 图片 URL；非真实服务验收。
- Ozon/S3/图像/文本适配器通过 MockTransport 或注入客户端验证，无真实建品或云端付费调用。

## 尚未验收

PySide6 窗口实际运行及交互、3–5 个真实商品的云端完整链路、真实 Ozon 类目模板必填属性与账户建品结果、Windows 构建流水线和全新 Windows 安装/卸载均未验证。此版本不能宣称文档四阶段全部验收完成。

已确认 GitHub 仓库 `Hjuntian/auto-tools` 的 main 分支存在且当前仅有初始 README。读取仓库及用户权限成功；尝试上传第一个源码资源时，GitHub Git Blob API 返回 `403 Resource not accessible by integration`。因此本次未修改远程仓库，也未触发真实 Windows 构建或取得 `.exe`。VS Code 任务会改用 GitHub CLI 的用户登录授权完成后续上传、构建与下载。该端到端流程仍需在用户的 VS Code 终端首次登录后验证，不能用本地模拟测试代替。

用户后续提供本地代理 `127.0.0.1:17891`。已写入仅项目使用、Git 忽略的 `.local-data/build-network.json`，并提供 `network` 诊断与 `--proxy` 临时覆盖；仅传递给打包进程及其子进程，不修改系统配置。已验证代理地址解析、环境继承和 DNS/连接拒绝/超时/证书/HTTP 限流诊断。代理的真实可达性尚未确认，需以用户 VS Code 终端诊断结果为准。

云接口、模型和 Ozon 属性存在账户/品类差异，实际接入需填入真实资料。像素质检与 OCR 检查不能证明商品形状、颜色及配件完全一致，正式批量使用前需做文档要求的真实商品验收。
