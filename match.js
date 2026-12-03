// Use It Up: does a recipe ingredient match something in the pantry? Pure functions, shared by index.html and tests/matching.html.
//
// Rules (see README): an ingredient is "in the pantry" only if every meaningful word of it is part of the pantry item's
// name (so "chicken broth" != "chicken breast"), AND the pantry item's own form/variety words (powder, sauce, almond,
// peanut…) also appear in the ingredient (so "garlic" != "garlic powder"). Exception: an ingredient may name a cut
// ("chicken thighs") that a generic pantry item ("Chicken") doesn't specify.
//
// On top of that come the household's own match rules (shared between synced phones):
//   {kind:'alias', ing:'parmigiano', item:'parmesan'}  "parmigiano" counts as any pantry item matching "parmesan"
//   {kind:'not',   ing:'pepper',     item:'bell pepper'} "pepper" never matches a pantry item matching "bell pepper"
// `ing` and `item` are stored as normalized words (matchKey), so "Scallions" and "scallion" are the same rule.
//
// Normalization (2026-12): accents are folded (jalapeño = jalapeno), the synonym table maps regional names to one word,
// a few two-word foods are kept as one word ("cream cheese" is not a kind of "cheese"), a specific pantry item also
// counts as its category ("Tillamook cheddar" is cheese, "Barilla linguine" is pasta), a form word that only modifies
// the pantry item's main word doesn't block a match ("flour tortillas" are tortillas), and optionally one-letter typos
// in longer words are forgiven ("zuchini"). Measured on a held-out set: tests/fresh-set.html, docs/benchmarks.md.
const SYN = [[/\b(scallions?|spring onions?)\b/g, 'green onion'], [/\bcilantro\b/g, 'coriander'], [/\bcourgettes?\b/g, 'zucchini'], [/\baubergines?\b/g, 'eggplant'],
  [/\bcapsicums?\b/g, 'bell pepper'], [/\bchill?i(es|s)?\b/g, 'chili'], [/\byoghurt\b/g, 'yogurt'], [/\bgarbanzo( beans?)?\b/g, 'chickpea'], [/\b(stock|bouillon)\b/g, 'broth'],
  [/\bparmigiano( reggiano)?\b|\breggiano\b/g, 'parmesan'], [/\bprawns?\b/g, 'shrimp'], [/\brocket\b/g, 'arugula'], [/\bbeetroots?\b/g, 'beet'],
  [/\bdouble cream\b/g, 'heavy cream'], [/\b(minced beef|beef mince)\b/g, 'ground beef'], [/\bicing sugar\b/g, 'powdered sugar'], [/\bswedes?\b/g, 'rutabaga'],
  [/\bmangetouts?\b/g, 'snow pea'], [/\bportabellas?\b/g, 'portobello'],
  // two-word foods that are not a kind of their last word
  [/\bcream cheese\b/g, 'creamcheese'], [/\bice cream\b/g, 'icecream'], [/\bswiss chard\b/g, 'chard']];
