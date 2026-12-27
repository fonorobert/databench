#!/usr/bin/env python3
"""maxun2grist: copy the latest Maxun results into Grist, driven by a Grist table.

  maxun2grist.py                 sync every enabled row of the Sync table
  maxun2grist.py --only NAME     sync one row (by its name column)
  maxun2grist.py --force         sync again even if the run was already loaded
  maxun2grist.py --dry-run       show what would be sent, write nothing
  maxun2grist.py --robots        list Maxun robots and their IDs
  maxun2grist.py --init          create the Sync table, or add columns it is missing

Settings come from environment variables:
  GRIST_URL  GRIST_API_KEY  GRIST_CONTROL_DOC  MAXUN_URL  MAXUN_API_KEY
  MAXUN_TZ (optional, default UTC: the time zone of Maxun's container)

With history ticked in the Sync table, every changed value is also logged to
<target_table>_history, and all runs since the last sync are loaded in order.
"""
import argparse, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

SYNC_TABLE = "Sync"
SYNC_COLUMNS = [
    ("name", "Text"), ("enabled", "Bool"), ("robot_id", "Text"),
    ("target_doc", "Text"), ("target_table", "Text"), ("match_on", "Text"),
    ("list_name", "Text"), ("mapping", "Text"), ("history", "Bool"),
    # Written by this script:
    ("last_run_id", "Text"), ("last_sync", "DateTime:UTC"),
    ("rows_sent", "Int"), ("status", "Text"),
]
HISTORY_COLUMNS = [
    ("record", "Ref:{table}"), ("match_key", "Text"), ("field", "Text"),
    ("old_value", "Text"), ("new_value", "Text"),
    ("changed_at", "DateTime:UTC"), ("run_id", "Text"),
]
BATCH = 500


class SyncError(Exception):
    pass


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Missing setting: {name}")
    return value.rstrip("/")


def call(method, url, headers, body=None):
    """JSON request with retries for temporary failures."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json", **headers}
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=120) as res:
                raw = res.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code not in (429, 502, 503, 504) or attempt == 3:
                raise SyncError(f"{method} {url} -> HTTP {e.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 3:
                raise SyncError(f"{method} {url} -> {e}")
        time.sleep(2 ** attempt)


def grist(method, path, body=None):
    return call(method, f"{env('GRIST_URL')}/api/docs/{path}",
                {"Authorization": f"Bearer {env('GRIST_API_KEY')}"}, body)


def maxun(path):
    return call("GET", f"{env('MAXUN_URL')}/api/{path}", {"x-api-key": env("MAXUN_API_KEY")})


# ---------- Maxun side ----------

def parse_time(text):
    """Maxun stores times as text such as '12/27/2026, 6:00:00 PM'."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    for fmt in ("%m/%d/%Y, %I:%M:%S %p", "%m/%d/%Y, %H:%M:%S", "%d/%m/%Y, %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        raise SyncError(f"Can't read the run time {text!r} from Maxun")


def run_epoch(run):
    zone = ZoneInfo(os.environ.get("MAXUN_TZ", "").strip() or "UTC")
    return int(parse_time(run.get("finishedAt")).replace(tzinfo=zone).timestamp())


def pending_runs(robot_id, last_run_id, history, force):
    """Runs still to load, oldest first. Without history only the latest matters."""
    runs = maxun(f"robots/{urllib.parse.quote(robot_id)}/runs")["runs"]["items"]
    good = sorted((r for r in runs if r.get("status") == "success"), key=run_epoch)
    if not good:
        raise SyncError(f"No successful runs yet ({len(runs)} in total)")
    if force:
        return good[-1:]
    ids = [r["runId"] for r in good]
    if last_run_id in ids:
        good = good[ids.index(last_run_id) + 1:]
    elif last_run_id:                               # last loaded run was deleted in Maxun
        good = good[-1:]
    return good if history else good[-1:]


def extract_rows(run, list_name=""):
    """Return the captured rows. Lists win; single captured texts are the fallback."""
    data = run.get("data") or {}
    if isinstance(data, list):                      # shape shown in Maxun's older docs
        return [r for r in data if isinstance(r, dict)]
    for key in ("listData", "textData"):
        captured = data.get(key) or {}
        if isinstance(captured, list):
            groups = {"": captured}
        else:
            groups = {k: v for k, v in captured.items() if isinstance(v, list)}
            if captured and not groups:             # one flat row
                groups = {"": [captured]}
        groups = {k: [r for r in v if isinstance(r, dict)] for k, v in groups.items()}
        groups = {k: v for k, v in groups.items() if v}
        if list_name and list_name in groups:
            return groups[list_name]
        if groups and not list_name:
            if len(groups) > 1:
                raise SyncError(f"Robot captured several lists, set list_name to one of: {', '.join(groups)}")
            return next(iter(groups.values()))
    if list_name:
        raise SyncError(f"No list called {list_name!r} in the latest run")
    return []


