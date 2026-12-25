
import logging
import os
import time
from datetime import datetime, timezone

from dotenv import load_dotenv
from binance_api import BinanceClient
from trend_filter import analyze_symbol
from database import StateDB
from telegram_bot import TelegramBot

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger("scanner")


def env_int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        raise RuntimeError(
            "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID."
        )

    min_volume = float(os.getenv("MIN_24H_QUOTE_VOLUME", "5000000"))
    min_gap = float(os.getenv("MIN_EMA_GAP_PCT", "0.3"))
    max_symbols = env_int("MAX_SYMBOLS_PER_SCAN", 0)

    db_path = os.getenv("DB_PATH", "scanner_state.sqlite3")
    db = StateDB(db_path)

    tg = TelegramBot(token, chat_id)
    client = BinanceClient(
        os.getenv("BINANCE_BASE_URL", "https://fapi.binance.com")
    )

    started = time.time()
    log.info("Starting one scan cycle.")

    try:
        symbols = client.get_usdt_perpetual_symbols()
        tickers = client.get_24h_tickers()

        vol_map = {
            x["symbol"]: float(x.get("quoteVolume", 0))
            for x in tickers
        }

        eligible = [
            s for s in symbols
            if vol_map.get(s, 0) >= min_volume
        ]

        eligible.sort(
            key=lambda s: vol_map.get(s, 0),
            reverse=True
        )

        if max_symbols > 0:
            eligible = eligible[:max_symbols]

        results = []

        for idx, symbol in enumerate(eligible, 1):
            try:
                result = analyze_symbol(
                    client,
                    symbol,
                    vol_map.get(symbol, 0),
                    min_gap
                )

                if result and result["score"] >= 65:
                    results.append(result)

            except Exception as exc:
                log.warning("%s skipped: %s", symbol, exc)

            if idx % 30 == 0:
                log.info(
                    "Scanned %s/%s",
                    idx,
                    len(eligible)
                )

            time.sleep(0.08)

        results.sort(
            key=lambda x: (x["score"], x["volume"]),
            reverse=True
        )

        now = datetime.now(timezone.utc)
        db.save_scan(
            now.isoformat(),
            len(eligible),
            len(results)
        )

        # Send only new H1 confirmations or changed states.
        for r in results:
            event_key = (
                f'{r["symbol"]}:'
                f'{r["direction"]}:'
                f'{r["status"]}'
            )
            event_version = str(r["h1_close_time"])

            if db.should_notify(event_key, event_version):
                tg.send(format_alert(r))
                db.mark_notified(event_key, event_version)

        # Send one ranked digest per UTC hour.
        digest = format_digest(results[:15], len(eligible))
        digest_key = now.strftime("%Y%m%d%H")

        if db.should_notify("hourly_digest", digest_key):
            tg.send(digest)
            db.mark_notified("hourly_digest", digest_key)

        log.info(
            "Scan complete: %s eligible, %s qualified, %.1fs",
            len(eligible),
            len(results),
            time.time() - started
        )

    except Exception:
        log.exception("Scan cycle failed.")
        raise


def format_alert(r):
    icon = "🟢" if r["direction"] == "BUY" else "🔴"

    status_label = {
        "TRENDING": "ĐANG THEO XU HƯỚNG",
        "PULLBACK": "ĐANG HỒI",
        "READY": "ĐÃ XÁC NHẬN H1",
        "EXTENDED": "GIÁ KÉO GIÃN",
        "WEAKENING": "XU HƯỚNG SUY YẾU"
    }.get(r["status"], r["status"])

    return (
        f"{icon} <b>{r['symbol']} · {r['direction']} · "
        f"{r['score']}/100</b>\n"
        f"Trạng thái: <b>{status_label}</b>\n"
        f"EMA34/89 H4 gap: {r['gap_pct']:.2f}%\n"
        f"Quote volume 24h: {r['volume']/1000000:.1f}M USDT\n"
        f"Giá đóng H1: {r['price']:.8g}\n"
        f"EMA34 H1: {r['ema34_h1']:.8g}\n"
        f"EMA34 H4: {r['ema34_h4']:.8g}\n"
        f"Điểm thành phần: EMA {r['ema_score']} | "
        f"Dốc {r['slope_score']} | Gap {r['gap_score']} | "
        f"Cấu trúc {r['structure_score']} | "
        f"Hồi {r['pullback_score']} | "
        f"Volume {r['volume_score']}\n"
        f"<i>Scanner chỉ sàng lọc kỹ thuật, "
        f"không phải khuyến nghị đầu tư.</i>"
    )


def format_digest(results, scanned):
    if not results:
        return (
            "🔎 <b>Crypto Trend Scanner – Báo cáo quét</b>\n"
            f"Đã kiểm tra {scanned} cặp đủ thanh khoản.\n"
            "Hiện chưa có coin đạt từ 65 điểm."
        )

    lines = [
        f"📊 <b>TOP COIN ĐANG THEO DÕI</b> · {len(results)} mã",
        f"Đã quét {scanned} cặp USDT-M · H4/H1 · BUY + SELL",
        ""
    ]

    for r in results:
        icon = "🟢" if r["direction"] == "BUY" else "🔴"
        lines.append(
            f"{icon} <b>{r['symbol']}</b> "
            f"{r['direction']} · {r['score']}/100 · {r['status']}"
        )

    lines.append(
        "\n<i>Điểm số là bộ lọc kỹ thuật thử nghiệm, "
        "cần kiểm chứng bằng backtest.</i>"
    )

    return "\n".join(lines)


if __name__ == "__main__":
    main()