// A pantry item named by one of these words also counts as the category (only when it's the item's main, last word,
// so "Jasmine tea" is not rice).
const KIND = {};
for (const [cat, list] of Object.entries({
  cheese: 'cheddar mozzarella parmesan feta gouda provolone brie havarti colby gruyere pecorino asiago manchego jack ricotta mascarpone halloumi emmental camembert burrata paneer cotija swiss',
  pasta: 'spaghetti penne fusilli linguine macaroni rigatoni fettuccine farfalle orzo lasagna tagliatelle ziti rotini',
  rice: 'basmati jasmine arborio', lettuce: 'romaine iceberg', mushroom: 'cremini portobello shiitake chanterelle porcini enoki',
  potato: 'russet', apple: 'honeycrisp fuji gala',
})) list.split(' ').forEach(w => { KIND[w] = cat; });
const STOP = new Set('heart floret seeded deseeded pitted cored stemmed whole fresh cooked leftover leftovers sliced slice raw ground large small baby organic the and with of boneless skinless chopped diced minced shredded grated frozen canned extra virgin low fat free unsalted salted dried cup tbsp tsp tablespoon teaspoon clove pound lb oz ounce pinch handful can package piece dash bunch head stick medium half optional taste some few plain lean thin thick ripe good quality cut bite size little more for serving about any your favorite leaf cubed crushed peeled trimmed halved rinsed drained melted softened beaten quartered torn mashed sifted toasted steamed boiled warm cold finely roughly thinly freshly splash drizzle sprinkle dollop knob'.split(' '));
const FORM = new Set('powder broth sauce paste juice flour vinegar oil ketchup jam jelly syrup soup puree extract flake cream seasoning mix cube dressing gravy salsa relish starch zest butter'.split(' '));
const ALT = new Set('almond coconut soy oat peanut cashew hazelnut sweet sour smoked'.split(' '));
const CUT = new Set('breast thigh wing drumstick leg fillet loin steak chop rib tender tenderloin shoulder belly roast'.split(' '));
const sing2 = w => /(us|ss|is)$/.test(w) ? w : w === 'leaves' ? 'leaf' : w.replace(/ies$/, 'y').replace(/oes$/, 'o').replace(/(ch|sh|x|z)es$/, '$1').replace(/s$/, '');
const words = s => { let t = String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\(.*?\)|\[.*?\]/g, ' ').replace(/:\s*\d+\s*days?\s*left/g, ' '); SYN.forEach(([re, to]) => { t = t.replace(re, to); });
  return t.split(/[^a-z]+/).filter(w => w.length > 2).map(sing2).filter(w => !STOP.has(w)); };
