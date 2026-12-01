"""Monthly view of the ooni-4 classes, for the page's time filter and frequency graphs.

Inputs (production extracts, one file per month):
  k_invalid_month_<YYYY-MM>.tsv.gz   invalid-certificate groups (sql_production/k_invalid_month.sql)
  t_totals_month_<YYYY-MM>.tsv.gz    TLS observations per country (the denominator)
Each month's groups go through the same classifier as the rest of the page (classify_invalid.py,
with its baselines from the 12-month extracts), so the monthly numbers add up to the page's.

Output: monthly.json with
  months                         ["2025-10", ...]
  totals[cc]                     TLS observations per month
  series[class][cc]              observations per month (local_blockpage, redirected, security_product)
  sites[class]                   [cc, site, category-free key, month bitmask] for the site layers
  devices                        [cc, asn, vendor, product, month bitmask]

usage: python3 monthly.py WORKDIR CODE_DIR MONTHLY_DIR OUT_JSON
"""
import collections, csv, glob, gzip, json, os, re, sys

W, CODE, MDIR, OUT = sys.argv[1:5]
sys.argv = [sys.argv[0], W]  # classify_invalid reads its workdir from argv[1]
sys.path.insert(0, CODE)
csv.field_size_limit(10**9)
import classify_invalid as ci  # noqa: E402  (runs the 12-month classification once, for the baselines)

months = sorted(re.search(r"(\d{4}-\d{2})", os.path.basename(f)).group(1) for f in glob.glob(f"{MDIR}/k_invalid_month_*.tsv.gz"))
CLASSES = ("local_blockpage", "redirected", "security_product")
series = {c: collections.defaultdict(lambda: [0] * len(months)) for c in CLASSES}
totals = collections.defaultdict(lambda: [0] * len(months))
site_mask = {c: collections.defaultdict(int) for c in ("local_blockpage", "redirected")}
device_mask = collections.defaultdict(int)


def rows(path):
    with gzip.open(path, "rt", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)


for i, m in enumerate(months):
    for r in rows(f"{MDIR}/t_totals_month_{m}.tsv.gz"):
        totals[r["probe_cc"]][i] += int(r["tls_obs"])
    n = 0
    for r in rows(f"{MDIR}/k_invalid_month_{m}.tsv.gz"):
        cls, sub = ci.classify(r)
        n += 1
        if cls not in CLASSES:
            continue
        series[cls][r["probe_cc"]][i] += int(r["obs"])
        if cls in site_mask:
            site_mask[cls][(r["probe_cc"], r["sni"])] |= 1 << i
        else:
            device_mask[(r["probe_cc"], r["probe_asn"], sub, ci.product(r["issuer"], sub))] |= 1 << i
    print(f"{m}: {n:,} groups", flush=True)

out = {"months": months,
       "totals": dict(totals),
       "series": {c: dict(v) for c, v in series.items()},
       "sites": {c: [[cc, sni, mask] for (cc, sni), mask in v.items()] for c, v in site_mask.items()},
       "devices": [[cc, asn, vendor, product, mask] for (cc, asn, vendor, product), mask in device_mask.items()]}
json.dump(out, open(OUT, "w"), separators=(",", ":"))
glob_tot = [sum(v[i] for v in totals.values()) for i in range(len(months))]
for c in CLASSES:
    s = [sum(v[i] for v in series[c].values()) for i in range(len(months))]
    print(c, " ".join(f"{100 * a / b:.2f}%" if b else "-" for a, b in zip(s, glob_tot)))
print({c: len(v) for c, v in out["sites"].items()}, "site rows;", len(out["devices"]), "device rows;", os.path.getsize(OUT), "bytes")
