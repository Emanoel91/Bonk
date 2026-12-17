"""Shared data access for the BONK dashboard and the daily snapshot collector."""
import numpy as np
import pandas as pd
import requests

API_URL = "https://defillama.com/api/public/markets/bonk"
DEXSCREENER_URL = "https://api.dexscreener.com/token-pairs/v1/{chain}/{address}"

# chain label -> (DexScreener chain id, BONK address, explorer URL, note)
CONTRACTS = {
    "Solana": ("solana", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", "https://solscan.io/token/{}", "Native"),
    "Ethereum": ("ethereum", "0x1151CB3d861920e07a38e03eEAd12C32178567F6", "https://etherscan.io/token/{}", "Bridged"),
    "BNB Chain": ("bsc", "0xA697e272a73744b343528C3Bc4702F2565b2F422", "https://bscscan.com/token/{}", "Bridged"),
    "Arbitrum": ("arbitrum", "0x09199d9A5F4448D0848e4395D065e1ad9c4a1F74", "https://arbiscan.io/token/{}", "Bridged"),
    "Polygon": ("polygon", "0xe5B49820e5A1063F6F4DdF851327b5E8B2301048", "https://polygonscan.com/token/{}", "Bridged"),
    "Aptos": ("aptos", "0x2a90fae71afc7460ee42b20ee49a9c9b29272905ad71fef92fbd8b3905a24b56",
              "https://explorer.aptoslabs.com/account/{}?network=mainnet", "Bridged"),
    "Neon EVM": ("neonevm", "0xd4b6520f7fb78e1ee75639f3376c581a71bcdb0e", "https://neonscan.org/token/{}", "Bridged"),
}

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://defillama.com/",
}


def get_json(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def nested(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def pct(x):
    return x * 100 if isinstance(x, (int, float)) else None


def parse_markets(data):
    rows = []
    for venue in ("cex", "dex"):
        block = data.get(venue) or {}
        if not isinstance(block, dict):
            continue
        for segment, items in block.items():
            for m in items or []:
                rows.append({
                    "exchange": m.get("display_name") or m.get("slug") or "Unknown",
                    "venue": venue.upper(),
                    "segment": m.get("market_type") or segment,
                    "pair": str(m.get("symbol") or m.get("pair_id") or "N/A").upper(),
                    "quote": str(m.get("quote") or "").upper(),
                    "price": m.get("price"),
                    "best_bid": m.get("best_bid"),
                    "best_ask": m.get("best_ask"),
                    "price_chg": pct(m.get("price_change_24h")),
                    "volume": m.get("volume_24h"),
                    "volume_prev": m.get("volume_prev_24h"),
                    "vol_chg": pct(m.get("volume_change_24h")),
                    "vol_normalized": nested(m, "nvol", "normalized"),
                    "vol_status": nested(m, "nvol", "status"),
                    "maker_fee": pct(m.get("maker_fee")),
                    "taker_fee": pct(m.get("taker_fee")),
                    "depth_bid": m.get("depth_bid_usd"),
                    "depth_ask": m.get("depth_ask_usd"),
                    "pair_url": m.get("pair_url"),
                })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # Spot only: derivatives volume must not be mixed into spot totals.
    df = df[~df["segment"].astype(str).str.lower().str.contains("perp|future|option|deriv")].copy()
    for c in ["price", "best_bid", "best_ask", "price_chg", "volume", "volume_prev",
              "vol_chg", "vol_normalized", "maker_fee", "taker_fee"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["volume"] = df["volume"].fillna(0)
    mid = (df["best_bid"] + df["best_ask"]) / 2
    valid = (df["best_bid"] > 0) & (df["best_ask"] >= df["best_bid"])
    df["spread_pct"] = np.where(valid, (df["best_ask"] - df["best_bid"]) / mid * 100, np.nan)
    df["market"] = df["exchange"] + " · " + df["pair"]
    return df.reset_index(drop=True)


def parse_pools(chain, address, payload):
    """Rows from a DexScreener token-pairs response. Price fields are kept only when BONK is the base token."""
    rows = []
    for p in payload or []:
        base, quote = p.get("baseToken") or {}, p.get("quoteToken") or {}
        is_base = str(base.get("address", "")).lower().startswith(address.lower())
        other = quote if is_base else base
        rows.append({
            "chain": chain,
            "dex": str(p.get("dexId") or "unknown").title(),
            "pair": f"BONK/{other.get('symbol') or '?'}",
            "price_usd": p.get("priceUsd") if is_base else None,
            "price_chg": nested(p, "priceChange", "h24") if is_base else None,
            "volume": nested(p, "volume", "h24"),
            "liquidity": nested(p, "liquidity", "usd"),
            "buys": nested(p, "txns", "h24", "buys"),
            "sells": nested(p, "txns", "h24", "sells"),
            "url": p.get("url"),
        })
    return rows
