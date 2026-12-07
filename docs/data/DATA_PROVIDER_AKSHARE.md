# AKShare 免费数据源 (Beta)

`AkshareProvider` 位于 `bullet_trade/data/providers/akshare.py`，通过 `DEFAULT_DATA_PROVIDER=akshare` 或 `set_data_provider("akshare")` 激活。`ak` 是兼容别名。

AKShare 聚合东方财富、新浪财经、中证指数等公开网页数据，不需要账号或 token，适合免费行情探索、轻量回测和教学场景。它属于 **Beta/补充数据源**，不建议替代 JQData、MiniQMT 或已验证的 Tushare 作为生产主源。

## 安装与启用

```bash
pip install bullet-trade[akshare]
# 或
pip install akshare
```

```env
DEFAULT_DATA_PROVIDER=akshare
# 可选：开启历史行情缓存
DATA_CACHE_DIR=~/.bullet-trade/cache
```

```python
from bullet_trade import set_data_provider, get_price

set_data_provider("akshare")
df = get_price("000001.XSHE", start_date="2024-01-01", end_date="2024-12-31")
print(df.head())
```

## 代码格式

对外统一使用聚宽格式：

- `000001.XSHE`、`600000.XSHG`
- `000300.XSHG`（指数）
- `510300.XSHG`（ETF）、`161725.XSHE`（LOF）
- `M2509.XDCE`、`RB2410.XSGE` 等具体月份期货合约（伪合约 `88`/`99` 不可撮合）

Provider 内部会转换为 AKShare 接口常用的代码；期货按裸合约代码调用新浪接口。也兼容 `SH`/`SZ` 后缀和少量市场前缀。

## 已支持能力

| 能力 | 接口 | 说明 |
| --- | --- | --- |
| A 股日线 | `stock_zh_a_hist` | 支持 `daily`/`weekly`/`monthly`，支持 qfq/hfq |
| A 股分钟线 | `stock_zh_a_hist_min_em` | 支持 1/5/15/30/60 分钟，历史深度由东方财富决定 |
| 指数行情 | `index_zh_a_hist` / `index_zh_a_hist_min_em` | 日线和分钟线 |
| ETF/LOF 行情 | `fund_etf_hist_em` / `fund_lof_hist_em` 等 | 日线和分钟线 |
| 期货合约行情 | `futures_zh_daily_sina` / `futures_zh_minute_sina` | 按具体合约代码取日线和分钟线；日线含 `hold`（持仓量）与 `settle`（结算价） |
| 期货主力/合约列表 | `get_dominant_future()` / `get_future_contracts()` | 按目标日收盘持仓量排序，**不使用当日收盘后的排名做当日决策** |
| 展期收益率 | `get_futures_roll_yield()` | 按交割月取最近两个活跃合约，`(近月收盘价 - 远月收盘价) / 近月收盘价`，返回 `roll_yield`/`near_by`/`deferred` 序列 |
| 交易日 | `tool_trade_date_hist_sina` | 支持区间和 `count` |
| 证券列表 | `stock_info_a_code_name`、`fund_etf_spot_em`、`fund_lof_spot_em`、`index_stock_info` | 仅当前快照 |
| 指数成分 | `index_stock_cons_csindex`，失败回退 `index_stock_cons` | 仅最新成分 |
| 分红送配 | `stock_history_dividend_detail` | 仅股票，字段来自新浪财经 |
| 证券信息 | `stock_individual_info_em` | 股票简称、行业、上市时间 |
| 实时快照 | `stock_zh_a_spot_em`、ETF/LOF/指数现货接口 | 轮询式快照，非订阅推送 |
| 全市场 PB/PE | `get_pb_pe_spot()` | 单次拉取全市场市净率/市盈率快照，返回 `index=6位代码, columns=[pb, pe]` |
| 市场 PB 分位 | `get_market_pb_percentile()` | 全A中位数PB 的全历史分位（0~100），用于仓位管理 |
| 财务快照 | `get_financial_snapshot(codes=None, date=None)` | 业绩报表批量取 ROE/营收增速/行业，返回 `{6位代码: {roe, revenue_growth, industry}}` |
| 单股财务指标 | `get_financial_indicators(code, start_year=2000)` | 新浪季度财务指标历史，保留原始中文列，供自定义因子归一化 |

后四项是估值与财务扩展方法，不在聚宽标准 API 内，直接通过 provider 实例调用：

```python
from bullet_trade.data.api import get_data_provider

provider = get_data_provider("akshare")
pb_pe = provider.get_pb_pe_spot()               # 全市场 PB/PE
percentile = provider.get_market_pb_percentile()  # 市场 PB 历史分位
snapshot = provider.get_financial_snapshot(["000001.XSHE"])  # 财务快照
indicators = provider.get_financial_indicators("600000.XSHG", start_year=2020)  # 单股季度财务指标
```

