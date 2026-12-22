"""Sort the untrusted issuers that named the site they answered for (j_untrusted_named.tsv) into public CAs
the probe didn't know (probe-side), known products, government-looking and other wide ones.

From the hackathon session log, 2026-10-12 11:43:26 UTC (inline Python). Verbatim except: paths come from
the arguments, and the three counts are also written to untrusted_named_counts.json (on the day they were
copied by hand into state_ca.py).

usage: CCADB_CSV=... python3 untrusted_named_counts.py WORKDIR CODE_DIR
"""
import json
import sys as _sys
W, CODE = _sys.argv[1], _sys.argv[2]
_sys.argv = [_sys.argv[0], W]  # classify_invalid reads its workdir from argv[1]
import csv, re, sys
sys.path.insert(0, CODE); import classify_invalid as ci
csv.field_size_limit(10**9)
rows = list(csv.DictReader(open(f"{W}/j_untrusted_named.tsv"), delimiter="\t", quoting=csv.QUOTE_NONE))
GOV = re.compile(r"government|ministry|minist|national|state|gov\b|\.gov|federal|republic|presiden|police|military|army|"
                 r"telecommunication regulat|regulator|kazakhstan|qaznet|belarus|iran|turkmen|uzbek|tajik|kyrgyz|azerbaijan|"
                 r"china|cnnic|vietnam|cuba|venezuela|syria|ethiopia|rwanda|minis", re.I)
def cn(s):
    m = re.search(r"CN=([^,]+)", s); return m.group(1) if m else s
def org(s):
    m = re.search(r"O=([^,]+)", s); return m.group(1) if m else ""
print(len(rows), "untrusted issuers that named the site they answered for")
public = vend = gov = other = 0
flag = []
for r in rows:
    i = cn(r["issuer_full"])
    if i.strip().lower() in ci.PUBLIC_CA_NAMES or ci.issuer_valid_snis[i] >= ci.PUBLIC_ISSUER_MIN_SNIS:
        public += 1; continue          # a public CA the probe's bundle did not know: probe-side
    v = ci.vendor(i)
    if v: vend += 1; continue
    if GOV.search(r["issuer_full"]): gov += 1; flag.append(("GOV?", r))
    elif int(r["nets"]) >= 3 or int(r["sites"]) >= 20: other += 1; flag.append(("WIDE", r))
print(f"public CAs (probe-side) {public}, known products {vend}, government-looking {gov}, other wide {other}")
for tag, r in sorted(flag, key=lambda x: -int(x[1]["nets"]))[:40]:
    print(f'{tag:5s} nets={r["nets"]:>4} sites={r["sites"]:>5} ccs={r["ccs"]:>3} [{r["top_ccs"][:22]:22s}] ctrl ok/fail={r["ctrl_ok"]}/{r["ctrl_fail"]} | CN={cn(r["issuer_full"])[:40]} O={org(r["issuer_full"])[:40]}')
json.dump({"untrusted_named_issuers": len(rows), "public_probe_side": public, "known_products": vend},
          open(f"{W}/untrusted_named_counts.json", "w"))
