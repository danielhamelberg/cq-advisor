# When can I skip the rest of the model calls?

Use `batches` when you have three inexpensive predictions per item, an optional model response for each, and a fixed set of possible answers. It helps with two different decisions.

- For **labeled history**, choose how strongly the model should influence the vote. Stop asking for historical model replies once every possible completion selects the same weight.
- For **new work**, supply the chosen weight and leave out entire requests whose replies cannot affect any decision. Keep the other requests unchanged, even if some individual questions in them are redundant.

For example, three routing rules might nominate different teams for a ticket. If every legal model reply would leave the same team in first place, its advice cannot change that assignment under the stated vote. A unanimous recommendation can still be wrong. If you have an authoritative answer already, use it directly.

## Try it locally

Extract the Advisor archive into an empty folder. From that folder in PowerShell, with Python 3.11 or 3.12, run

```powershell
Get-Content -Raw vote71/example.json | py -3.11 -B -m cq_advisor batches
Get-Content -Raw vote71/apply.json | py -3.11 -B -m cq_advisor batches
```

The example below simulates a reply to the first request. No model or service runs.

```powershell
$case = Get-Content -Raw vote71/example.json | ConvertFrom-Json
$answer = $case | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor batches | ConvertFrom-Json
$case.history = @([ordered]@{
  id = $answer.next.id
  digest = $answer.next.digest
  contract = $answer.contract
  fee = $answer.next.fee
  state = 'received'
  replies = @('B','C')
})
$case | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor batches
```

Expect a stop at weight 1 after spending one unit. In the separate apply example the second group can be omitted immediately. The first request still needs both rows in their original order. Use the actual model, full original prompt and output format chosen for the task. This program only reads the JSON and writes advice.

## Supply a request

Start from one of the two examples. IDs, scope and labels use up to 64 ASCII letters, digits, periods, underscores or hyphens, beginning with a letter or digit. Keep all item IDs unique and all group IDs unique. Declare 2 to 32 distinct labels, 1 to 128 groups with 1 to 64 rows each, at most 1,024 rows total. A fee is a positive integer up to a billion units. The budget is an integer from zero through one trillion units. The CLI accepts at most 262,144 input bytes for this operation. Use smaller archives when needed and treat each archive as a separate calibration.

1. Set a specific scope. Mark `current` and `reviewed` true only after checking evidence, outcomes, costs and the intended use. The three votes are opinions and can be correlated. The first opinion breaks a three-way tie. Never copy a vote merely to give it more influence.
2. Keep the exact original order and context within each group. Replace the illustrative digest with the lowercase SHA256 of the fixed request, including model, prompt, decoding settings and ordered items. If an answer source depends on other batches, or grouping changes, the comparison needs a new review. The advisor cannot inspect external requests or authenticate a supplied digest.
3. For `calibrate`, include a verified historical `label` per row. For `apply`, remove every historical label and provide an integer `weight` from 0 to 3. Start with an empty `history`. Preserve the returned contract and the complete request outside the advisor.
4. An `ask` proposes a whole batch. If authorized, verify its digest and record the actual fee and replies in that order. Supply one allowed label per row. An incomplete or malformed batch is a paid `unparsed` event with an empty replies list. Its rows fall back to the local vote. Preserve the failure. Do not retry or report a missing answer as agreement.
5. Re-submit the entire request with the new event appended. A `review` result leaves the decision open. Recheck scope, inputs or funding without silently dropping charges. A `stop` gives either a selected weight or the proposed decisions. The contract binds parameters and batch order. Keep an independent append-only history because the stateless program cannot detect history deletion, forged observations or duplicated evidence under different IDs.

## What the guarantee covers

The model contributes zero to three votes for its reply. A positive contribution wins any tie it participates in. On history, compare total correct first, then fewer correct local decisions displaced, fewer rows on which a host reply could matter and finally smaller weight. The `bounds` give lower and upper margins for the pairs (0,1), (0,2), (0,3), (1,2), (1,3) and (2,3). One correct result counts as the number of items plus one. Each displaced correct result subtracts one. The last two tie preferences are applied after that comparison.

For each unanswered row the program evaluates both weights on the **same** possible reply. It takes the least favorable margin on each row and adds those margins. If every rival loses even then, no combination of the remaining legal replies changes the winner. A missing reply has the same vote effect as echoing the local result.

### Can the remaining budget establish a weight?

Before recommending a calibration purchase, the advisor checks whether paying for it would leave any chance of settling the choice. A whole batch can improve a pair's worst margin by at most its margin range. For each comparison, the advisor gives the opening batch its full range and allows fractional purchases of later batches in order of range per fee. It even allows different comparisons to get different favorable replies. These assumptions can only overstate the improvement. If every weight still falls short against at least one rival, that opening appears in `budget_excluded`. Existing receipts still count in full.

For example, consider four batches costing one unit each with a single row per batch. Each local vote is A, A, B and the four correct labels are A, A, B, B. With one unit left, no single reply can establish a weight. The advisor returns `review` with reason `budget` and keeps that unit unspent.

Among the remaining candidates, the suggested next batch has the greatest sum of unresolved margin ranges per fee across weights without a proven superior. That ordering is a heuristic. The bound can miss unproductive openings and a purchase can still leave the decision unresolved. Real purchases always use whole batches.

The guarantee assumes unrestricted label sequences, a stable archive, independent requests and no other downstream effect of a reply. It concerns a fixed decision procedure. It gives no probability that the result is correct, no promise of generalization, and no authority to spend, execute or change audit state. Keep the earlier archive for rollback.