说明：

- `get_financial_snapshot` 不接收聚宽 `query` 对象（与 `get_fundamentals` 不同），按报告期批量取全市场后过滤；`date` 缺省时按各报告期法定披露截止日推断最新报告期，无数据逐级回退。
- `get_financial_indicators` 返回 AKShare 新浪财务指标原始列（中文列名、单位以数据源为准），由调用方按自己的因子口径归一化；默认从 2000 年逐年抓取，首次请求较慢，建议开启缓存或显式传入较大的 `start_year`。
- 财务数据来自东方财富业绩报表，报告期内为静态快照；跨报告期比较需自行处理口径。
- `stock_yjbb_em` 等公开接口偶发漏页会导致快照缺少数只标的，属数据源固有抖动。

## 字段与单位

- `time`：统一转换为 `pandas.Timestamp` 索引。
- `open`/`close`/`high`/`low`：原始价格。
- `volume`：股票统一为 **股**（AKShare 成交量原始单位为手，Provider 已乘以 100）；期货保持原始单位 **手**，不放大。
- `money`：成交额，单位元。
- `paused`：AKShare 不提供停牌标记，历史行情默认 `False`。
- `high_limit`/`low_limit`：AKShare 不提供，返回 `0.0`，由上层规则在需要时兜底。
- `factor`：固定返回 `1.0`。

## 复权说明

- `fq="pre"` 映射为 `qfq`，`fq="post"` 映射为 `hfq`，`fq="none"` 返回不复权数据。
- AKShare 的前复权以接口最新价格为锚点，**不支持** `pre_factor_ref_date` 的按历史日期动态锚定。
- 需要精确真实价格回测时，请使用 JQData、MiniQMT 或已验证的 Tushare。

## 期货示例：豆粕近远月展期收益

```python
from bullet_trade.data.api import get_data_provider, get_futures_roll_yield

set_data_provider("akshare")
ry = get_futures_roll_yield("M", start_date="2025-01-01", end_date="2025-12-31")
print(ry.tail())

# 主力合约按持仓量判定；T 日收盘后取主力，用于 T+1 换月
main = get_data_provider("akshare").get_dominant_future("M", date="2025-12-31")
```

注意：

- `futures_roll_yield_bar` 等 AKShare 原生展期接口需要大商所行情，当前可能返回 HTTP 412（反爬）。本 provider 改为按合约逐个读新浪日线，用 `hold` 自行排序，绕开该限制。
- 主力判定只看 `end_date` 及之前的数据；回测中应在收盘后调用，或显式把 `end_date` 设为上一交易日，避免前视偏差。
- 豆粕合约乘数 10、最小变动价位 1 已在内置规格表；保证金率 8% 为配置占位值，请用 `set_option('futures_margin_rate.M', rate)` 或 `futures_contract_specs.json` 的 `effective` 分段覆盖为真实历史费率。

## 已知限制

1. **没有历史时点数据**：`get_all_securities(date)` 和 `get_index_stocks(date)` 只能返回当前结果，回测存在幸存者偏差。
2. **分钟历史浅**：1 分钟通常只有最近几个交易日，长周期分钟回测不可用。
3. **无 tick 历史**：不实现 `get_ticks`；实时场景使用 `get_current_tick`/`get_live_current`。
4. **无停牌和涨跌停字段**：停牌日会被数据源直接省略，涨跌停价返回 0，由上层规则兜底。
5. **依赖公开网页接口**：AKShare 升级或上游页面改版可能导致接口失效；建议锁定版本并在策略侧处理异常。
6. **不支持聚宽 query 式财务接口**：`get_fundamentals` 未实现；估值与财务请使用 `get_pb_pe_spot()` / `get_market_pb_percentile()` / `get_financial_snapshot()` / `get_financial_indicators()` 四个扩展方法，行业、概念、龙虎榜等其余扩展接口仍返回空或抛未实现错误。

## 与 JQData 的差异

| 特性 | JQData | AKShare |
| --- | --- | --- |
| 账号 | 需要账号/权限 | 不需要 |
| 历史时点证券列表 | 支持 | 仅当前 |
| 指数历史成分 | 支持 | 仅最新 |
| 分钟历史深度 | 取决于权限 | 免费接口较短 |
| tick | 支持 | 仅实时快照 |
| 动态前复权 | 支持 | 不支持按历史日期锚定 |
| 稳定性 | 商业服务 | 依赖公开网页，可能变更 |

## 故障排查

- **`ImportError: 未安装 akshare`**：执行 `pip install bullet-trade[akshare]`。
- **返回空表**：确认代码是否为当前可交易标的、日期区间是否存在数据；分钟线请缩短区间。
- **接口报错或超时**：AKShare 依赖公开网页，稍后重试或切换数据源。
- **证券列表不含退市标的**：这是 AKShare 的固有限制，不是 Provider 配置问题。