# ---------- Grist side ----------

def column_id(field):
    """Turn a field name into a valid Grist column ID."""
    cid = re.sub(r"\W+", "_", field, flags=re.ASCII).strip("_") or "field"
    if cid[0].isdigit():
        cid = "c" + cid
    return "source_id" if cid.lower() == "id" else cid


def rename_fields(rows, mapping):
    """Apply the mapping. A field mapped to null is dropped."""
    out = []
    for row in rows:
        new = {}
        for field, value in row.items():
            target = mapping.get(field, field)
            if target is None or value is None or value == "":
                continue
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            new[column_id(target)] = value
        if new:
            out.append(new)
    return out


def ensure_table(doc, table, rows, dry_run):
    """Return {lowercase id: column info}. Creates a missing table, all Text."""
    tables = {t["id"] for t in grist("GET", f"{doc}/tables")["tables"]}
    if table not in tables:
        if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", table):
            raise SyncError(f"target_table {table!r} must start with a capital letter "
                            "and use only letters, digits and _")
        fields = list(dict.fromkeys(k for r in rows for k in r))
        columns = [{"id": f, "fields": {"label": f, "type": "Text"}} for f in fields if f != "last_seen"]
        columns.append({"id": "last_seen", "fields": {"label": "last_seen", "type": "DateTime:UTC"}})
        print(f"  {'would create' if dry_run else 'creating'} table {table}: {', '.join(c['id'] for c in columns)}")
        if dry_run:
            return {c["id"].lower(): {"id": c["id"], "formula": False, "type": c["fields"]["type"]} for c in columns}
        grist("POST", f"{doc}/tables", {"tables": [{"id": table, "columns": columns}]})
    cols = grist("GET", f"{doc}/tables/{table}/columns")["columns"]
    return {c["id"].lower(): {"id": c["id"], "formula": bool(c["fields"].get("isFormula") and c["fields"].get("formula")),
                                "type": c["fields"].get("type")} for c in cols}


def build_records(rows, columns, match_on, seen_at):
    """Split rows into require/fields, dropping what the table can't take."""
    keys = []
    for k in (column_id(k.strip()) for k in match_on.split(",") if k.strip()):
        info = columns.get(k.lower())
        if not info or info["formula"]:
            raise SyncError(f"match_on column {k!r} is missing from the table or is a formula")
        keys.append(info["id"])
    if not keys:
        raise SyncError("match_on is empty")
    records, ignored, no_key = {}, set(), 0
    for row in rows:
        clean = {}
        for field, value in row.items():
            info = columns.get(field.lower())
            if info and not info["formula"]:
                clean[info["id"]] = value
            else:
                ignored.add(field)
        if any(k not in clean for k in keys):
            no_key += 1
            continue
        require = {k: clean.pop(k) for k in keys}
        if "last_seen" in columns:
            clean[columns["last_seen"]["id"]] = seen_at
        records[tuple(str(v) for v in require.values())] = {"require": require, "fields": clean}
    return list(records.values()), sorted(ignored), no_key


def as_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def find_changes(records, current, columns, run_id, when):
    """Compare scraped records with what Grist holds. One log row per changed value."""
    text_columns = {c["id"] for c in columns.values() if c["type"] in ("Text", "Any", "Choice")}
    keys = list(records[0]["require"])
    known = {tuple(as_text(r["fields"].get(k)) for k in keys): r for r in current}
    log = []
    for rec in records:
        key = tuple(as_text(rec["require"][k]) for k in keys)
        old = known.get(key)
        if not old:
            continue                                # new row, nothing to compare
        for field, value in rec["fields"].items():
            before, after = as_text(old["fields"].get(field)), as_text(value)
            if field in text_columns and before != after:
                log.append({"require": {"record": old["id"], "field": field, "run_id": run_id},
                            "fields": {"match_key": " | ".join(key), "old_value": before,
                                       "new_value": after, "changed_at": when}})
    return log


def ensure_history(doc, table):
    history = f"{table}_history"
    if history not in {t["id"] for t in grist("GET", f"{doc}/tables")["tables"]}:
        grist("POST", f"{doc}/tables", {"tables": [{"id": history, "columns": [
            {"id": c, "fields": {"label": c, "type": t.format(table=table)}} for c, t in HISTORY_COLUMNS]}]})
        print(f"  created table {history}")
    return history


def put_records(doc, table, records):
    for i in range(0, len(records), BATCH):
        grist("PUT", f"{doc}/tables/{table}/records", {"records": records[i:i + BATCH]})


# ---------- The sync ----------

