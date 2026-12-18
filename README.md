# Steam Price Intelligence

一个本地运行的 Steam 价格查询工具：按游戏名称、AppID 或公开心愿单查询不同地区的当前价格。配合具备联网能力的 AI，可按需核对 SteamDB 公开页面上记录的历史最低价。

## 给 AI 的使用提示词

将下面内容复制给具备命令执行和联网能力的 AI 助手：

```text
请帮我使用 https://github.com/ParadoXaiClub/steam-price-intelligence。
先下载项目并阅读 README.md 和 AI_GUIDE.md，检查运行环境，按说明在本地启动。遇到需要授权的操作，先向我说明并等待授权；不要安装未知软件、公开部署服务或索要我的 Steam 密码、Cookie、API 密钥。
启动后请问我要查询游戏名称、AppID，还是公开 Steam 心愿单；再问我要查哪个地区，默认日本区 JP。
通过项目和 Steam 查询当前原价、折扣价和折扣率，按游戏列成表。历史最低价请按 AI_GUIDE.md 按需核对 SteamDB 公开信息，标明来源、地区、币种和查询时间。不要把折扣价当成史低，也不要把本地记录当成完整历史；查不到就写数据不足，不要猜测。不要自动批量抓取或绕过任何网站限制。
如果你无法运行项目或联网，请明确说明具体限制，再尽可能帮助我查询。
```

AI 助手的实际能力、浏览器权限和网络环境各不相同；安装和历史价格查询不能保证在所有环境中成功。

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
