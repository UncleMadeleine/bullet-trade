"""AkshareProvider 期货行情与展期收益率离线测试。"""

from __future__ import annotations

import pandas as pd
import pytest

from bullet_trade.data.providers.akshare import AkshareProvider

_DAILY_COLUMNS = ["date", "open", "high", "low", "close", "volume", "hold", "settle"]


class FakeFuturesAk:
    """只实现 provider 期货路径用到的新浪接口。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.daily = {
            "M2412": [
                ("2024-11-29", 3000, 3020, 2990, 3010, 100, 300, 3005),
                ("2024-12-02", 3040, 3060, 3030, 3050, 200, 1000, 3045),
            ],
            "M2503": [
                ("2024-11-29", 3010, 3030, 3000, 3020, 150, 500, 3015),
                ("2024-12-02", 3080, 3120, 3070, 3100, 300, 2000, 3090),
            ],
            "M2505": [
                ("2024-11-29", 3020, 3040, 3010, 3030, 50, 100, 3025),
                ("2024-12-02", 3100, 3130, 3090, 3120, 100, 800, 3110),
            ],
        }

    def futures_zh_daily_sina(self, symbol: str) -> pd.DataFrame:
        self.calls.append(("futures_zh_daily_sina", {"symbol": symbol}))
        if symbol == "M2512":
            raise ValueError("新浪未返回该合约")
        rows = self.daily.get(symbol, [])
        return pd.DataFrame(rows, columns=_DAILY_COLUMNS)

    def futures_zh_minute_sina(self, symbol: str, period: str) -> pd.DataFrame:
        self.calls.append(("futures_zh_minute_sina", {"symbol": symbol, "period": period}))
        return pd.DataFrame(
            [
                ("2024-12-02 09:31:00", 3040, 3050, 3030, 3045, 10, 1000, 3045),
                ("2024-12-02 09:32:00", 3045, 3055, 3040, 3050, 20, 1000, 3050),
            ],
            columns=_DAILY_COLUMNS,
        )

    def futures_display_main_sina(self) -> pd.DataFrame:
        self.calls.append(("futures_display_main_sina", {}))
        return pd.DataFrame({"symbol": ["M0"], "exchange": ["dce"], "name": ["豆粕连续"]})


def _provider() -> AkshareProvider:
    """禁用磁盘缓存并注入 fake akshare。"""
    return AkshareProvider({"akshare": FakeFuturesAk(), "cache_dir": ""})


@pytest.mark.unit
def test_asset_kind_detects_futures_contracts() -> None:
    """期货代码不应被当成股票路由到东方财富股票接口。"""
    provider = _provider()
    assert provider._infer_asset_kind("M2503.XDCE") == "futures"
    assert provider._infer_asset_kind("M2503") == "futures"
    assert provider._infer_asset_kind("M0") == "futures"
    assert provider._infer_asset_kind("000001.XSHE") == "stock"
    assert provider._infer_jq_security_type("M2503.XDCE") == "futures"


@pytest.mark.unit
def test_futures_daily_price_keeps_volume_in_lots() -> None:
    """期货成交量单位是手，不能按股票口径乘 100。"""
    provider = _provider()

    df = provider.get_price(
        "M2503.XDCE",
        start_date="2024-12-01",
        end_date="2024-12-31",
        fields=["open", "close", "volume", "money"],
    )

    assert len(df) == 1
    assert df.iloc[0]["close"] == 3100.0
    assert df.iloc[0]["volume"] == 300.0
    assert df.iloc[0]["money"] == 0.0
    ak = provider._ensure_akshare()
    assert ("futures_zh_daily_sina", {"symbol": "M2503"}) in ak.calls


@pytest.mark.unit
def test_futures_minute_price_uses_minute_endpoint() -> None:
    """分钟期货行情应调用新浪分钟接口并保留 period。"""
    provider = _provider()

    df = provider.get_price(
        "M2503.XDCE",
        frequency="5m",
        start_date="2024-12-02 09:30:00",
        end_date="2024-12-02 15:00:00",
        fields=["close"],
    )

    assert not df.empty
    ak = provider._ensure_akshare()
    assert ("futures_zh_minute_sina", {"symbol": "M2503", "period": "5"}) in ak.calls


@pytest.mark.unit
def test_dominant_future_uses_open_interest_at_date() -> None:
    """主力按目标日收盘持仓量判定，且返回 canonical 后缀。"""
    provider = _provider()

    assert provider.get_dominant_future("M", date="2024-12-02") == "M2503.XDCE"
    assert provider.get_dominant_future("M", date="2024-11-29") == "M2503.XDCE"
    assert provider.get_dominant_future("M2503.XDCE", date="2024-12-02") == "M2503.XDCE"


@pytest.mark.unit
def test_unlisted_contract_does_not_break_dominant_lookup() -> None:
    """新浪对未挂牌合约抛错时应按无数据处理，不影响其他合约。"""
    provider = _provider()

    assert provider.get_dominant_future("M", date="2024-12-02") == "M2503.XDCE"


@pytest.mark.unit
def test_future_contracts_lists_active_contracts() -> None:
    """合约列表只包含目标日仍有量或持仓的合约。"""
    provider = _provider()

    contracts = provider.get_future_contracts("M", date="2024-12-02")

    assert contracts == ["M2412.XDCE", "M2503.XDCE", "M2505.XDCE"]


@pytest.mark.unit
def test_futures_roll_yield_uses_near_and_far_months() -> None:
    """展期收益率按交割月取最近两个活跃合约，不按持仓量排序。"""
    provider = _provider()

    df = provider.get_futures_roll_yield("M", start_date="2024-11-29", end_date="2024-12-02")

    assert list(df.index) == [pd.Timestamp("2024-11-29"), pd.Timestamp("2024-12-02")]
    assert list(df.columns[:3]) == ["roll_yield", "near_by", "deferred"]
    assert df.iloc[1]["near_by"] == "M2412.XDCE"
    assert df.iloc[1]["deferred"] == "M2503.XDCE"
    assert df.iloc[1]["roll_yield"] == pytest.approx((3050 - 3100) / 3050)
    assert df.iloc[0]["roll_yield"] == pytest.approx((3010 - 3020) / 3010)


@pytest.mark.unit
def test_futures_roll_yield_count_and_dict_shape() -> None:
    """count 截断最后 N 条，df=False 返回字典。"""
    provider = _provider()

    df = provider.get_futures_roll_yield("M", end_date="2024-12-02", count=1)
    assert len(df) == 1
    assert df.index[0] == pd.Timestamp("2024-12-02")

    payload = provider.get_futures_roll_yield(
        "M", end_date="2024-12-02", count=1, df=False
    )
    assert set(payload) == {pd.Timestamp("2024-12-02")}
