# Did the importer preserve column order?

An importer must preserve the order of two columns. Desk 1 can inspect the incoming file once before access expires. Desk 2 can inspect only the stored output. A reversal calls for a mapping review. This synthetic check covers header order alone.

Start with [the empty history](examples/handoff.json). The four equally weighted possibilities cover both incoming orders and both importer behaviors. Either header alone leaves one case for each decision. Comparing the headers resolves all four cases for 3 of the 5 available price units. Skipping desk 1 resolves none.

## What to expect at each step

The [revised history](examples/handoff_revised.json) records two readings and a correction. For the intermediate steps, consider only the events through that row and use the desk shown.

| Last event | Desk | Expected advice | Slots left by desk | Price left |
|---|---|---|---|---|
| None | 1 | `experiment` — read `source_header` for 1. Neither value settles the decision. | 1, 2 | 5 |
| `source_record` | 2 | `experiment` — read `output_header` for 2. Either value settles the decision. | 0, 2 | 4 |
| `output_record` | 2 | `inactive` — the order changed from `qty,sku` to `sku,qty`. Recommend `review_mapping`. | 0, 1 | 2 |
| `wrong_batch` | 2 | `unresolved` — withdraw the prior recommendation and suggest no further purchase. | 0, 1 | 2 |

The operator discovered that the source reading belonged to another batch and explicitly withdrew it. Only `output_record` remains active. Both `sku_first_preserved` and `qty_first_reversed` predict that output and they disagree on the decision. The remaining 2 units could pay for another output reading, but it would repeat the same observation. The source window has closed and there is no refund.

These are hand-derived expectations under the [handoff contract](HANDOFF-21.md). A recommendation spends nothing and authorizes no change.
