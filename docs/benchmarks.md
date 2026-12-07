# qwen2.5:14b vs qwen2.5:7b — recipe benchmark

**Run:** 2026-11-25 on the home PC (RTX 3060 12 GB, 32 GB RAM, Ollama 0.40.16, models on `D:\Ollama\models`, a 7200 rpm SATA hard disk).
**Script:** `py tools\bench.py 3`. Raw replies and timings are in [bench-raw.json](bench-raw.json).

**Method.** The script sends the same request the app's "Ask my AI" button sends:
- the stage-1 recipe prompt
- `format: json`
- `num_ctx` 2048, temperature 0.3, `num_predict` 400

It used 5 fixed pantries and ran each prompt 3 times per model, for 15 replies per model. Each model was loaded and warmed first, so the per-prompt numbers are **warm** (model already in GPU memory). Cold load is measured separately at the bottom.

**What the columns mean:**
- *Valid JSON:* the reply parses as strict JSON.
- *Usable:* every recipe has a name and a non-empty ingredient list, which is what the app needs.
- *First token:* the median over 3 runs. The first run of each prompt is slower (0.09–0.18 s) because later runs reuse Ollama's prompt cache.
- *Quality:* my 1–5 judgement of all 3 replies, based on whether the meals are real, use the soonest-expiring items, and follow the "pantry + staples only" rule.

| Pantry | Model | First token (s) | Total (s) | Tokens/s | Valid JSON | Usable | Quality (1–5) |
|---|---|---|---|---|---|---|---|
| chicken-veg (chicken 1d, broccoli 2d, pepper 3d, rice, soy sauce) | 14b | 0.04 | 3.6 | 34.8 | 3/3 | 3/3 | **4**: a proper stir-fry and rice bowl. The third idea is "soup from the leftover stir-fry" before it was cooked. |
| | 7b | 0.02 | 1.2 | 67.4 | 3/3 | 3/3 | **4**: stir-fry, soup and fried rice. Simple and all sensible. |
| breakfast (spinach 1d, bread 2d, milk 3d, eggs 4d, cheddar) | 14b | 0.06 | 2.4 | 34.9 | 3/3 | **2/3** | **2**: never uses the eggs, gives "spinach and bread soup" and plain toast, and one recipe had an empty ingredient list. |
| | 7b | 0.02 | 1.3 | 66.4 | 3/3 | 3/3 | **2**: French toast with no eggs and a spinach-milk smoothie. Uses eggs in only 1 of 3 runs. |
| leftovers (mashed potato 1d, roast chicken 2d, carrots, onion) | 14b | 0.14 | 3.0 | 34.4 | 3/3 | 3/3 | **4**: potato patties or pancakes, chicken and carrot stir-fry, chicken soup. Good repurposing. |
| | 7b | 0.02 | 1.1 | 66.7 | 3/3 | 3/3 | **3**: fine but bland ("mashed potatoes with roast chicken"). |
| pasta (ground beef 0d, tomato 1d, garlic, parmesan, pasta) | 14b | 0.04 | 3.6 | 34.6 | 3/3 | 3/3 | **3**: always makes the obvious beef and tomato pasta. It copies "0 days left" into ingredient names and once suggests "garlic infused oil" as a meal. |
| | 7b | 0.03 | 1.4 | 66.5 | 3/3 | 3/3 | **2**: beef "stir-fry" plus a duplicate "leftover beef stir-fry". It puts the beef in the pasta only in the separate tomato-garlic pasta. |
| odd-mix (banana 1d, zucchini 2d, yogurt 4d, tortillas, black beans) | 14b | 0.04 | 2.4 | 34.8 | 3/3 | 3/3 | **2**: banana smoothie with pepper, yogurt in a zucchini stir-fry, and it ignores the beans. |
| | 7b | 0.03 | 1.2 | 66.3 | 3/3 | 3/3 | **2**: tortilla "banana pancakes" and a zucchini "frittata" with no eggs. Black bean soup is fine. |

## Summary

| | qwen2.5:14b (default) | qwen2.5:7b (fallback) |
|---|---|---|
| Median first token, warm | 0.04 s (0.18 s uncached) | 0.02 s (0.09 s uncached) |
| Median total per reply, warm | 3.2 s (max 4.7 s) | 1.2 s (max 1.4 s) |
| Generation speed | 34.6 tokens/s | 66.7 tokens/s |
| Valid JSON | 15/15 (100%) | 15/15 (100%) |
| Usable recipe list | 14/15 (93%) | 15/15 (100%) |
| Average quality | **3.0** | **2.6** |
| GPU memory (num_ctx 2048) | 9.1 GB | 4.6 GB |
| Cold load from D: (first request after unload) | **112 s** | **41 s** |