const matchKey = s => words(s).join(' ');
// Optional fuzzy matching: a word of 5+ letters may differ by one letter (same first letter): "zuchini" = "zucchini".
const MATCH_OPTS = { fuzzy: true };
const setMatchOptions = o => Object.assign(MATCH_OPTS, o);
function oneEdit(a, b) {   // Levenshtein distance <= 1
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0; while (i < a.length && i < b.length && a[i] === b[i]) i++;
  return a.slice(i + 1) === b.slice(i + 1) || a.slice(i) === b.slice(i + 1) || a.slice(i + 1) === b.slice(i);
}
const sameWord = (a, b) => a === b || (MATCH_OPTS.fuzzy && a.length >= 5 && b.length >= 5 && a[0] === b[0] && oneEdit(a, b));
function itemMatches(ingW, itemName) {
  const iw0 = words(itemName); if (!iw0.length || !ingW.length) return false;
  const head = iw0[iw0.length - 1], iw = KIND[head] && !iw0.includes(KIND[head]) ? iw0.concat(KIND[head]) : iw0;   // "Tillamook cheddar" is also cheese
  const has = w => iw.some(x => sameWord(w, x));
  const itemHasCut = iw.some(w => CUT.has(w));
  if (ingW.some(w => !has(w) && !(CUT.has(w) && !itemHasCut))) return false;   // unexplained extra word in the ingredient
  // pantry item is a specific form/variety the ingredient doesn't ask for ("Garlic powder" for "garlic"). A form word that
  // only modifies the item's main word is fine when the ingredient asks for that main word ("Flour tortillas" for "tortillas").
  if (iw0.some((w, k) => (ALT.has(w) || (FORM.has(w) && !(k < iw0.length - 1 && !FORM.has(head) && ingW.some(x => sameWord(x, head))))) && !ingW.includes(w))) return false;
  // the ingredient must name something the item *is*, not just what it's made with: "flour" is not "Flour tortillas"
  return ingW.some(w => has(w) && !(FORM.has(w) && w !== head && !iw.slice(iw0.length).includes(w)));
}
function isStaple(s) {
  s = String(s).toLowerCase();
  // "pepper" alone / black / white / cracked / ground pepper is a seasoning; bell, chili, ghost… pepper is a vegetable
  if (/\b(black|white|cracked|ground|cayenne)\s+pepper\b|\bsalt\s*(and|&)\s*pepper\b|\bpepper\s+flakes?\b|^\W*(\d[\d\/. ]*\s*(tsp|tbsp|teaspoons?|tablespoons?|pinch(es)?)?\s*(of\s+)?)?pepper\W*$/.test(s)) return true;
  return /(^|\W)(oil|salt|water|spices?|seasoning|paprika|cumin|oregano|thyme|basil|cinnamon|cayenne|turmeric|nutmeg|rosemary|herbs?|garlic powder|onion powder|chili powder|chili flakes?)(\W|$)/.test(s);
}
// A saved rule's words, normalized with *today's* rules: a rule saved before a synonym or stop word was added
// ("spring onion", now "green onion") must keep working. The original text (ingLabel/itemLabel) is preferred when present.
const NORM = new Map();
const normKey = s => { s = String(s || ''); if (!NORM.has(s)) { if (NORM.size > 2000) NORM.clear(); NORM.set(s, matchKey(s)); } return NORM.get(s); };
const ruleIng = r => normKey(r.ingLabel || r.ing), ruleItem = r => normKey(r.itemLabel || r.item).split(' ');
// Does this pantry item satisfy this ingredient, after the household's rules?
function itemSatisfies(ing, itemName, rules = []) {
  const key = matchKey(ing), w = key ? key.split(' ') : [];
  if (!w.length) return false;
  const mine = (rules || []).filter(r => r && ruleIng(r) === key);
  if (mine.some(r => r.kind === 'not' && itemMatches(ruleItem(r), itemName))) return false;
  return itemMatches(w, itemName) || mine.some(r => r.kind === 'alias' && itemMatches(ruleItem(r), itemName));
}
// The pantry item an ingredient matches (fresh ones first), or null.
function findItemIn(ing, items, rules, isFresh, fresh = true) {
  return items.find(it => isFresh(it) === fresh && itemSatisfies(ing, it.name, rules)) || null;
}
// -> 'have' | 'expired' | 'staple' | 'similar' (right ingredient, wrong form) | 'missing'
function checkIngredientIn(ing, items, rules, isFresh) {
  if (!words(ing).length) return 'staple';
  if (findItemIn(ing, items, rules, isFresh, true)) return 'have';
  if (findItemIn(ing, items, rules, isFresh, false)) return 'expired';
  if (isStaple(ing)) return 'staple';
  return nearItemIn(ing, items, rules, isFresh) ? 'similar' : 'missing';
}
// A fresh pantry item that shares a word with the ingredient (a look-alike), unless a rule says it isn't one.
function nearItemIn(ing, items, rules, isFresh) {
  const w = words(ing), key = w.join(' '), nots = (rules || []).filter(r => r && r.kind === 'not' && ruleIng(r) === key);
  return items.find(it => isFresh(it) && words(it.name).some(x => w.includes(x)) && !nots.some(r => itemMatches(ruleItem(r), it.name))) || null;
}
// ---- "use up what expires first" ----
// The fresh pantry items a recipe uses that expire within `within` days, each counted once. When an ingredient could be
// either of two items ("cheese": cheddar or parmesan), the one that expires sooner is the one it uses up.
function expiringUsedIn(ingredients, items, rules, isFresh, daysLeftOf, within = 3) {
  const soon = items.filter(it => isFresh(it) && daysLeftOf(it) <= within).sort((a, b) => daysLeftOf(a) - daysLeftOf(b));
  const all = items.filter(isFresh).sort((a, b) => daysLeftOf(a) - daysLeftOf(b));
  const out = [];
  for (const ing of ingredients || []) {
    const it = all.find(x => itemSatisfies(ing, x.name, rules));
    if (it && soon.includes(it) && !out.includes(it)) out.push(it);
  }
  return out;
}
// Recipes sorted by how many soon-expiring items they use (most first; ties keep the model's order).
// Each recipe gets .expiring = [names]. Returns a new array.
function sortByExpiring(recs, items, rules, isFresh, daysLeftOf, within = 3) {
  return (recs || []).map((r, k) => ({ r: { ...r, expiring: expiringUsedIn(r.ingredients, items, rules, isFresh, daysLeftOf, within).map(it => it.name) }, k }))
    .sort((a, b) => (b.r.expiring.length - a.r.expiring.length) || (a.k - b.k)).map(x => x.r);
}
const expiringTag = n => n ? `uses ${n} expiring item${n > 1 ? 's' : ''}` : '';
if (typeof module !== 'undefined') module.exports = { words, matchKey, setMatchOptions, itemMatches, isStaple, itemSatisfies, findItemIn, checkIngredientIn, nearItemIn, expiringUsedIn, sortByExpiring, expiringTag };
