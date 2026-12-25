import logging, os, time
from datetime import datetime, timezone
from dotenv import load_dotenv
from binance_api import BinanceClient
from trend_filter import analyze_symbol
from database import StateDB
from telegram_bot import TelegramBot

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("scanner")

def env_int(name, default):
    try: return int(os.getenv(name, default))
    except (TypeError, ValueError): return default

def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID environment variable.")
    min_volume = float(os.getenv("MIN_24H_QUOTE_VOLUME", "5000000"))
    min_gap = float(os.getenv("MIN_EMA_GAP_PCT", "0.3"))
    scan_interval = env_int("SCAN_INTERVAL_SECONDS", 900)
    max_symbols = env_int("MAX_SYMBOLS_PER_SCAN", 0)  # 0 = all eligible symbols
    db = StateDB(os.getenv("DB_PATH", "scanner_state.sqlite3"))
    tg = TelegramBot(token, chat_id)
    client = BinanceClient(os.getenv("BINANCE_BASE_URL", "https://fapi.binance.com"))
    log.info("Scanner started. interval=%ss min_volume=%s", scan_interval, min_volume)
    tg.send("🟢 <b>Crypto Trend Scanner đã khởi động</b>\n"
            "Thị trường: Binance USDT-M Futures\n"
            "Khung xu hướng: H4 | Khung xác nhận: H1\n"
            "Chế độ: BUY + SELL | Chỉ dùng nến đã đóng.")
    while True:
        started = time.time()
        try:
            symbols = client.get_usdt_perpetual_symbols()
            tickers = client.get_24h_tickers()
            vol_map = {x["symbol"]: float(x.get("quoteVolume", 0)) for x in tickers}
            eligible = [s for s in symbols if vol_map.get(s, 0) >= min_volume]
            eligible.sort(key=lambda s: vol_map.get(s, 0), reverse=True)
            if max_symbols > 0:
                eligible = eligible[:max_symbols]
            results = []
            for idx, symbol in enumerate(eligible, 1):
                try:
                    result = analyze_symbol(client, symbol, vol_map.get(symbol, 0), min_gap)
                    if result and result["score"] >= 65:
                        results.append(result)
                except Exception as exc:
                    log.warning("%s skipped: %s", symbol, exc)
                if idx % 30 == 0:
                    log.info("Scanned %s/%s", idx, len(eligible))
                time.sleep(0.08)  # keep REST request rate modest
            results.sort(key=lambda x: (x["score"], x["volume"]), reverse=True)
            db.save_scan(datetime.now(timezone.utc).isoformat(), len(eligible), len(results))
            # Send only meaningful state transitions / new H1 confirmations.
            for r in results:
                event_key = f'{r["symbol"]}:{r["direction"]}:{r["status"]}'
                event_version = str(r["h1_close_time"])
                if db.should_notify(event_key, event_version):
                    tg.send(format_alert(r))
                    db.mark_notified(event_key, event_version)
            # Send a compact ranked digest after every completed scan.
            digest = format_digest(results[:15], len(eligible))
            digest_key = datetime.now(timezone.utc).strftime("%Y%m%d%H")
            if db.should_notify("hourly_digest", digest_key):
                tg.send(digest)
                db.mark_notified("hourly_digest", digest_key)
            log.info("Scan complete: %s eligible, %s qualified, %.1fs",
                     len(eligible), len(results), time.time() - started)
        except Exception:
            log.exception("Scan cycle failed")
            tg.send("⚠️ <b>Scanner gặp lỗi trong chu kỳ quét.</b>\n"
                    "Dịch vụ sẽ tự thử lại. Hãy kiểm tra log trên Render nếu lỗi kéo dài.")
        sleep_for = max(30, scan_interval - int(time.time() - started))
        time.sleep(sleep_for)

def format_alert(r):
    icon = "🟢" if r["direction"] == "BUY" else "🔴"
    status_label = {"TRENDING":"ĐANG THEO XU HƯỚNG", "PULLBACK":"ĐANG HỒI",
                    "READY":"ĐÃ XÁC NHẬN H1", "EXTENDED":"GIÁ KÉO GIÃN",
                    "WEAKENING":"XU HƯỚNG SUY YẾU"}.get(r["status"], r["status"])
    return (f"{icon} <b>{r['symbol']} · {r['direction']} · {r['score']}/100</b>\n"
            f"Trạng thái: <b>{status_label}</b>\n"
            f"EMA34/89 H4 gap: {r['gap_pct']:.2f}%\n"
            f"Quote volume 24h: {r['volume']/1_000_000:.1f}M USDT\n"
            f"Giá đóng H1: {r['price']:.8g}\n"
            f"EMA34 H1: {r['ema34_h1']:.8g}\n"
            f"EMA34 H4: {r['ema34_h4']:.8g}\n"
            f"Điểm thành phần: EMA {r['ema_score']} | Dốc {r['slope_score']} | "
            f"Gap {r['gap_score']} | Cấu trúc {r['structure_score']} | "
            f"Hồi {r['pullback_score']} | Volume {r['volume_score']}\n"
            f"<i>Scanner chỉ sàng lọc kỹ thuật, không phải khuyến nghị đầu tư.</i>")

def format_digest(results, scanned):
    if not results:
        return (f"🔎 <b>Crypto Trend Scanner – Báo cáo quét</b>\n"
                f"Đã kiểm tra {scanned} cặp đủ thanh khoản.\n"
                "Hiện chưa có coin đạt từ 65 điểm.")
    lines = [f"📊 <b>TOP COIN ĐANG THEO DÕI</b> · {len(results)} mã",
             f"Đã quét {scanned} cặp USDT-M · H4/H1 · BUY + SELL", ""]
    for r in results:
        icon = "🟢" if r["direction"] == "BUY" else "🔴"
        lines.append(f"{icon} <b>{r['symbol']}</b> {r['direction']} · {r['score']}/100 · {r['status']}")
    lines.append("\n<i>Điểm số là bộ lọc kỹ thuật thử nghiệm, cần kiểm chứng bằng backtest.</i>")
    return "\n".join(lines)

if __name__ == "__main__":
    main()
