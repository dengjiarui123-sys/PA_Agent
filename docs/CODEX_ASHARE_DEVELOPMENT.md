# A 股日线与 Codex CLI 原型开发记录

日期：2026-12-03。目标：复用 PA Agent 两阶段分析，增加正式 Codex CLI 后端，开放已有 A 股数据源。属于分析辅助原型，不提供自动下单或收益保证。

## 使用

双击仓库根目录 `start-codex.cmd`。首次无配置时，启动器创建 Codex CLI、A 股、600519、日线配置；已有配置保持不变。在「AI 模型」设置点击「使用本机 Codex CLI」，保存；行情选择「A股（专属数据源）」和 `1d`，手动提交分析。默认不开启持续跟踪，以免连续消耗额度。

模型字段 `codex-cli` 使用 CLI 自身默认模型；`codex-cli/<模型名>` 显式指定账户可用模型。这里不是 OpenAI API 的模型名直填模式，不需要 API Key 或 Base URL。CLI 需先通过 `codex login` 登录。桌面安装未配置 PATH 时，适配器尝试发现 WindowsApps 中的 Codex；也可用环境变量 `PA_AGENT_CODEX_PATH` 指定可执行文件完整路径。

## 实现

- `ai/codex_client.py`：stdin 传入有序消息，临时目录执行官方 `codex exec`，通过最终输出文件获得结果，通过 JSONL 取得使用量。
- 使用 read-only、ephemeral、ignore-user-config、ignore-rules；不复制或读取其他应用登录令牌。忽略用户 config 意味着不继承自定义模型提供商、MCP 等配置。登录仍由 CLI 管理。
- 提示要求模型仅分析所给数据、不调用工具；这不是操作系统级“无工具”保证。read-only 也不是文件读取隔离机制。
- 第一版完成后一次性返回正文，不提供逐 token 文本或推理流。Thinking / Reasoning Effort / Context Window 控件目前不映射至 CLI，以 CLI 默认行为为准。
- `client_factory.py` 增加路由；模型设置新增选择按钮、免密钥校验、清除旧 API 地址与备用链。应用启动与两阶段/追问流程避免自动改用其他提供商。
- `data/factory.py` 开放已有 A 股入口。保持原有 MT5 默认，专用启动器仅在不存在配置时选择 A 股。
- Windows 子进程隐藏运行；取消/超时终止子进程树；空结果和失败退出不作为有效分析返回。

## 验证记录

- Python 3.11.16，Codex CLI 0.171.0-alpha.13.2，Qt 无界面测试。
- 45 项针对性回归通过：客户端、超时、缺失 CLI、失败/空结果、设置保存、GUI 按钮、数据源工厂、旧模型路由和备用链。
- 官方 CLI 登录状态：ChatGPT 已登录。真实适配器最小 JSON 请求成功；CLI 报告总 token 18332，包含智能体上下文开销，不能按用户提示字数估算费用或额度。
- 尚未完成真实股票两阶段分析、全量测试、交易日历正确性或历史收益验证。
- 部署目录 E:\AI_Tool\PA_Agent 已通过 Qt offscreen 启动检查：主窗口构建成功，事件循环运行 3 秒后正常退出（exit 0）。首次专用配置已创建。该检查不等同于行情或两阶段模型分析验收。
- 可手动运行 `.venv\Scripts\python.exe -m scripts.smoke_codex` 再验证，注意会消耗账户额度。

## 已知局限与后续

### 桌面启动找不到 CLI 的修复

用户实际双击启动出现 `Codex CLI not found`。此前测试进程 PATH 包含 Codex，未覆盖普通桌面环境；WindowsApps 目录枚举也可能被权限限制。已改为在 PATH 缺失时通过当前用户的 `Get-AppxPackage -Name OpenAI.Codex` 查询安装位置，再检查可执行文件。部署目录实测屏蔽 PATH 查询后仍能定位 CLI；新增对应回归测试。更新后必须退出旧进程并重新启动。

A 股专属行情已有复权与备用源；默认前复权。行情连接是否可用需在本机网络实测。既有交易日辅助函数主要按星期/时间判定，节假日合成 K 线需进一步修复。现有涨跌停标签不是成交约束；没有完整 T+1、可卖数量与交易成本模拟。经验库和历史回放还需要时间隔离。

首版建议先验证少数股票日线，不启用连续扫描。Codex 登录成功不等于无限调用；额度、速度和模型可用性取决于账户。后续优先补真实行情端到端测试、节假日日历与历史回放，再评估 AI 信号是否有统计价值。

## 本机开发与部署

开发副本位于 `D:\QuantTest\PA_Agent`，交付目标 `E:\AI_Tool\PA_Agent`。只同步本次变更的源码、测试和文档，不覆盖用户配置、密钥、历史记录或 Git 元数据。Python 基础解释器安装在 `D:\QuantTest\.python`；虚拟环境依赖该目录，勿删除。首次依赖安装在独立虚拟环境完成。
