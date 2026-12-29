"""Existing scan metrics and candidate selection, independent of storage."""

def apply_filter(scan, config, *, funds=None):
    adr, mdv = config.minimum_adr20_percent, config.minimum_mdv20_usd
    if funds:
        limits = {symbol: config.leveraged_etf if 'underlying' in fund else config.etf
                  for symbol, fund in funds.items()}
        adr = scan.symbol.map({s: v.minimum_adr20_percent for s, v in limits.items()}).fillna(adr)
        mdv = scan.symbol.map({s: v.minimum_mdv20_usd for s, v in limits.items()}).fillna(mdv)
    scan["adr_pass"] = scan["adr20"] >= adr
    scan["mdv_pass"] = scan["mdv20"] >= mdv
    scan["price_pass"] = scan["close"] > config.close_price_above_usd

    scan["eligible"] = (scan["adr_pass"] & scan["mdv_pass"] & scan["etf_pass"]
                        & scan["history_pass"] & scan["price_pass"])

    return scan


def add_rank(scan, *, pool=None):
    if pool is None:
        pool = scan["eligible"]
    for name in ["rfl1m", "rfl3m", "rfl6m"]:
        scan[f"{name}_rank"] = scan.loc[pool, name].rank(method="first", ascending=False)

    for name in ["rfl1m_rank", "rfl3m_rank", "rfl6m_rank"]:
        scan[name] = scan[name].astype("Int64")

    return scan


def mark_candidate(scan, config):
    scan["candidate"] = (
        scan[["rfl1m_rank", "rfl3m_rank", "rfl6m_rank"]].le(config.momentum_top_n).any(axis=1)
    )

    return scan
