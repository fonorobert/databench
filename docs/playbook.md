# Playbook: running a research project

How to scrape sites with the web browser, sync the results into Grist, and combine them there with CSVs and your own notes. Install everything first with the [quickstart](../README.md).

- Part 1 is the checklist to repeat for each new research project.
- The sync script never changes between projects. Each project is one new row in the `Sync` table.

## 1. New project checklist

The example is buying a car.

### 1.1 Build the sitemap in Web Scraper

A "sitemap" is Web Scraper's word for a scraping project: a tree of links to follow and values to collect.

- [ ] Check that the site's terms allow scraping.
- [ ] Open the site in the web browser, then Web Scraper icon → **Advanced** → **Create**. Name it simply, e.g. `cars`.
- [ ] Build the tree. What you put under a link is collected from the page it opens.

**A list where everything is on one page.** Add an **Element** (under `…`) that selects two whole items, so it finds the rest. Under it, add the texts and the item's link. Without the element, values from different items don't stay together in one row.

**A page per item, reached through categories.** For example, boot sizes per car model:

```
brand  (link, tap two brands)
└─ model  (link, tap two models)
   ├─ title   (text)   Audi A3 Boot Dimensions
   ├─ width   (text)   98 cm
   └─ height  (text)   46 cm
```

- [ ] For a table with labels on the left and values on the right, add each value as its own text. The table button expects headings at the top.
- [ ] Capture the site's structured make and model as `raw_name`, not the ad title. Titles are nearly all unique and can't be mapped.
- [ ] Name fields simply: `raw_name`, `year`, `km`, `price`. In Grist, other characters become underscores, so `model-href` becomes `model_href`.
- [ ] Check with **Data preview**, then **Scrape** → **Start scraping**. Keep the request interval at 2 seconds or more.
- [ ] Tap **CSV** when it's done.

To copy or share a sitemap, use **Export sitemap** (under `…`), and **Import sitemap** when creating one.

### 1.2 Connect it to Grist

- [ ] Create a Grist document for the project, e.g. `Cars`, and copy its document ID.
- [ ] Add a row to `Sync` in `Research hub`:

| Column | Example | Notes |
|---|---|---|
| `name` | cars | Any label |
| `enabled` | ✓ | Untick to pause |
| `sitemap` | cars | The sitemap's name in Web Scraper |
| `target_doc` | | The project document's ID |
| `target_table` | Listings_raw | Start with a capital. Created if missing |
| `match_on` | model-href | Comma-separate several, e.g. `make,model`. A link named `model` gives the field `model-href` |
| `mapping` | | Only to rename or drop fields, e.g. `{"ar": "price", "junk": null}` |
| `history` | ✓ | Logs every changed value, see 1.6. Best ticked before the first sync |

The script fills in `last_run_id`, `last_sync`, `rows_sent` and `status`. It runs every five minutes. To preview first, leave `enabled` unticked and run this on the VM:

```bash
databench sync --only cars --dry-run
databench sync --only cars
```

The new table holds everything as text, exactly as scraped, plus a `last_seen` date. Don't edit those columns: the next sync overwrites them. Columns you add yourself are left alone.

### 1.3 Add the other sources

- [ ] `Models`: one row per model generation, with a `name` column.
- [ ] `Aliases`: `raw_name`, `year_from` (Integer), `year_to` (Integer), `model` (Reference to Models).
- [ ] `Safety`, `Reliability`, etc.: import the CSVs, then add a `model` column (Reference to Models).

Link on generation, not year. Safety ratings usually cover a whole generation, so matching on the exact year misses most of them.

### 1.4 Add formula columns to `Listings_raw`

`km_num` (Numeric), and the same for `price_num` using `$price`:

```python
import re
digits = re.sub(r"\D", "", $km or "")
return int(digits) if digits else None
```

This removes everything except digits, so it suits whole numbers like "149 000 km", not decimals.

`year_num` (Integer):

```python
import re
found = re.search(r"(19|20)\d\d", $year or "")
return int(found.group()) if found else None
```

`model` (Reference to Models):

```python
for a in Aliases.lookupRecords(raw_name=$raw_name):
  if $year_num and a.year_from <= $year_num <= a.year_to:
    return a.model
return None
```

`safety` (Integer), and the same for each other source:

```python
return Safety.lookupOne(model=$model).rating if $model else None
```

`first_seen` (DateTime) is a **trigger formula**, applied to new records only:

