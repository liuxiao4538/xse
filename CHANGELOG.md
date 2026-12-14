# 更新日志

本项目版本迭代记录，按「新增 / 更改 / 删除 / 修复」分类。

## [v0.2.0] - 2026-12-14

### 新增（Added）
- `games/nier/spec.json`：尼尔机械纪元跨平台存档定义（PC/Xbox 双平台签名、`-8` 偏移映射、5 个可靠字段、章节黑名单、校验和占位）
- `formats/binary_spec.py`：二进制 spec 适配器——签名命中走预置偏移读取、定长写值（UTF-16 补零不增删字节）
- `contrast/align.py`：降级校准模块——全局平移对齐、骨架相似度、结构指纹定位，产出候选报告供人工确认
- `core/checksum.py`：可插拔校验和钩子 `register()` / `reseal()`，未注册时直通并告警
- `tests/test_c_plan.py`、`tests/contrast_test.py`：C 方案端到端测试 + 对比度校准脚本
- `samples/nier/SlotData_0_PC_Steam.dat`：真实 Steam 版样本（本地样本，被 `.gitignore` 排除，不入库）

### 更改（Changed）
- `web/session.py`：打开存档优先尝试 spec 快路径；写回按 spec 决定定长；校验和未逆向时返回告警
- `core/spec.py`：识别 `adapter=binary_spec`，避免将二进制字段当成 path 型解析
- 仓库名 `xsa-save-editor` → `xse`，简介更新为「XSE (xbox-save-editor) - 通用游戏存档编辑内核（本地 Web）」

### 删除（Removed）
- 无

### 修复（Fixed）
- `contrast` 的 `net_shift` 曾重复叠加平台 shift 误算为 0 → 改用滑窗结果本身（`k=-8`）
- M1 回归：`same_len` 默认值错误破坏 JSON 不定长写回 → 改为仅二进制 spec 定长
- M1 回归：校验告警三元表达式先访问了 `None` 的 `bspec` → 加空值判断

### 已知限制（Unverified）
- 尼尔校验和/绑定 ID 未逆向：写回直通、界面告警，需实机验证是否拒载
- 跨玩家不同进度的降级校准：指纹非唯一命中，仅作定位建议，不自动写值

## [v0.1.0] - 2026-12-14

### 新增（Added）
- M1 通用存档编辑内核（Web 版）：格式探测、分层解包、校验和、安全写回
- JSON / XML / INI / 文本 / SQLite 适配器
- Flask 后端 + 浏览器界面，关闭命令行窗口优雅退出解除占用
