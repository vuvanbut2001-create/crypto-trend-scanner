from indicators import frame, add_indicators, structure_direction

def analyze_symbol(client, symbol, volume, min_gap):
    h4_raw = client.get_klines(symbol, "4h", 130)
    h1_raw = client.get_klines(symbol, "1h", 130)
    if len(h4_raw) < 100 or len(h1_raw) < 100:
        return None
    # Keep only fully closed candles based on server-side close timestamps.
    import time
    now_ms = int(time.time() * 1000)
    h4_raw = [x for x in h4_raw if x["close_time"] < now_ms]
    h1_raw = [x for x in h1_raw if x["close_time"] < now_ms]
    h4, h1 = add_indicators(frame(h4_raw)), add_indicators(frame(h1_raw))
    if len(h4) < 95 or len(h1) < 95:
        return None
    a, b = h4.iloc[-1], h4.iloc[-4]
    direction = "BUY" if a.ema34 > a.ema89 else "SELL" if a.ema34 < a.ema89 else None
    if not direction: return None
    if direction == "BUY":
        aligned = a.close > a.ema34 and a.close > a.ema89 and a.ema34 > b.ema34 and a.ema89 > b.ema89
    else:
        aligned = a.close < a.ema34 and a.close < a.ema89 and a.ema34 < b.ema34 and a.ema89 < b.ema89
    gap = abs(a.ema34-a.ema89)/a.close*100
    if not aligned or gap < min_gap: return None
    structure = structure_direction(h4.tail(35))
    h1last, h1prev = h1.iloc[-1], h1.iloc[-2]
    h1struct = structure_direction(h1.tail(35))
    atr = max(float(h1last.atr14), 1e-12)
    dist_h1 = abs(float(h1last.close-h1last.ema34))/atr
    dist_h4 = abs(float(h1last.close-a.ema34))/atr
    near_pullback = min(dist_h1, dist_h4) <= 0.5
    if direction == "BUY":
        continuation = h1last.close > h1prev.high and h1last.close > h1last.ema34
        structure_ok = structure == "BUY"
        h1_ok = h1struct in ("BUY", "MIXED")
        extended = dist_h1 > 2.0
    else:
        continuation = h1last.close < h1prev.low and h1last.close < h1last.ema34
        structure_ok = structure == "SELL"
        h1_ok = h1struct in ("SELL", "MIXED")
        extended = dist_h1 > 2.0
    # Scores are deterministic screening heuristics, not calibrated probabilities.
    ema_score = 20
    slope_ratio = abs(float(a.ema34-b.ema34))/max(float(a.atr14), 1e-12)
    slope_ratio += abs(float(a.ema89-b.ema89))/max(float(a.atr14), 1e-12)
    slope_score = min(20, int(slope_ratio*8))
    gap_score = 15 if 0.5 <= gap <= 1.5 else 10 if gap <= 2.0 else 5
    structure_score = 20 if structure_ok else 8 if structure == "MIXED" else 0
    pullback_score = 20 if near_pullback else 10 if dist_h1 <= 1.0 or dist_h4 <= 1.0 else 0
    volume_score = 5
    score = ema_score+slope_score+gap_score+structure_score+pullback_score+volume_score
    if extended: status = "EXTENDED"
    elif continuation and h1_ok and (near_pullback or structure_ok): status = "READY"
    elif near_pullback: status = "PULLBACK"
    else: status = "TRENDING"
    return {"symbol":symbol, "direction":direction, "score":min(100,score),
            "status":status, "gap_pct":gap, "volume":volume,
            "price":float(h1last.close), "ema34_h1":float(h1last.ema34),
            "ema34_h4":float(a.ema34), "ema_score":ema_score,
            "slope_score":slope_score, "gap_score":gap_score,
            "structure_score":structure_score, "pullback_score":pullback_score,
            "volume_score":volume_score, "h1_close_time":int(h1last.close_time)}
