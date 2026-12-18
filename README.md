# Steam Price Intelligence

**中文** | [日本語](README.ja.md) | [English](README.en.md)

一个本地运行的 Steam 价格查询工具：按游戏名称、AppID 或公开心愿单查询不同地区的当前价格。配合具备联网能力的 AI，可按需核对 SteamDB 公开页面上记录的历史最低价。

## 手动启动

需要 Python 3.10+，不需要安装第三方 Python 包：

```bash
git clone https://github.com/ParadoXaiClub/steam-price-intelligence.git
cd steam-price-intelligence
python3 app.py
```

在同一台电脑访问 `http://127.0.0.1:8000`。按 Ctrl+C 停止。默认数据库为 `steam_prices.sqlite3`；可用 `SPI_DATABASE` 指定路径、`SPI_PORT` 指定端口。服务默认只监听本机，未提供登录鉴权或跨站请求防护，不要直接暴露到公网。云电脑上的 `127.0.0.1` 指云电脑本身；远程访问需由使用者自行选择安全的访问方式。

## 目前支持

- Steam Store 当前价格：名称、AppID、批量名单，多地区比较；默认缓存 15 分钟，可手动刷新。搜索名称可能出现多个结果，批量名称使用第一条搜索结果，请核对版本。
- 公开 Steam 心愿单：输入 SteamID64，不需要 Steam 密码、Cookie 或 API Key。Steam 右上角账户名称 → 账户明细，可找到 17 位 Steam ID。个人资料和游戏详情通常需公开；这可能同时公开游戏库与成就。无法读取私人心愿单。Steam ID 不存入数据库或本程序访问日志。
- 本地跟踪列表、目标价格和折扣条件、手动刷新、CSV / Excel 导出。目标价格使用 Steam API 最小货币单位，例如 JPY 显示 1 日元在接口中为 100。
- 本地只记录使用本工具后的价格快照，无法证明完整史低。历史最低价需要具备联网检索能力的 AI 根据 [AI_GUIDE.md](AI_GUIDE.md) 按需核查公开信息；项目自身不集成 AI，也不自动抓取 SteamDB。导出不含 AI 查得的历史记录。
- 尚无后台定时监控、主动提醒、完整多年历史数据库或保证全部地区可售的能力。部分地区、DLC 和受限商品可能没有价格，Steam 也可能限流。

## 测试

```bash
python3 -m unittest discover -s tests -v
```

本项目为独立工具，与 Valve、Steam 和 SteamDB 无官方关联。

## 许可证与贡献

本项目使用 [MIT 许可证](LICENSE)。欢迎阅读[贡献指南](CONTRIBUTING.md)、[行为准则](CODE_OF_CONDUCT.md)和[安全报告说明](SECURITY.md)。
