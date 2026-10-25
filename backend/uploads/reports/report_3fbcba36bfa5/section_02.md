## Decision rules

**Rule 1: break-even net capture, in bps per dollar traded, at 10% of aggregator flow.** Fixed cost includes operations and the cost of the inventory held on-chain. Launch only if the desk's measured net capture is above the cell for its volume and cost.

| Daily volume | $500k/quarter | $1M/quarter | $2M/quarter | $4M/quarter |
|---|---|---|---|---|
| $500M | 1.10 | 2.20 | 4.40 | 8.79 |
| $1B | 0.55 | 1.10 | 2.20 | 4.40 |
| $2B | 0.27 | 0.55 | 1.10 | 2.20 |
| $4B | 0.14 | 0.27 | 0.55 | 1.10 |

**Rule 2: how much a quarter of waiting must lift net capture to beat launching now** (over 4 quarters, share ramping up in the launch quarter). The answer depends only on how far above break-even the AMM runs and how much share a later launch can still win, not on volume or cost.

| Share after waiting | net = 1.25× break-even | net = 1.5× break-even | net = 2× break-even | net = 3× break-even |
|---|---|---|---|---|
| 100% of target | +8% | +13% | +20% | +27% |
| 80% of target | +35% | +42% | +50% | +58% |
| 60% of target | +80% | +89% | +100% | +111% |

Read it as: if the AMM would earn twice its break-even and waiting costs a fifth of the share, waiting only pays if testing improves net capture by 50%. Small refinements are not worth a quarter.

