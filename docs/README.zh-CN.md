# FlickerTrace 中文说明

FlickerTrace 把普通手机的慢动作视频或亮度 CSV 转成**明确标注混叠风险**的灯光闪烁证据包。
它不是“看见条纹就报一个 PWM 数字”的应用：报告会同时保留观测频率、调制度、频谱信噪比、
采集置信度、可能产生相同采样峰值的高频候选、输入哈希和完整性清单。

## 为什么值得做

很多人会用 120/240/480 FPS 慢动作检查 LED、屏幕或摄影灯，但相机看到的频率不一定是光源
真实频率。例如 310 Hz 光源以 240 FPS 采样时，会折叠成 70 Hz。自动曝光、滚动快门、过曝、
画面移动和视频容器的错误 FPS 元数据还会继续增加不确定性。

截至 2026-08-08 的 GitHub 检索中，最接近的开源方案分别依赖自制光电传感器、事件相机与 ROS、
MATLAB 仿真、合成信号，或只做视频去闪。没有找到同时覆盖“普通手机视频 → 自动 ROI → 混叠
候选 → 置信度 → 可校验 HTML/JSON/CSV 证据包 → 基线回归门”的成熟仓库。详细检索词、竞品与
边界见 [research.md](research.md)。检索不能证明绝对无人实现，因此项目只对这一功能组合和检索
日期作差异化声明。

## 安装与最小验收

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"

flickertrace simulate example.csv --source-hz 310 --sample-rate 240 --duration 3
flickertrace analyze example.csv --output evidence
flickertrace verify evidence
```

预期看到约 `70.00 Hz` 的高置信度**观测峰值**，并在 `report.json` 与 `report.html` 的混叠候选中
看到 `310 Hz`。证据目录包含：

```text
evidence/
├── report.html
├── report.json
├── trace.csv
├── spectrum.csv
└── SHA256SUMS
```

分析手机视频：

```bash
flickertrace analyze lamp-240fps.mp4 --fps 240 --roi auto --output lamp-report
```

如果容器中的 FPS 已经是真实采样率，可以省略 `--fps`。很多慢动作视频保存的是播放帧率而不是
传感器采样率，因此必须先阅读 [capture-guide.md](capture-guide.md)。

## 真实功能

- OpenCV 视频解码，支持 FPS 覆盖、抽帧、手动 ROI 和 4×4 自动 ROI 评分；
- CSV/TSV 的 `time_s,luma` 或 `frame,luma` 输入；
- 线性去趋势、Hann 窗、FFT、对数抛物线峰值插值、频谱峰、稳健调制度与 RMS 调制度；
- 按 `n × 采样率 ± 观测峰值` 枚举混叠候选；
- 按 SNR、时长、周期数、时间戳抖动、削顶、分段稳定性和 Nyquist 距离评分；
- 无脚本离线 HTML、JSON、原始轨迹、频谱和 SHA-256 清单；
- 可用于 CI 的基线对比和稳定退出码；
- 固定种子的模拟数据及真值 sidecar；
- Windows/macOS/Linux CI、wheel/sdist 和确定性示例制品。

## 不能做什么

手机视频不是校准光度计。FlickerTrace 不会从手机视频宣称 IEEE 1789 合规，也不计算 PstLM 或
SVM，不提供医学或安全结论。需要认证结论时，请使用合适的高速光电传感器、校准采集链和对应
标准流程。算法和局限见 [methodology.md](methodology.md)。

## 完整验收与修复

```bash
python scripts/verify.py
python scripts/package_release.py
python -m flickertrace analyze examples/alias-310hz-at-240fps.csv --output examples/generated --force
python -m flickertrace verify examples/generated
```

任何一步失败都不要跳过。按 [troubleshooting.md](troubleshooting.md) 先修复最小失败命令，再从
头运行 `python scripts/verify.py`。
