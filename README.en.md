# Steam Price Intelligence

[中文](README.md) | [日本語](README.ja.md) | **English**

A locally run Steam price tool. Search games by name or AppID, compare current prices across regions, or look up a public Steam wishlist. An AI assistant with web access can also check publicly available SteamDB pages for recorded historical lows on request.

## Getting started

Requires Python 3.10 or later; no third-party Python packages are needed.

```bash
git clone https://github.com/ParadoXaiClub/steam-price-intelligence.git
cd steam-price-intelligence
python3 app.py
```

Open `http://127.0.0.1:8000` on the same computer. Press Ctrl+C to stop the server. The default database is `steam_prices.sqlite3`; set `SPI_DATABASE` to change its location or `SPI_PORT` to change the port. The server listens locally by default and has no authentication or CSRF protection: do not expose it directly to the internet. On a cloud computer, `127.0.0.1` refers to that computer; remote access requires a separately configured secure connection.

## Features and limitations

- Search Steam Store prices by name, AppID, or a batch list, and compare regions. Results are cached for 15 minutes by default and can be refreshed manually. Search may return multiple games; batch name searches use the first result, so verify the edition.
- Import a **public** Steam wishlist with a SteamID64. No Steam password, cookie, or API key is required. Find the 17-digit Steam ID via your account name at the top right of Steam → Account details. Profile and game details usually need to be public, which may also expose your game library and achievements. Private wishlists cannot be read. The ID is not stored in the database or application access log.
- Save a local tracking list, set price and discount targets, refresh manually, and export CSV or Excel. Target prices use the smallest unit in Steam's API: for example, 100 represents 1 JPY.
- Local price snapshots start when you use this tool and cannot establish an all-time low. An AI assistant with web access can check public sources on demand following [AI_GUIDE.md](AI_GUIDE.md) (Chinese); the project does not contain an AI assistant or automatically scrape SteamDB. Exported files do not contain historical prices researched by AI.
- Scheduled monitoring, push notifications, and a complete multi-year history database are not currently available. Prices may be missing for some regions, DLC, or restricted products, and Steam may rate-limit requests.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

This is an independent project and is not affiliated with Valve, Steam, or SteamDB.

## License and contributing

This project is licensed under the [MIT License](LICENSE). See the [contributing guide](CONTRIBUTING.md), [code of conduct](CODE_OF_CONDUCT.md), and [security policy](SECURITY.md).
