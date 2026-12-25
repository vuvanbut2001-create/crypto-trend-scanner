import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

class BinanceClient:
    def __init__(self, base_url="https://fapi.binance.com"):
        self.base = base_url.rstrip("/")
        self.session = requests.Session()
        retry = Retry(total=4, backoff_factor=0.5,
                      status_forcelist=[429, 500, 502, 503, 504],
                      allowed_methods=["GET"])
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.session.headers.update({"User-Agent": "CryptoTrendScanner/2.0"})

    def _get(self, path, params=None):
        response = self.session.get(self.base + path, params=params, timeout=20)
        response.raise_for_status()
        return response.json()

    def get_usdt_perpetual_symbols(self):
        data = self._get("/fapi/v1/exchangeInfo")
        return [s["symbol"] for s in data["symbols"]
                if s.get("status") == "TRADING"
                and s.get("quoteAsset") == "USDT"
                and s.get("contractType") == "PERPETUAL"
                and s.get("symbol", "").endswith("USDT")]

    def get_24h_tickers(self):
        return self._get("/fapi/v1/ticker/24hr")

    def get_klines(self, symbol, interval, limit=120):
        raw = self._get("/fapi/v1/klines",
                        {"symbol": symbol, "interval": interval, "limit": limit})
        # Exclude currently forming candle; Binance timestamps are milliseconds.
        return [{"open_time": int(x[0]), "open": float(x[1]), "high": float(x[2]),
                 "low": float(x[3]), "close": float(x[4]), "volume": float(x[5]),
                 "close_time": int(x[6]), "quote_volume": float(x[7])} for x in raw]