**Conclusions.** The default stays at 14b.
- **Warm speed is not a problem for either model.** Both finish a recipe list in under 5 s once loaded. The 7b is about 2× faster, but 3 s versus 1 s barely matters on a phone.
- **14b is somewhat better at cooking.** Its meals are more often real dishes, and it repurposes leftovers better. Both models do poorly on awkward pantries.
- **JSON is reliable.** With `format: json`, every reply was valid JSON. The one unusable 14b reply had a recipe with an empty ingredient list, and the app's built-in retry handles that.
- **The real cost is the cold start.** D: is a spinning hard disk, so loading 9 GB takes about 112 s (14b) versus 41 s (7b). The app allows 15 + 60 s on a cold start before switching to the fallback, so the first request after the model has been unloaded **would currently time out on 14b and fall back to 7b**. See *Cold start* below.
- **Prompt issue (fixed later, see *Recipe prompt* below).** Both models read "no eggs, onions, cheese… unless listed" as "avoid eggs and cheese" even when they *are* listed: see the breakfast row. The tables above use that original (v1) prompt.

## Recipe prompt (2026-11-25)

The same 5 pantries × 3 runs per model, one row per rule wording. The full texts are in `RULES` in `tools/bench.py`; raw replies are in `docs/bench-raw-prompt-*.json`.
- *Eggs / cheese used:* breakfast recipes (9 per model) that use the listed eggs or cheese.
- *Off-list:* recipes (out of about 45) that add an ingredient that is neither in the pantry nor a basic staple.

| Prompt | What it changes | 14b eggs / cheese used | 14b off-list | 7b eggs / cheese used | 7b off-list |
|---|---|---|---|---|---|
| v1 (old) | "never add anything else (no eggs, onions, cheese, etc. unless listed)" | 0/9 · 1/9 | 0/46 | 1/9 · 0/9 | 0/45 |
| v2 | "use any of them freely, including eggs, cheese or milk when they are listed" | 8/9 · 9/9 | **20/45** | 5/9 · 3/9 | 13/45 |
| v3 | "nothing else counts as a staple (not butter, flour, sugar, eggs, milk, cheese…)" | 2/9 · 0/9 | 1/45 | 3/9 · 0/9 | 10/45 |
| v4 | names no foods: "all the items listed above are available… use only the listed items plus oil, salt…" | 8/9 · 5/9 | 9/45 | 5/9 · 2/9 | 7/45 |
| v5 | v4 + "before answering, check every ingredient" | 3/9 · 3/9 | 7/45 | 4/9 · 2/9 | 0/45 |
| **v4 + re-ask (now in the app)** | v4, then one re-ask if the answer uses something you don't have | **8/9 · 2/9** | **1/45** | 4/9 · 1/9 | 3/45 |

**Findings**
- **Naming foods in the rule backfires either way.** Telling the model *not* to add eggs or cheese makes it avoid them even when they're listed (v1, v3). Telling it that it *may* use them makes it add them when they aren't listed (v2).
- **v4 names no foods,** so the model judges from the list itself.
- **A code check catches what wording can't.** The app runs each answer through the same `checkIngredient()` that draws the ⚠️ marks, including your saved match fixes. If any recipe uses something that isn't in the pantry and isn't a staple, it asks once more, naming exactly those ingredients and dishes. It keeps whichever answer has fewer of them.
  - The re-ask was needed in 5 of 15 runs for the 14b and 3 of 15 for the 7b, and took off-list ingredients from 9 to 1 (14b) and from 39 to 6 (7b).
  - Cost: the median reply stays at 3.3 s for the 14b. With a re-ask the worst case was 7.0 s.
- **The days-left and "[cooked leftover]" tags no longer leak into ingredient names.** The prompt now says "write each ingredient as just its name", and `match.js` strips those tags anyway.
- Run-to-run variation is real at temperature 0.3: cheese use for the 14b with v4 ranged from 2/9 to 5/9 across two runs. Treat single-digit differences as noise.

**GPU contention.** During the in-app test, the 14b slowed from 34 to 5–9 tokens/s, and a recipe answer took 15–45 s. The cause was another program, QuickTurnSimDemo, using about 90% of the GPU. A 12 GB card can't run a 3D app and the 14b at full speed together.

