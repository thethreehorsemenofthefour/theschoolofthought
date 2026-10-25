## Assumptions and what they act on

Each row breaks one of the brief's assumptions in the worked example and shows what it moves: net capture (Rule 1's measured side), the break-even (through volume or share), or how long the AMM runs. The stress sizes are illustrative.

| Assumption | If it fails (illustrative) | Acts on | Net vs break-even (bps) |
|---|---|---|---|
| A1: On-chain SOL-USDC volume stays near today's level. | volume falls 40% | volume | 0.40 vs 2.29 |
| A2: Incumbent prop AMMs don't cut fees in response. | incumbents cut fees by 0.3 bps | net capture | 0.10 vs 1.37 |
| A3: Jupiter keeps routing to whichever venue quotes best. | routing wins half the target share | share | 0.40 vs 2.75 |
| A4: The Desk's quote updates land fast enough to avoid being picked off. | quotes are picked off 0.4 bps more | net capture | 0.00 vs 1.37 |
| A5: Coinbase stays the reference price. | 0.2 bps more adverse selection | net capture | 0.20 vs 1.37 |
| A6: No UK or EU rule change for on-chain market making during the window. | the AMM must stop after two quarters | how long it runs | 0.40 vs 1.37 |
| A7: SOL volatility stays near current levels. | adverse selection ×1.5 | net capture | 0.10 vs 1.37 |
| A8: The Desk can put enough inventory on-chain. | inventory caps share at half the target | share | 0.40 vs 2.75 |

