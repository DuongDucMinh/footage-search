# Bag-query pilot · 2026-12-10

## Scope and setup

Compared the running app before the change with the working-tree implementation on an isolated snapshot. Both runs used the same 10 ready upload clips and 475 scoped observations from `data/local`; the final app used the copied snapshot at `/private/tmp/footage-couple-qa-release` on port 8767. A SQLite backup plus copied run/source media created the snapshot at `/private/tmp/footage-couple-qa-snapshot` (about 237 MB). The user's app on port 8765 and its VPS tunnel were left running.

The snapshot is a pilot corpus, not a fully labeled benchmark. Results below report returned cards and reviewed examples; they do not establish corpus recall or production precision.

## Paired query results

The baseline was queried through the app already running on port 8765. Final queries used the same model endpoint, clip scope and default BM25 settings on the isolated port 8767 app.

| Query | Baseline parse → cards | Final parse → cards | Observation |
| --- | --- | --- | --- |
| `cặp` | `pair` → 3 | `pair` → 79 | Final results concern bag/case facts; the old three sunglasses/trousers matches disappeared. |
| `Tìm người mang cặp` | `carrying a bag` → 17 | `mang cặp` / `carrying a pair` → 79 | Broad class finds backpacks, briefcases and generic bags. The M004 briefcase evidence enters the result set, but visual review cannot confirm the item at that resolution. |
| `Tìm người mang ba lô` | `wearing a backpack` → 17 | `mang ba lô` / `carrying a backpack` → 20 | The restored user verb now accepts carried, held and worn forms. |
| `Tìm người mang ba lô sau lưng` | — | `mang ba lô sau lưng` / `carrying a backpack on the back` → 0 | No caption in this corpus states the required back location explicitly. |
| `Tìm người đeo ba lô` | `wearing a backpack` → 17 | `đeo ba lô` / `wearing a backpack` → 15 | Specific worn-backpack query remains narrower than `mang`. |
| `Tìm người xách ba lô` | `wearing a backpack` → 17 | `xách ba lô` / `holding a backpack` → 0 | No hand-carried-backpack positive was confirmed in this corpus. Zero is not evidence that the system handles that case successfully. |
| `Tìm người cầm cặp tài liệu` | `holding a briefcase` → 1 | `cầm cặp tài liệu` / `holding a briefcase` → 1 | Same M004 evidence remains; its crop is too small to verify the claimed briefcase. |
| `Tìm người cầm cặp kính` | `holding glasses` → 0 | `holding glasses` → 0 | Glasses remain outside the bag-family query. |
| `Tìm người cầm cặp và đeo ba lô` | — | two correctly restored conditions → 59 | Model criteria order is mapped back to the source object/actions; the result cards can be partial on either condition. |

Final broad `cặp` searches retrieved 121 candidate observations from 475 scoped observations and returned 79 tracks. `coverage.verification_partial` was true, so results are not exhaustive. The broad query did not select any Qwen verifier calls; rule-based matches rely on indexed captions/facts and still need visual confirmation.

Example final trace IDs: `cặp` `3f959585d2de47e2a784304150b4151f`; `mang cặp` latest `3af8ae0d891a441796d2fe190408dd1c`; `mang ba lô` latest `35c4b17f24b74e85946070d0b384be25`; `mang ba lô sau lưng` `935ce6b8deaf40e4bcc2d4481ec13ed4`; `xách ba lô` `7334b5f6690e4904adb57f3badcd86b2`; `cầm cặp tài liệu` `8709bee5e589455dbb970e82e7259dd4`.

## Visual spot-check

Reviewed 12 returned cards from the final broad `mang cặp` pool using the target crop and the full-frame preview. The sample was selected to cover backpacks, shoulder bags, hand-carried bags, totes and the briefcase case; it was not random.

| Evidence | Clip / offset | Review |
| --- | --- | --- |
| `814093afabf8469e87ce921e441de074` | G329 · 0.000 s | Confirmed duffel carried over shoulder. |
| `0b6e8635cb0f4be18e40e19c96f44104` | G639 · 0.000 s | Confirmed backpack over shoulder. |
| `d1f176537afb44198f0b271600431023` | M004 · 0.000 s | Confirmed purple backpack and shoulder strap. |
| `c3251aba0abf42299885f48b5d4897e5` | M002 · 15.167 s | Confirmed black shoulder bag. |
| `846516907b1c4151abef8386f3c2685d` | M002 · 12.000 s | Confirmed white tote being carried. |
| `782096efb25840c5a21ff63ed3fa7de4` | M002 · 14.833 s | Unknown; crop does not clearly show the claimed brown bag or hand contact. |
| `7351b390d07343a39e939bd9604e319c` | M004 · 28.833 s | Unknown; neither crop nor full-frame preview clearly shows the claimed briefcase. |
| `48df6f91a06c498bb66c2186ddaba5a9` | M002 · 14.167 s | Unknown; the alleged white cloth/bag is too small and blurred. |
| `e919cbcb25f0432fa5077c99f35c93a7` | G421 · 11.333 s | Unknown; bag ownership/strap is not clear in the crop. |
| `4c1b2103e3034de493da0f837f6804` | M002 · 0.000 s | Unknown; target and claimed shoulder bag are too small in frame. |
| `4202e72a6f7048e5b698411e1dd71842` | M004 · 27.000 s | Unknown; the yellow item is visible but its type and ownership are unclear. |
| `0aab15ee716f47b3ba281d677f6201ea` | M004 · 16.667 s | Unknown; claimed hand-carried dark bag is not clear in the crop. |

Five of 12 were visually confirmed; seven remain unknown because the images are too small, blurred or ambiguous. No reviewed card was a definite false positive, but this small, selected sample cannot estimate precision for all 79 results. The previously flagged ambiguous evidence `39014cda10bd4f8bb8f065f04f337f39` (“bag or item”) and `6bfff9e4131440b98f86e3ce017f42ac` (“possibly patterned bag”) no longer appear in the final result set.

## Verification

- `.venv/bin/python -m pytest -q` — 241 passed after the suffix and back-location fixes.
- `.venv/bin/python -m pytest -q tests/test_bag_intent.py tests/test_hybrid_pilot.py tests/test_subject_evidence.py` — 120 passed after the final parser refinement.
- `.venv/bin/python -m compileall -q footage_search/bag_intent.py footage_search/models.py footage_search/retrieval.py` — passed.
- The final isolated app used port 8767 and a separate data root. It has been stopped after testing; port 8765 and the Qwen tunnel were not stopped.

The parser keeps actions that follow the object (`ba lô xách tay`, `cặp tài liệu cầm tay`) and requires explicit back-location wording for `sau lưng`; merely naming a backpack does not satisfy the location. Unit tests also cover mixed criteria returned in a different order from the user's phrase.

See the behavior and acceptance cases in [Spec 003](specs/003-caption-and-hybrid-search.md).