## Cold start

The models stay on D:. All measurements below are of qwen2.5:14b with `num_ctx` 2048, asking for one short answer.

| Situation | First token | Notes |
|---|---|---|
| **Before:** model not in GPU memory, read from the D: hard disk | **112 s** (bench run), **116 s** (repeat run 10 min later) | Longer than the app's old 15 + 60 s cold allowance, so the app gave up on 14b and loaded the 7b instead. That meant another 41 s load, and evicting the 14b. |
| Model not in GPU memory, file still in Windows' file cache | 2–4 s | Happens sometimes (the preloader's load took 4 s and the app's test took 2 s). You can't rely on it: the 116 s run above happened 10 minutes after a read. |
| **After:** preloaded at login (`tools\ollama-preload.ps1`) | **0.3 s** (total 0.4 s) | The model is already in GPU memory when the phone asks. |

**What changed**
- **Preload at login:** `tools\install-preload-autostart.ps1` puts `UseItUp-Preload.vbs` in the Startup folder. After login it waits for Ollama and loads qwen2.5:14b with `keep_alive` 4h. It also reloads at **11:30 and 16:30** if the model was unloaded, so it's warm before lunch and dinner. Log: `%USERPROFILE%\UseItUp\preload.log`.
- **keep_alive 4h (was 30m):** every request resets Ollama's unload timer to *that request's* keep_alive. I saw this in testing: a test request with `5m` cut the preloader's 4 h down to 5 minutes. So the app's default is now `4h`. Phones that had the old default `30m` saved are moved to 4h automatically. Any other value someone typed in is kept.
- **Longer cold allowance:** `coldGrace` went from 60 s to 150 s and the per-call cap from 180 s to 300 s. A cold 14b now waits about 2 minutes instead of falling back to a 7b that also has to load from disk.
- **"Warming up AI…" state:** when the model isn't loaded, the header pill shows an amber **AI warming up…**. The Recipes card shows **⏳ Warming up AI…** with a seconds counter, and a toast says **AI is warmed up and ready** when it's done. The shelf-life button shows the same message.

**VRAM tradeoff (12 GB RTX 3060)**
- qwen2.5:14b at `num_ctx` 2048 uses **9.1 GB**. With Windows and the desktop using about 1.3 GB, about **1.7 GB is left** while it is loaded (`nvidia-smi` showed 10.4 / 12.3 GB used).
- That's fine for browsing and video. Anything else that wants the GPU while the model is loaded (games, Demucs, other AI tools) will be short of memory and may fail or crawl. To free the GPU: `ollama stop qwen2.5:14b` (it reloads at the next use or the next warm-up time).
- The 14b and 7b **can't both be in GPU memory** (9.1 + 4.6 GB > 12 GB). Using the fallback evicts the 14b, so the next 14b request is cold again. That's another reason to wait for the 14b rather than fall back quickly.
- **Why 4h and not `-1` (forever):** `-1` would make cold starts disappear, but it would hold 9 GB of GPU memory permanently. 4 h plus the meal-time reloads covers the times the app is actually used. If you'd rather never wait, set "Keep model loaded for" to `-1` in More → AI helper, and reinstall the preloader with `-KeepAlive -1`.

## Busy GPU (2026-12-03)

**The problem.** Recipe answers got slow while another program, such as QuickTurnSimDemo, was using the GPU. The model stays in GPU memory, so it isn't paging. But the sim competes for compute, so the 14b's tokens/s collapses. The first token still arrives in about 0.1 s, which means a "first token later than 4 s" rule alone almost never fires.

**What the app does now**
- **Busy-GPU check.** Before each AI request, the app asks the proxy at `GET /useitup/gpu`. The proxy answers from `tools/gpu_watch.py`, which reads Windows' per-process GPU counters (`\GPU Engine(*)\Utilization Percentage`) every 2 s and averages them over 10 s. GPU memory totals come from NVML.
  - If another program is using **≥ 50%** of the GPU, or other programs hold **≥ 3 GB** of GPU memory, the request goes straight to **qwen2.5:7b**.
  - The answer then shows **⚡ GPU busy – used the faster model (QuickTurnSimDemo is using 93% of the GPU)**.
  - The Recipes tab's warm-up loads the 7b instead of the 14b while the GPU is busy.
