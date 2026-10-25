# Decision analysis: Should the Desk launch a SOL-USDC prop AMM on Solana this quarter?

> No go/no-go from this brief: it has no volume, spread or cost figures. Launch only if net capture beats break-even at 10% of flow; if it does, launch now unless a quarter of testing would lift net capture by 35% or more (if waiting costs a fifth of the share).

---

## Verdict

**No go/no-go from this brief alone.** It sets the target (10% of aggregator flow) but gives no volume, spread, cost or capital figures, so it cannot show that any option makes money. The decision comes down to two things the desk can measure:

1. **Launch at all?** Only if net capture per dollar traded (spread earned minus adverse selection) beats the break-even for the desk's costs. At 10% of flow, $1B a day and $1M of fixed cost per quarter need 1.10 bps; $2B a day needs 0.55 bps (full table below).
2. **Now or a quarter later?** If it clears break-even, launching now wins unless a quarter of extra testing lifts net capture by 35%–58% when waiting costs a fifth of the share, or 8%–27% even if it costs no share. Waiting gives up a quarter of earnings that later quarters have to make back.

- **Coinbase quoting is not the alternative.** It continues in every option; running an AMM does not require stopping it, so the choice is only about the AMM and its timing.

- **What the assumptions act on:** A1 on volume; A2, A4, A5, A7 on net capture; A3, A8 on share; A6 on how long it runs.

**The simulation does not decide this.** It played out one scenario, the announcement in the brief. 26 agent decisions were tagged for launching this quarter, 1 against and 68 neutral, but 0 of 13 agents switched between for and against, so the tags are weak. Agents agreeing is not evidence that an option makes money, so it plays no part in the rules above.

**To make this decidable:** the desk's quote backtest (spread captured) and markouts (adverse selection), Jupiter's SOL-USDC volume, and the cost and inventory plan. With those, the two rules give the answer directly.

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

## What the simulation shows

**What ran:** 13 simulated agents over 10 rounds in Info Plaza and Topic Community, 95 decisions (35 create post, 27 create comment, 16 like post, 8 quote post, 4 repost, 2 like comment, 1 trend, 1 search posts, 1 refresh). Each decision is in the audit trail and anchored on Solana; the record ids below find it in MiroFish.

**Stance on "Should the Desk launch a SOL-USDC prop AMM on Solana this quarter?":** 26 for, 1 against, 68 neutral; mean +0.26 (first half +0.17, second half +0.41).

**How reliable that is:** the tags come from nim:nvidia/nemotron-3.5-super-vl-120b-a12b, which only used −1, 0 and +1. Treat it as tone, not a measurement of support.

**Assumptions the agents leaned on most:** A6 No UK or EU rule change for on-chain market making during the window (38 decisions); A1 On-chain SOL-USDC volume stays near today's level (37 decisions); A3 Jupiter keeps routing to whichever venue quotes best (37 decisions).

**Who drew the most reactions:** jupiter routing analyst (12), Solana (7), the Desk (7).

**Posts from the run.** Written by simulated agents named after roles and organisations in the brief, not by the real companies or people.

> "The Desk's SOL-USDC prop AMM is live on Solana! 🎯 We're bridging off-chain reference prices with on-chain liquidity to deliver tighter spreads for retail and whale traders. Expect tighter quotes, deeper liquidity, and competitive pricing as we capture aggregator flow. Stay tun…"

Simulated agent **Coinbase** · Topic Community, round 6 · tagged for launching, 4 reactions · record `f2e6428aa3`

> "Market Making Compliance Perspective: The Desk's SOL-USDC prop AMM launch presents interesting regulatory considerations. As institutional observers, we note the importance of transparent position management frameworks and coordinated CEX-DEX arbitrage coordination. The 2026 U…"

Simulated agent **Galaxy Research** · Topic Community, round 6 · tagged against, 1 reactions · record `3687d9d43a`

> "Interesting developments in the SOL-USDC prop AMM space! We at BisonFi are focused on defending our SOL-USDC flow and routing trades through our venue to Solana's main DEX aggregator. It's great to see more players entering the prop AMM arena—healthy competition pushes innovat…"

Simulated agent **BisonFi** · Topic Community, round 2 · about fees, defence or routing, 3 reactions · record `03110a0a63`

## Limits of this analysis

- **Only one scenario was simulated.** The run played out the launch announcement. "Wait a quarter" and "Coinbase only" were never simulated, so agent reactions cannot compare the options.
- **The question has one side.** Stance is measured against "Should the Desk launch a SOL-USDC prop AMM on Solana this quarter?". "Against" does not say whether an agent prefers waiting or Coinbase only.
- **Approval is not evidence.** Nothing in the verdict or the rules uses agent sentiment. It is reported separately.
- **Agents play real organisations.** BisonFi, Blockworks (News outlet), Coinbase, Galaxy Research, HumidiFi, Jupiter, Solana are personas built from the brief. Their posts show how a language model imagines them, not what they would do.
- **Some turns were rejected.** 9 agent turns produced no valid action and are excluded.
- **The worked example uses placeholders.** 6 of 7 economic inputs are not in the brief. The rules do not depend on them; the example does.

