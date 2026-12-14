# XSA — Xbox Save Archive（通用存档编辑内核）

面向 Xbox / Game Pass 存档，但**编辑逻辑以 PC 存档体系为准**的通用存档编辑器。M1 阶段先做"通用格式层"：JSON / XML / INI / 文本 / SQLite + 分层解包 + 安全写回。

## 设计原则

- **通用引擎 + 游戏配置**：引擎负责探测/解包/编辑/写回；每款游戏的字段含义放配置（`games/`），不写死在代码里
- **编辑不长期持有文件句柄**：读入内存即关闭；写回走临时文件 + `fsync` + `os.replace` 原子替换
- **强制备份 + 回读校验**：每次写入前备份；写完回读验证，失败即回滚
- **单机离线**：不碰在线/反作弊；疑似加密且无密钥时明确停止

## 运行

```bash
pip install -r requirements.txt
python main.py            # 启动本地服务(:8765)并自动打开浏览器
```

关闭命令行窗口即优雅退出并解除对存档的占用。

## 结构

```
core/      探测 / 解包 / 校验 / 写回 / 格式定义加载
formats/   JSON / XML / INI / 文本 / SQLite 适配器
web/       Flask 后端 + 浏览器界面
games/     游戏/格式配置（spec）
_backup/   备份（gitignore）
tests/     合成样本测试
```

## 状态

- [x] M1 通用格式层（进行中）
- [ ] M2 Unreal GVAS / Unity
- [ ] M3 Xbox 容器层（manifest + atoms）
- [ ] M4 样本→配置逆向流水线
- [ ] M5 尼尔机械纪元样板