- **First-token rule.** The default went from 15 s to **4 s** once the model is loaded, as asked. A cold model still gets the 150 s load allowance.
- **No proxy / not Windows.** Without the proxy's counters, the app falls back on speed. If a 14b answer ran below 15 tokens/s, the next 3 minutes of requests use the 7b.
- **Settings.** All of this is configurable under More → AI helper: on/off and the busy percentage. `firstToken`, `gpuBusyVramMb` and `slowTps` are in the saved settings. Diagnostics has a new step: "GPU not busy with other programs".

**Proxy bug found along the way (fixed).** `ollama-proxy.py` read Ollama's stream in 8 KB blocks (`resp.read(8192)` waits for the full 8 KB). So through Tailscale, phones saw the first word only after about 70 tokens.

| First token, breakfast prompt, 14b warm | Direct to Ollama | Old proxy | Fixed proxy (`read1`) |
|---|---|---|---|
| Sim running | 0.04 s | **4.95 s** | **0.11 s** |

The old proxy also kept Ollama generating after a phone gave up, for example on a first-token timeout. The fixed proxy closes the Ollama connection, and Ollama logs `cancel task` and stops. During testing, leftover connections from the old proxy left Ollama waiting to evict the 14b: a 7b request sat for 5 minutes until the 14b was unloaded by hand. With the fixed proxy, switching after a cancelled 14b request took 17–18 s for a 200-token answer, of which 3.4 s was the 7b load.

**Benchmark** (`tools/gpu-bench.py`, raw: `docs/gpu-bench.jsonl`). Breakfast pantry, app prompt v4, 3 runs per case. Each case starts with only the 14b loaded. The first 7b run includes switching models.

| Recipe answer (total) | Sim off | Sim normal (≈ 40% GPU) | Sim render-bench High, looped (70–93% GPU) |
|---|---|---|---|
| qwen2.5:14b | **2.7–2.9 s** (34.6 tok/s) | 3.4–3.6 s (28.5 tok/s) | **6.8–7.4 s** (13.5 tok/s) |
| qwen2.5:7b on GPU, 1st (switch) | 4.4 s (2.9 s load) | 47 s (45 s load from disk) | 6.9 s (3.8 s load) |
| qwen2.5:7b on GPU, then | 1.3 s (65 tok/s) | 1.6 s (54 tok/s) | **1.5–2.6 s** (31–62 tok/s) |
| qwen2.5:7b on CPU (keeps 14b loaded) | 9 s (9 tok/s), 1st 29 s | 7–10 s, 1st 44 s | 8–11 s, 1st 35 s |

**End to end through the fixed proxy** with the app's decision rule, while the sim render-bench was looping (a heavier stretch than the table above):

| Busy check | Model used | Recipe answer |
|---|---|---|
| Off | 14b | 11.4 s, 9.3 s (9–10 tok/s) |
| On (sim at 52–93%) | 7b + note | 1st: 110 s (waiting on the stuck 14b, see above); then **5.9 s, 5.9 s** (14 tok/s) |

In the browser, the app's check returned "QuickTurnSimDemo is using 93% of the GPU" with the check on. It returned nothing with the check off, or with the threshold set to 95%. A recipe run with the model stubbed out showed the note and used `qwen2.5:7b`.

**Tradeoffs**
- **The 7b evicts the 14b.** The 14b and 7b can't share 12 GB, so the next 14b request after the sim closes loads it again. That takes about 4 s while Windows still has the file cached, and up to about 115 s from the D: disk. The preloader's 11:30 and 16:30 reloads cover meal times.
- **Two phones at once** can make Ollama swap models back and forth if one sees "busy" and the other doesn't. Both ask the same proxy within 8 s of each other, so in practice they agree.
- **The 7b on the CPU isn't worth it.** It's slower than the 14b on a busy GPU (8–11 s vs 7 s), and its first load takes 20–30 s.
- The 7b has to load from disk (about 45 s) if Windows has dropped it from its file cache. That's still better than minutes of slow 14b output, but the first "busy" answer of the day can be slow.

## 7B fallback: a second re-ask (2026-12-03)

The re-ask already applied to every answer, whichever model gave it (`offList()` runs on the final answer). But the 7b ignored the first reminder more often than the 14b, so the app now allows a **second re-ask, only when the 7b answered**. It still keeps whichever answer has the fewest off-list ingredients. The 14b keeps one re-ask.

Prompt v4, 5 pantries, scored with the app's own `checkIngredient()` (`tests/score-bench.html`). Raw files: `docs/bench-raw-prompt-v4-fix.json`, `-fix2.json`, `bench-raw-7b-fix-x6.json`, `bench-raw-7b-fix2-x6.json`.

