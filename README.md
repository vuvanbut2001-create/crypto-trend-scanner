# Crypto Trend Scanner EMA34/89

Python background worker for Binance USD-M perpetual USDT markets. Uses public market endpoints only; no Binance trading API key is needed.

## Features
- H4 trend filter with EMA34/EMA89 and closed candles.
- H1 trend/pullback/continuation status.
- 24h quote-volume threshold and EMA gap threshold.
- Telegram alerts and hourly ranked digest.
- SQLite notification de-duplication.

## Deploy on Render
1. Push all files in this repository to a private GitHub repository.
2. In Render choose **New + → Blueprint** and connect this repository.
3. Review the `crypto-trend-scanner` Background Worker.
4. Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` as secret environment variables.
5. Deploy. Check Logs for `Scanner started`.

## Important
This is an experimental technical screening tool, not a trading system or investment recommendation. Scores and H1 signal heuristics require historical backtesting and forward testing before use. It does not place orders. SQLite at `/tmp` is ephemeral on Render; notification de-duplication may reset after restart/redeploy. For durable state, attach a persistent disk or use a managed database.