def sync_one(cfg, args, save):
    """Sync one row of the Sync table. save() writes progress back to that row."""
    for field in ("robot_id", "target_doc", "target_table", "match_on"):
        if not str(cfg.get(field) or "").strip():
            raise SyncError(f"{field} is empty")
    try:
        mapping = json.loads(cfg.get("mapping") or "{}")
        assert isinstance(mapping, dict)
    except (ValueError, AssertionError):
        raise SyncError('mapping must be a JSON object, e.g. {"cim": "title"}')

    history = bool(cfg.get("history"))
    runs = pending_runs(cfg["robot_id"].strip(), cfg.get("last_run_id"), history, args.force)
    if not runs:
        print("  no new run")
        return
    if args.dry_run:
        runs = runs[-1:]
    list_name = (cfg.get("list_name") or "").strip()
    loads = [(run, rename_fields(extract_rows(run, list_name), mapping)) for run in runs]
    every_row = [row for _, rows in loads for row in rows]
    if every_row:                                   # a new table gets the fields of all runs
        columns = ensure_table(cfg["target_doc"].strip(), cfg["target_table"].strip(), every_row, args.dry_run)
    for run, rows in loads:
        if rows:
            load_run(cfg, args, run, rows, columns, history, save)
        elif run is runs[-1]:
            raise SyncError("Latest run captured 0 rows. The site may have changed or blocked the robot")


def load_run(cfg, args, run, rows, columns, history, save):
    doc, table = cfg["target_doc"].strip(), cfg["target_table"].strip()
    when = run_epoch(run)
    records, ignored, no_key = build_records(rows, columns, cfg["match_on"], when)
    if not records:
        raise SyncError(f"None of the {len(rows)} rows has a value for match_on ({cfg['match_on']})")

    notes = []
    if ignored:
        notes.append(f"ignored fields: {', '.join(ignored)}")
    if no_key:
        notes.append(f"{no_key} rows without match_on skipped")
    if args.dry_run:
        print(f"  would send {len(records)} rows. First one:")
        print("  " + json.dumps(records[0], ensure_ascii=False))
        return
    if history:
        history_table = ensure_history(doc, table)
        current = grist("GET", f"{doc}/tables/{table}/records")["records"]
        changes = find_changes(records, current, columns, run["runId"], when)
        # Log first: if the next step fails, a retry finds the same changes and
        # overwrites the same log rows instead of losing or doubling them.
        put_records(doc, history_table, changes)
        notes.insert(0, f"{len(changes)} changes logged")
    put_records(doc, table, records)
    status = "; ".join(["OK"] + notes)
    print(f"  {len(records)} rows, {status}")
    save({"last_run_id": run["runId"], "last_sync": int(time.time()),
          "rows_sent": len(records), "status": status})


def init_control(doc):
    columns = [{"id": c, "fields": {"label": c, "type": t}} for c, t in SYNC_COLUMNS]
    if SYNC_TABLE not in {t["id"] for t in grist("GET", f"{doc}/tables")["tables"]}:
        grist("POST", f"{doc}/tables", {"tables": [{"id": SYNC_TABLE, "columns": columns}]})
        print("Created the Sync table")
        return
    have = {c["id"] for c in grist("GET", f"{doc}/tables/{SYNC_TABLE}/columns")["columns"]}
    missing = [c for c in columns if c["id"] not in have]
    if missing:
        grist("POST", f"{doc}/tables/{SYNC_TABLE}/columns", {"columns": missing})
    print("Sync table is up to date" + (f", added: {', '.join(c['id'] for c in missing)}" if missing else ""))


def main():
    ap = argparse.ArgumentParser(description="Copy the latest Maxun results into Grist")
    ap.add_argument("--only", metavar="NAME")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--robots", action="store_true")
    ap.add_argument("--init", action="store_true")
    args = ap.parse_args()

    if args.robots:
        for r in maxun("robots")["robots"]["items"]:
            print(f"{r['id']}  {r['name']}")
        return 0
    control = env("GRIST_CONTROL_DOC")
    if args.init:
        init_control(control)
        return 0

    todo = [r for r in grist("GET", f"{control}/tables/{SYNC_TABLE}/records")["records"]
            if (r["fields"]["name"] == args.only if args.only else r["fields"]["enabled"])]
    if not todo:
        print("Nothing to sync")
        return 1 if args.only else 0
    failed = 0
    for rec in todo:
        cfg = rec["fields"]
        print(f"{cfg['name'] or 'row ' + str(rec['id'])}:")

        def save(values, row=rec["id"]):
            if not args.dry_run:
                grist("PATCH", f"{control}/tables/{SYNC_TABLE}/records",
                      {"records": [{"id": row, "fields": values}]})

        try:
            sync_one(cfg, args, save)
        except Exception as e:                      # one bad row must not stop the others
            failed += 1
            message = str(e) if isinstance(e, SyncError) else f"{type(e).__name__}: {e}"
            print(f"  ERROR {message}")
            save({"status": f"ERROR {message}"[:500]})
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SyncError as e:
        sys.exit(f"ERROR {e}")