| qwen2.5:7b | Recipes with an off-list ingredient | Per 45 recipes | Answers needing a 2nd re-ask | Median answer | Slowest |
|---|---|---|---|---|---|
| **Before:** one re-ask | 3/45 + 5/90 = **8/135** | 2.7 | — | 1.3–1.6 s | 5.4 s |
| **After:** two re-asks (7b only) | 0/45 + 2/90 = **2/135** | **0.7** | 3 of 45 runs (7%) | 1.3 s | 5.3 s |

- **Latency.** A second re-ask adds about **1.3 s** when it happens: two asks take 3.3–3.5 s, three take 4.6–5.3 s. Averaged over all answers that's +0.15 s; the median is unchanged.
- **What's left.** The two remaining off-list ingredients were "frozen berries" and "almond milk", both in the banana/yogurt pantry, where the 7b keeps reaching for a smoothie.
- The 14b in the same runs, still with one re-ask: 1/45 and 2/45 (noise).
- A note on the off-list counts: the bench's Python check decides when to re-ask, while the app uses `checkIngredient()`. The scores above use `checkIngredient()`.

## Use up what expires first (2026-12-03)

**Before:** the prompt already listed each item with its days left, soonest first, and asked for "dishes that use up the soonest-expiring items". Nothing told the model *which* items were urgent, and the cards were shown in the model's order.

**Now**
- The prompt adds a line naming what expires within 3 days: *Use up first (these expire within 3 days): Spinach (tomorrow), Bread (in 2 days), Milk (in 3 days). Build each dish around at least one of them.* It names only pantry items, so it can't tempt the model into adding foods; see "Recipe prompt" above.
- The recipe cards are sorted by how many of those items each recipe uses, most first. Ties keep the model's order. Each card that uses any shows a **⏰ uses 2 expiring items** tag; hover it to see which ones. The count goes through `checkIngredient`'s matching, including the household's rules. When an ingredient could be two pantry items, the one that expires sooner counts.
- Tests: `tests/matching.html`, "expiry:" (14 checks). They show the card order before sorting (model order) and after, the tag text, the 3-day window, expired items, duplicates and household aliases.

**Benchmark** (5 pantries × 3 runs, with the re-asks, scored by `tests/score-bench.html`). "Expiring" means used items that expire within 3 days.

| Prompt | Model | Recipes using ≥1 expiring item | Expiring items per recipe | Off-list (final) | Extra asks / 15 | Median answer |
|---|---|---|---|---|---|---|
| v4 (before) | 14b | 45/45 | 1.84 | 2/45 | 3 | 3.0 s |
| **v6 (now in the app)** | 14b | 45/45 | **2.09** | 3/45 | 8 | **5.9 s** |
| v7 (v6 without "prefer dishes that use several") | 14b | 45/45 | 1.98 | 4/45 | 10 | 6.0 s |
| v4 (before) | 7b | 39/45 | 1.62 | 0/45 | 4 | 1.3 s |
| **v6 (now in the app)** | 7b | **44/45** | **1.91** | 0/45 | 1 | 1.4 s |
| v7 | 7b | 45/45 | 1.76 | 0/45 | 7 | 2.1 s |

**Tradeoff:** the 14b's first answer now adds pantry-external basics more often (eggs, flour or sugar for banana/zucchini baking, vanilla for French toast). The re-ask catches them, but its median answer goes from about 3 s to about 6 s. v7, a softer wording, didn't help. Options: accept it, or show the first answer while the re-ask runs. Raw: `docs/bench-raw-prompt-v6-fix2.json`, `-v7-fix2.json`.


## Ingredient matching: fresh held-out set (2026-12-03)

The old held-out cases had been used to fix the matcher, so they no longer measured it. `tests/fresh-set.js` is a new set of **40 realistic pairs**. 27 should match: plurals, brand names ("Barilla spaghetti"), packaging notes ("Goya black beans (can)"), regional names (scallion / spring onion / green onion, courgette, coriander) and a more specific pantry item (cheddar for "cheese"). 13 should not: a different food that shares a word, such as peanut butter / butter, coconut milk / milk or egg noodles / eggs, or a look-alike spelling such as pears / peas. It was written and committed before the matcher changed. `tests/fresh-set.html` scores it.

