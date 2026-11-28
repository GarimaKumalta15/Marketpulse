# Metric definitions

| Metric | Definition |
|---|---|
| GMV / Revenue | Sum of quantity x unit price over non-cancelled order lines |
| AOV | Revenue / number of orders |
| Repeat-customer rate | Customers with 2+ orders / customers with 1+ orders |
| Return rate | Returned items / delivered items |
| Cancellation rate | Cancelled orders / all orders |
| Commission | Revenue x seller's commission rate |
| RFM | Recency (days since last order), Frequency (orders), Monetary (spend); log-scaled, standardised, K-Means with k=4, clusters named Champions / Loyal / At Risk / Lost by their mean R, F, M |
| Cohort retention | % of customers whose first order was in month M who ordered again in month M+n |
| Pareto / ABC | Products ranked by revenue; A = first 70% of cumulative revenue, B = next 20%, C = rest |
| Support / Confidence / Lift | Support = pair orders / all orders; Confidence(A to B) = pair orders / orders with A; Lift = Confidence / (orders with B / all orders). Lift above 1 = bought together more than chance |
| Seller score | 35% average rating + 25% (1 - min-max return rate) + 20% (1 - min-max delivery days) + 20% min-max revenue |
| Forecast | Log-linear trend over the last 12 complete months x shrunk seasonal index; band from residual spread |
| Anomalous day | |z| > 3 of (daily revenue - 15-day rolling median) |
| Suspicious order | Top Isolation Forest scores on order total, items, lines, hour, COD flag, customer order count |
| Hit rate @K | Share of shoppers with at least one newly purchased item in their top-K recommendations |
| Recall @K | Share of a shopper's newly purchased items found in the top K |
| NDCG @K | Like hit rate but rewards ranking purchased items higher |
| Coverage | Distinct products appearing in top-K lists / catalogue size |
| CTR | Clicks / impressions of recommendation shelves |
| Quality score | Data-quality checks passed / checks run (information checks excluded) |

## Evaluation protocol for the recommender
Time-based split: models are fitted on orders before a cut-off, tested on the next 30 days. Only shoppers with 2+ earlier items and 1+ new item are evaluated (at most 3,000, sampled). Already-bought items are excluded. Blend weights are tuned on an *earlier* window (days -60 to -30) so the test window is untouched. Differences are reported with a paired bootstrap 95% confidence interval; if the interval includes zero the gain is not statistically distinguishable.
