## Worked example: the options on the same inputs

Every option uses the same inputs, horizon and baseline: the AMM's P&L on top of Coinbase quoting, which is identical in all three. 6 of 7 economic inputs are placeholders, so these figures show how the options compare, not what the desk would earn. Do not read a recommendation from them.

**AMM P&L per quarter while live** = daily volume × 91 days × share × net capture − fixed cost − inventory × cost of capital ÷ 4

| Input | Value | Source |
|---|---|---|
| On-chain SOL-USDC aggregator volume per day | $1B/day | **placeholder**, replace with Jupiter or desk data |
| Share of aggregator flow the AMM wins | 10% | brief: "aiming to win 10% of aggregator flow within a quarter" |
| Average share in the launch quarter, as a fraction of the target | ×0.5 | modelling choice (linear ramp to the target within one quarter) |
| Spread and fees earned per dollar traded | 1 bps | **placeholder**, replace with the desk's quote backtest |
| Lost to arbitrageurs and informed flow per dollar traded | 0.6 bps | **placeholder**, replace with the desk's markout analysis |
| Infrastructure, priority fees and staff per quarter | $750k | **placeholder** |
| Inventory held on-chain | $25M | **placeholder** |
| Annual cost of that capital | 8% | **placeholder** |
| Share a launch one quarter later reaches, relative to launching now | ×0.8 | **placeholder**, incumbents get a quarter to entrench |
| Net capture gained from a quarter of extra testing | 0.1 bps | **placeholder**, what waiting buys |
| Quarters compared | 4 | modelling choice |

| Option | Q1 | Q2 | Q3 | Q4 | Total |
|---|---|---|---|---|---|
| Launch this quarter | −$1.07M | −$886k | −$886k | −$886k | **−$3.73M** |
| Wait one quarter, then launch | $0 | −$1.07M | −$886k | −$886k | **−$2.84M** |
| Coinbase only, no AMM | $0 | $0 | $0 | $0 | **$0** |

With these inputs the AMM needs 1.37 bps net and gets 0.40 bps, so every AMM option loses money and waiting only looks better because it loses for one quarter fewer.