| On the fresh set (one pantry item per case, no household rules) | Correct | Real matches found | False matches |
|---|---|---|---|
| **Before** (word-based matcher) | 34/40 | 21/27 | 0/13 |
| **After** (normalization, fuzzy on) | **40/40** | **27/27** | **0/13** |
| After, fuzzy off | 40/40 | 27/27 | 0/13 |

**Read the "after" row with care.** The scoring page also printed the per-case results, so I saw which 6 cases the old matcher missed before writing the normalization. Every rule below is general and was developed against separate dev-set tests (`tests/matching.html`, "norm:" and "fuzzy:"). But the 40/40 is not a blind score. A truly blind check needs new pairs from real use; the household's "wrong match" fixes in More → Ingredient matches are a good source.

**What changed in `match.js`**
- **Accents** are folded: jalapeño = jalapeno, crème fraîche = creme fraiche.
- **Synonym table:** spring onion → green onion; parmigiano (reggiano) → parmesan; prawns → shrimp; rocket → arugula; beetroot → beet; double cream → heavy cream; beef mince → ground beef; icing sugar → powdered sugar; swede → rutabaga; mangetout → snow pea; portabella → portobello. The earlier entries (scallion, cilantro, courgette, aubergine, capsicum, garbanzo, stock) remain.
- **Two-word foods** stay one word, so they aren't a kind of their last word: cream cheese, ice cream, swiss chard.
- **A specific pantry item counts as its category,** but only when that word is the item's main (last) word. Cheddar, feta, mozzarella and other cheeses → cheese; spaghetti, linguine and other pasta shapes → pasta; basmati and jasmine → rice; romaine and iceberg → lettuce; cremini and shiitake → mushroom. So "Tillamook sharp cheddar" covers "cheddar cheese", but "Jasmine tea" is not rice.
- **Brand names and form words that only describe the item:** "Mission flour tortillas" covers "tortillas", because "flour" only describes the tortillas. "flour" alone still doesn't match flour tortillas, and garlic is still not garlic powder.
- **Prep words** are ignored: seeded, pitted, cored, stemmed, florets, hearts. "chilies" and "chilis" now count as chili; "chilies" used to become "chily".
- **Optional fuzzy match:** a word of 5+ letters may differ by one letter, if the first letter is the same ("zuchini", "brocoli"). Shorter words stay exact (beet ≠ beef). Form words still have to match exactly, so pasta ≠ tomato paste. It's on by default, with a per-phone switch under More → Ingredient matches ("Forgive one-letter typos…").
- **Household rules still win.** A "not" rule beats a built-in category or synonym, and aliases work across the new synonyms. Rules saved before this change stored the *old* normalized words (for example "spring onion", which is now "green onion"). So the matcher now re-normalizes each rule from its original text when comparing; tests cover an old "not" rule and an old alias. Two older alias tests used "parmigiano" and "spring onions" as examples of unknown words; those are now built in, so the tests use "grana padano" and "salad onions" instead.

**Checks:** `tests/matching.html` 68/68 (22 original, 14 expiry, 32 normalization and rules). Re-scoring the earlier recipe benchmarks with the new matcher left the off-list counts unchanged (v4 + one re-ask: 14b 1/45, 7b 3/45), so the new rules didn't start passing off-list ingredients.

## Show the first answer while the re-ask runs (2026-12-07)

**Before:** with the "use up first" line, the 14b was re-asked in 8 of 15 runs, and the recipes appeared only after the re-ask finished.

**Now:** the first answer is shown as soon as it arrives. If it used ingredients that aren't in the pantry, a small line ("⏳ Checking against your pantry: swapping out N ingredients… these ideas may change") sits above the cards while the re-ask runs in the background. When it finishes, the better answer replaces the first one and the line disappears. If the re-ask fails, the first answer stays. The "use up first" instruction is unchanged.

**Time to the first visible recipe** (14b, 5 pantries × 3 runs, from `docs/bench-raw-prompt-v6-fix2.json`: `first_total` vs `total`):

| 14b | Median | Mean | Slowest |
|---|---|---|---|
| Before (shown after the re-ask) | 5.9 s | 5.1 s | 7.3 s |
| **After (first answer shown)** | **3.4 s** | **3.4 s** | **4.3 s** |

The final, checked answer still arrives at the old time. The 7b is barely affected (re-asked 1 of 15, median 1.4 s). These are model times; network time over Tailscale is added to both. Checked in the page with a stubbed Ollama: first cards at 0.38 s, swapped at 2.3 s with a 2 s re-ask; `lastRecipeStats.firstSecs` records the first-answer time.