```python
NOW()
```

Rows loaded before you add this column stay blank.

Finally add plain columns for yourself, such as `my_notes` and `my_score`.

### 1.5 Build the pages

- [ ] **Shortlist:** `Listings_raw` with the raw columns hidden, your filters saved, and `last_seen` limited to the past few days so removed ads disappear.
- [ ] **Needs mapping:** `Listings_raw` filtered to an empty `model`. Add the missing names to `Aliases` and the rows fill in at once.

### 1.6 Use the history

With `history` ticked, `Listings_raw` always holds the latest values and `Listings_raw_history` gets one row per changed value:

| record | field | old_value | new_value | changed_at |
|---|---|---|---|---|
| (link to the listing) | price | 3 890 000 Ft | 3 590 000 Ft | 2026-12-27 |

Unchanged values aren't logged, so the table stays small. Together the two tables give you any earlier state: start from the current row and undo the changes made after the date you want.

**See one listing's history:** on the Shortlist page, add a widget showing `Listings_raw_history` and set **Select By** to the listings widget. Clicking a listing then shows only its changes.

**Add history columns to `Listings_raw`:**

`first_price` (Numeric), the price when first scraped:

```python
import re
log = Listings_raw_history.lookupRecords(record=$id, field="price", order_by="changed_at")
first = next((h.old_value for h in log if h.old_value), $price)
digits = re.sub(r"\D", "", first or "")
return int(digits) if digits else None
```

`price_change` (Numeric), negative after a price drop:

```python
if $price_num is None or $first_price is None:
  return None
return $price_num - $first_price
```

`price_changes` (Integer), how many times it changed:

```python
len(Listings_raw_history.lookupRecords(record=$id, field="price"))
```

**Avoid noise:** fields that change on every visit, such as "posted 3 days ago" or a view counter, fill the log. Drop them with `mapping`, e.g. `{"posted": null}`.

## 2. Looking after it

| Task | How |
|---|---|
| Check health | `databench status`, or the `status` column in `Sync` |
| Read the sync's log | `databench logs sync` |
| Load the newest file again | `databench sync --only cars --force` |
| Get newer data | Scrape again, then tap **CSV** again |
| Finish a project | Untick `enabled` |
| Back up, update or upgrade | See the [README](../README.md) |
| Clean up old files | Delete them under **Files** in the panel on the left edge of the web browser. Keep any that haven't been synced |

## 3. When something goes wrong

| Status or symptom | Likely cause |
|---|---|
| `The newest file has no rows` | The site's layout changed, or it blocked the scraper. Check **Data preview**, or use a longer request interval |
| `No file called ... yet` | Tap **CSV** in Web Scraper after the scrape. `databench sync --files` lists what's there. `sitemap` must be the sitemap's name |
| `This row was for Maxun` | It's from an older version of databench. Build a sitemap and fill in `sitemap`, or untick `enabled` |
| `match_on column ... is missing` | The field name differs from the column. Compare with `--dry-run` |
| `ignored fields: ...` | A new scraped field with no column. Add a Text column with that name if you want it |
| `HTTP 401` or `403` | Wrong API key, or it can't access that document. For a wrong key, run `databench connect` |
| `HTTP 404` from Grist | Wrong `target_doc` or control document ID |
| Duplicate rows | The `match_on` value changes between runs, e.g. tracking codes in the URL. Match on an ad ID instead |
| Values from different items end up in one row, or one item in several | Put the values under an **Element** that selects the whole item, see 1.1 |
| The web browser hangs on "Waiting for stream" | Close all its tabs on your device and open it again. If that doesn't help, add `/?offscreen_worker=false` to its address, which draws the picture in a simpler way |
| The web browser is stuck or black | Reload the page. If that doesn't help: `databench compose restart web-browser`. This stops a running scrape |

## 4. Limits to know about

- **Scrapes don't start by themselves.** Scheduling needs Web Scraper's paid cloud.
- **With `history` ticked, all new files are loaded in order.** Without it, only the newest one is.
- **History starts when you tick it.** Ticking it later doesn't recover earlier values.
- **History needs Text columns.** If you change a scraped column to another type, its changes are no longer logged. Convert in a formula column instead.
- **Blank scraped values don't erase old ones.** If a price disappears from an ad, Grist keeps the last known price.
- **Removed ads stay in the table, and removal isn't logged as a change.** `last_seen` tells you when an ad was last found.
