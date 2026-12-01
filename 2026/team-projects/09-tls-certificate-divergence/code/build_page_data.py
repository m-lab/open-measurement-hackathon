"""Assemble public/aagbsn/data/tls_divergence.json for the ooni-4 page from the analysis outputs.

Only aggregates and public identifiers go out: site names, countries, network numbers, issuer
names of public CAs, OONI measurement ids (public on OONI Explorer). No probe ids, no IPs, and no
interception-device serials or organisation CA names (see classify_invalid.py).

usage: python3 build_page_data.py WORKDIR SCT_RESULTS_JSON CCADB_CSV LOG_LIST_JSON OUT_JSON
"""
import collections
import json
import re
import os
import sys
import time

W, SCT, CCADB_CSV, LOG_LIST, OUT = sys.argv[1:6]
PERIOD = os.environ.get("PERIOD", "May and October 2026")
SOURCE = os.environ.get("SOURCE_HTML", "")
inv = json.load(open(f"{W}/invalid_classified.json"))
cands = json.load(open(f"{W}/valid_chain_candidates.json"))
ct = json.load(open(f"{W}/ct_check.json"))
sct = {(r["sni"], r["leaf_fp"]): r for r in json.load(open(SCT))}
import csv
csv.field_size_limit(10**9)
TRUST_FIELDS = ("Mozilla Status", "Chrome Status", "Apple Status", "Microsoft Status", "Status of Root Cert")
TRUSTED_CA_NAMES = set()  # CAs in a browser or OS root programme: a certificate they sign passes a browser's chain check
with open(CCADB_CSV, newline="", encoding="utf-8") as f:
    ccadb_owner = {}
    for r in csv.DictReader(f):
        ccadb_owner[r["SHA-256 Fingerprint"].lower()] = r["CA Owner"]
        if any((r.get(k) or "").startswith(("Trusted", "Included")) for k in TRUST_FIELDS) and r["Revocation Status"] != "Revoked":
            TRUSTED_CA_NAMES.add(r["Certificate Name"].strip().lower())


def trusted(issuer):
    return issuer.strip().lower() in TRUSTED_CA_NAMES


import ipaddress
CERTNAMES = json.load(open(os.environ["CERTNAMES_JSON"])) if os.environ.get("CERTNAMES_JSON") else {}
ISSUER_OWNER = {}
with open(CCADB_CSV, newline="", encoding="utf-8") as f:
    owners = collections.defaultdict(collections.Counter)
    for r in csv.DictReader(f):
        owners[r["Certificate Name"].strip()][r["CA Owner"]] += 1
    ISSUER_OWNER = {n: c.most_common(1)[0][0] for n, c in owners.items()}


def covers(name, sni):
    name, sni = name.lower().strip(), sni.lower().strip()
    if name.startswith("ip "):
        try:
            return ipaddress.ip_address(name[3:]) == ipaddress.ip_address(sni)
        except ValueError:
            return False
    if name == sni:
        return True
    return name.startswith("*.") and sni.count(".") == name.count(".") and sni.split(".", 1)[1] == name[2:]


def cert_fields(sni, issuer, subject, failures, sample):
    """What the row's certificate was issued for, and whether the row is red: red if and only if a CA that
    browsers trust issued a certificate covering the requested domain (and the chain is not unknown to the probe)."""
    e = CERTNAMES.get(sample) or {}
    same = e and e.get("cn", "") == subject and e.get("issuer", "") == issuer  # the sample shows this row's certificate
    names = ([subject] if subject else []) + ([x for x in e.get("san", []) if x != subject] if same else [])
    out = {"names": names[:12], "n_names": len(names)}
    if not names:
        if same and e.get("subject_dn"):
            out["subject_dn"] = e["subject_dn"]
        elif same:
            out["no_names"] = True  # empty subject, issuer and SAN, checked in the raw certificate
    if not issuer and same and e.get("issuer_dn"):
        out["issuer_dn"] = e["issuer_dn"]
    # browsers match the requested name against the SAN list only (the CN is ignored), so coverage uses the SAN of
    # this row's own certificate; when the sample shows a different certificate the SAN is unknown and nothing is claimed
    san = [x for x in e.get("san", []) if x] if same else []
    out["covers"] = any(covers(n, sni) for n in san)
    out["expired"] = "ssl_invalid_certificate" in failures  # expired or not yet valid: a browser would refuse it
    out["red"] = bool(trusted(issuer) and "ssl_unknown_authority" not in failures and out["covers"])
    return out
loglist = json.load(open(LOG_LIST))

classes = inv["classes"]
order = ["local_blockpage", "redirected", "untrusted_other", "security_product", "site_inconsistent", "probe_side",
         "broken_everywhere"]
order = [k for k in order if k in classes]
divergent = sum(classes[k]["obs"] for k in order if k != "broken_everywhere")

bp_cc = collections.Counter()
for x in inv["cases"].get("local_blockpage", []):
    bp_cc[x["cc"]] += 1


# issuer names that are safe to show among unexplained untrusted issuers: products, blockpages, test CAs;
# anything else may be an organisation's own CA and is withheld
SHOWABLE = re.compile(r"block|zapret|ideco|ruckus|omniaccess|arista|torproject|signal|staging|let.s encrypt|"
                      r"localhost|parking|isp\.local|^$|^[0-9.]+$", re.I)


NOTES = {
    "AS749 ": " [DoD-registered address space: here fake addresses from a VPN/proxy app or injected by DNS, not the DoD]",
}
SIGNAL_HOSTS = re.compile(r"(^|\.)signal\.org$")


def annotate(served):
    return [s + next((n for k, n in NOTES.items() if s.startswith(k)), "") for s in served]


def trim_cases(cls, n):
    out = []
    for x in inv["cases"].get(cls, [])[:n]:
        row = {k: x[k] for k in ("cc", "sni", "obs", "probes", "issuers", "served_from", "first", "last", "samples")}
        row["category"] = category(x["sni"], x["cc"])
        row["trusted"] = [trusted(i) for i in x["issuers"]]
        row.update(cert_fields(x["sni"], x.get("issuer", ""), x.get("subject", ""), x.get("failures", []), (x["samples"] or [""])[0]))
        row["served_from"] = annotate(row["served_from"])
        if SIGNAL_HOSTS.search(x["sni"]) and "Signal Messenger" in x["issuers"]:
            row["note"] = "Signal's own CA, trusted by Signal's apps: expected outside Mozilla's list"
        if cls == "untrusted_other":
            row["issuers"] = sorted({i if SHOWABLE.search(i) else "(organisation CA, name withheld)" for i in x["issuers"]})
        out.append(row | {"networks": x["networks"]})
    return out


EXCLUDE_SNIS = {"cloudflare-ech.com"}  # a test endpoint, not a website
asn_names_any = {}
with open(f"{W}/c_invalid.tsv", newline="") as f_:
    for r_ in csv.DictReader(f_, delimiter="\t", quoting=csv.QUOTE_NONE):
        asn_names_any.setdefault(r_["probe_asn"], r_["probe_org"].replace('\\"', '"'))
valid = []
for c in cands:
    if c["score"] < 2 or c["sni"] in EXCLUDE_SNIS:
        continue
    r = sct.get((c["sni"], c["leaf_fp"]))
    if r and r.get("found"):
        known = [s for s in r["scts"] if s.get("known_log")]
        sct_txt = f'{r["verified_scts"]}/{r["sct_count"]} verified' + (
            f' ({", ".join(r["verified_operators"])})' if r["verified_operators"] else "")
        if r["sct_count"] and len(known) < r["sct_count"]:
            sct_txt += f' · {r["sct_count"] - len(known)} from retired logs'
        # a failure is an SCT from a listed log that does not verify, or no SCTs at all;
        # SCTs from logs since retired cannot be checked against the current list
        sct_ok = r["sct_count"] > 0 and not any(x.get("known_log") and not x.get("verified") for x in r["scts"])
    else:
        sct_txt, sct_ok = None, None
    valid.append({"trusted": True, "root": c.get("root"), "owner": c.get("owner"), "usual_roots": c.get("usual_roots", []),
                  "net_list": [[a, asn_names_any.get(a, "")] for a in c.get("asns", [])][:50], "sni": c["sni"], "countries": c["countries"], "networks": c["networks"], "issuer": c["issuer"],
                  "usual_issuers": c["usual_issuers"], "served_from": f'AS{",".join(c["served_from_asns"][:3])} {c["an_ip_org"]}',
                  # the leaf's actual issuer, found in the raw chain by the SCT check
                  "ccadb": ccadb_owner.get((r or {}).get("issuer_fp") or c["inter_fp"].lower()),
                  "sct": sct_txt, "sct_ok": sct_ok, "first": c["first"], "last": c["last"], "sample": c["sample"],
                  "score": c["score"]})
# the ones that need a human first: no verified SCTs, or an undisclosed intermediate
valid.sort(key=lambda x: (x["sct_ok"] is not False and x["ccadb"] is not None, -x["score"]))
n_bad = sum(1 for x in valid if x["sct_ok"] is False or not x["ccadb"])
n_checked = sum(1 for x in valid if x["sct"] is not None)

gov = [g for g in ct["government_ca_chains"]]
undisclosed = [u for u in ct["undisclosed_intermediates"] if not any(s in EXCLUDE_SNIS for s in u["top_snis"])]
gov_owners = sorted({g["ca_owner"] for g in gov})

stats = [
    {"value": f'{divergent:,}', "label": "invalid-certificate observations that diverge from what other vantage points see"},
    {"value": f'{classes.get("local_blockpage", {}).get("snis", 0):,}', "label": f'sites behind a blockpage or sinkhole certificate, in {classes.get("local_blockpage", {}).get("countries", 0)} countries'},
    {"value": f'{classes.get("redirected", {}).get("snis", 0):,}', "label": "sites whose TLS connection reached other infrastructure"},
    {"value": f'{len(valid):,}', "label": f"valid certificates on a chain only a few networks saw; {n_checked} SCT-checked"},
    {"value": f'{ct["ccadb_match_share"]:.1%}', "label": "of valid observations chain through an intermediate disclosed in CCADB"},
]
# changed after the hackathon: the intro ignored PERIOD and always said "May and October 2026"
lede = (f"OONI probes recorded the TLS certificate of every site they tested. Between {PERIOD}, "
        f"for the same site, some vantage points saw a different certificate than the rest. This page sorts those "
        f"differences into blockpages, redirection, interception boxes and probe-side artefacts, and checks the rarest "
        f"<em>valid</em> chains against Certificate Transparency and CCADB, looking for mis-issued certificates.")
valid_intro = (f"Sites with an established chain (seen from at least 15 probe networks) where at most 3 networks in at most 2 "
               f"countries saw a different, valid chain in the same months. {len(valid)} rank as worth a look; the "
               f"{n_checked} with a recoverable certificate had their SCTs verified offline. "
               + (f"<strong>{n_bad} lack verified SCTs or an intermediate disclosed in CCADB</strong> and are listed first."
                  if n_bad else "All of them carry SCTs from real CT logs and chain through CCADB-disclosed intermediates: "
                  "no sign of mis-issuance; the differences are CDN, cloud and CA changes."))
gov_intro = (f"Intermediates whose CCADB owner is a government body or state-run organisation ({len(gov_owners)} owners). "
             "A state CA issuing for a domain outside its own country would be the red flag. Here each one issued only for "
             "its own government's domains.")
def _undisclosed(u):
    where = ", ".join(u["countries"][:6]) + ("…" if len(u["countries"]) > 6 else "")
    what = ("Signal's own CA, which Signal's apps and OONI's Signal test trust on purpose"
            if u["issuer"] == "Signal Messenger" else "not explained yet: worth a closer look")
    return (f"<code>{u['issuer']}</code> ({u['obs']:,} observations in {where}; "
            f"{', '.join(u['top_snis'][:2])}): {what}")


undisclosed_note = ("Every valid chain was checked against CCADB (by its issuing intermediate, or by its top certificate "
                    "when a server sends an extra certificate first). Not disclosed in CCADB: "
                    + "; ".join(_undisclosed(u) for u in undisclosed) + ".")
caveats = [
    "Probe-reported fields can be forged; each row shows how many distinct test runs back it, and single-run rows deserve less weight.",
    "Measurements uploaded more than 30 days after they were made are excluded: their certificates belong to another time.",
    "Classes are heuristics on public fields (issuer, failure type, server network). The evidence links open the "
    "measurement on OONI Explorer.",
    "\"Broken everywhere\" uses a 50% valid-share threshold per site; country-specific test lists mean some sites are "
    "tested mostly from one country.",
    "CT: SCTs from logs that have since been retired cannot be checked against Google's current log list; they are "
    "marked as such, not as failures.",
]
sources = [SOURCE or ("OONI web measurements, observation table <code>obs_web</code> built with "
    "<a href=\"https://github.com/ooni/data\">ooni/data</a> oonipipeline from the public raw archive "
    "<code>s3://ooni-data-eu-fra</code>, uploads 2026-05-13 to 2026-10-08 (all countries, all tests with TLS)."),
    "Certificates for SCT checks: OONI raw measurements via <a href=\"https://api.ooni.io/\">api.ooni.io</a>.",
    f"CT log keys: Google's <a href=\"https://www.gstatic.com/ct/log_list/v3/all_logs_list.json\">all_logs_list.json</a> "
    f"v{loglist.get('version')} ({loglist.get('log_list_timestamp', '')[:10]}).",
    f"CA disclosures: <a href=\"https://www.ccadb.org/resources\">CCADB AllCertificateRecordsCSVFormatv4</a>, "
    f"downloaded {time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(CCADB_CSV)))}.",
    "Trust store: probe-cli <code>internal/netxlite/certifi.go</code> (Mozilla roots via curl's cacert.pem).",
    "Code: classify_invalid.py, valid_chains.py, ct_check.py, sct_check.py in <a href=\"data/\">data/</a>.",
]

# --- Citizen Lab test-list categories (OONI's citizenlab table) ---------------------------
CATEGORY_NAMES = {
    "ALDR": "Alcohol & drugs", "REL": "Religion", "PORN": "Pornography", "PROV": "Provocative attire",
    "POLR": "Political criticism", "HUMR": "Human rights", "ENV": "Environment", "MILX": "Terrorism & militants",
    "HATE": "Hate speech", "NEWS": "News media", "XED": "Sex education", "PUBH": "Public health", "GMB": "Gambling",
    "ANON": "Circumvention & anonymity tools", "DATE": "Online dating", "GRP": "Social networking", "LGBT": "LGBTQ+",
    "FILE": "File sharing", "HACK": "Hacking tools", "COMT": "Communication tools", "MMED": "Media sharing",
    "HOST": "Hosting & blogging", "SRCH": "Search engines", "GAME": "Gaming", "CULTR": "Culture", "ECON": "Economics",
    "GOVT": "Government", "COMM": "E-commerce", "CTRL": "Control content", "IGO": "Intergovernmental organisations",
    "MISC": "Miscellaneous"}
site_cat = {}  # (domain, cc) -> category; cc "ZZ" is the global list
if os.environ.get("CATEGORIES_TSV"):
    import gzip
    with gzip.open(os.environ["CATEGORIES_TSV"], "rt", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            site_cat.setdefault((r["domain"].lower().removeprefix("www."), r["cc"].upper()), r["category_code"])
any_cat = {}
for (dom, cc), cat in site_cat.items():
    any_cat.setdefault(dom, cat)


def category(sni, cc):
    d = sni.lower().removeprefix("www.")
    return site_cat.get((d, "ZZ")) or site_cat.get((d, cc.upper())) or any_cat.get(d) or "UNCAT"


# --- map layers: per country -------------------------------------------------------------
iso = {x["alpha-2"]: x["country-code"] for x in json.load(open(os.environ.get("ISO_JSON", "iso-3166.json")))}
layers, by_category = {}, {}
for cls in ("local_blockpage", "redirected"):
    cat_per = collections.defaultdict(lambda: collections.defaultdict(lambda: {"obs": 0, "snis": collections.Counter()}))
    for x in inv["cases"].get(cls, []):
        d = cat_per[category(x["sni"], x["cc"])][x["cc"]]; d["obs"] += x["obs"]; d["snis"][x["sni"]] += x["obs"]
    by_category[cls] = {cat: {cc: {"v": len(d["snis"]), "obs": d["obs"], "top": [s for s, _ in d["snis"].most_common(4)]}
                              for cc, d in ccs.items()}
                        for cat, ccs in sorted(cat_per.items(), key=lambda kv: -sum(len(d["snis"]) for d in kv[1].values()))}
    per = collections.defaultdict(lambda: {"v": 0, "obs": 0, "snis": collections.Counter()})
    for x in inv["cases"].get(cls, []):
        d = per[x["cc"]]; d["obs"] += x["obs"]; d["snis"][x["sni"]] += x["obs"]
    layers[cls] = {cc: {"v": len(d["snis"]), "obs": d["obs"], "top": [s for s, _ in d["snis"].most_common(4)]}
                   for cc, d in per.items()}
per = collections.defaultdict(lambda: {"obs": 0, "products": collections.Counter()})
vendor_map = collections.defaultdict(dict)
product_map = collections.defaultdict(lambda: collections.defaultdict(dict))  # vendor -> product/model -> cc -> networks
for x in inv["devices"]:
    d = per[x["cc"]]; d["obs"] += x["obs"]; d["products"][x["product"]] += x["obs"]
    vendor_map[x["vendor"]][x["cc"]] = vendor_map[x["vendor"]].get(x["cc"], 0) + x["networks"]
    pm = product_map[x["vendor"]][x["product"]]
    pm[x["cc"]] = pm.get(x["cc"], 0) + x["networks"]
layers["devices"] = {cc: {"v": len(d["products"]), "obs": d["obs"], "top": [p for p, _ in d["products"].most_common(4)]}
                     for cc, d in per.items()}
vendor_order = sorted(vendor_map, key=lambda v: -len(vendor_map[v]))

# full per-country lists for the map's click-through dialog, with probe network names
asn_names = {}
with open(f"{W}/c_invalid.tsv", newline="") as f:
    for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
        asn_names.setdefault(r["probe_asn"], r["probe_org"].replace("\\\"", "\""))
details = {}
for cls in ("local_blockpage", "redirected"):
    per = collections.defaultdict(list)
    for x in inv["cases"].get(cls, []):
        per[x["cc"]].append({"sni": x["sni"], "cat": category(x["sni"], x["cc"]), "obs": x["obs"], "runs": x["probes"],
                             "trusted": any(trusted(i) for i in x["issuers"]),
                             **cert_fields(x["sni"], x.get("issuer", ""), x.get("subject", ""), x.get("failures", []), (x["samples"] or [""])[0]),
                             "nets": len(x["networks"]), "asns": x["networks"], "issuer": ", ".join(x["issuers"])[:80],
                             "from": ", ".join(annotate(x["served_from"][:2]))[:140], "first": x["first"], "last": x["last"],
                             "sample": (x["samples"] or [""])[0]})
    details[cls] = {cc: sorted(v, key=lambda r: -r["obs"]) for cc, v in per.items()}
per = collections.defaultdict(list)
for x in inv["devices"]:
    per[x["cc"]].append({"vendor": x["vendor"], "product": x["product"], "nets": x["networks"], "asns": x.get("asns", []), "obs": x["obs"],
                         "requested": x.get("sites", []), "cert_names": x.get("subjects", []),
                         "samples": x.get("samples", {}), "sample": x.get("sample", ""),
                         "trusted": any(trusted(i) for i in x.get("issuers", [])),
                         "sites": x["snis"], "first": x["first"], "last": x["last"]})
details["devices"] = {cc: sorted(v, key=lambda r: (-r["nets"], -r["obs"])) for cc, v in per.items()}
mapdata = {"details": details, "iso_numeric": {cc: iso[cc] for cc in set().union(*layers.values(), *vendor_map.values()) if cc in iso},
           "layers": layers, "by_category": by_category,
           "category_names": {**CATEGORY_NAMES, "UNCAT": "Not in the test lists"}, "vendors": {v: vendor_map[v] for v in vendor_order},
           "products": {v: {p: dict(c) for p, c in sorted(product_map[v].items(), key=lambda kv: -len(kv[1]))}
                        for v in vendor_order if len(product_map[v]) > 1}}

# on-path interception (control-confirmed) and the state-CA check, when their files are given
onpath = json.load(open(os.environ["ONPATH_JSON"])) if os.environ.get("ONPATH_JSON") else None
state_ca = json.load(open(os.environ["STATE_CA_JSON"])) if os.environ.get("STATE_CA_JSON") else None
if onpath:
    mapdata["layers"]["onpath"] = onpath["map"]
    mapdata["onpath_patterns"] = onpath.get("by_pattern", {})
    mapdata["details"]["onpath"] = onpath.get("details_by_cc", {})
    for rows_ in mapdata["details"]["onpath"].values():
        for r in rows_:
            r["trusted"] = r.get("kind") == "another site's genuine certificate"
    for x in onpath.get("patterns", []):
        x["trusted"] = x.get("kind") == "another site's genuine certificate"
    for asn, org in onpath.get("asn_names", {}).items():
        asn_names.setdefault(asn, org)
    mapdata["iso_numeric"].update({cc: iso[cc] for cc in onpath["map"] if cc in iso})

shown_issuers = {x.get("issuer", "") for k in ("local_blockpage", "redirected", "untrusted_other") for x in inv["cases"].get(k, [])}
shown_issuers |= {c["issuer"] for c in cands} | {i for c in cands for i in c["usual_issuers"]} | {g["issuer"] for g in ct["government_ca_chains"]}
issuer_owner = {i: ISSUER_OWNER[i] for i in shown_issuers if i in ISSUER_OWNER}

onpath_public = {k: v for k, v in (onpath or {}).items() if k not in ("details_by_cc", "by_pattern", "asn_names")} if onpath else None
out = {"issuer_owner": issuer_owner, "onpath": onpath_public, "state_ca": state_ca, "count_label": os.environ.get("COUNT_LABEL", "Probes"), "map": mapdata, "lede": lede, "stats": stats, "classes": classes, "class_order": order,
       "blockpage_by_cc": [{"cc": c, "snis": n} for c, n in bp_cc.most_common()],
       "cases": {"local_blockpage": trim_cases("local_blockpage", 60), "redirected": trim_cases("redirected", 40),
                 "untrusted_other": trim_cases("untrusted_other", 25)},
       "totals": {"local_blockpage": len(inv["cases"].get("local_blockpage", [])), "redirected": len(inv["cases"].get("redirected", [])),
                  "untrusted_other": len(inv["cases"].get("untrusted_other", [])), "valid": len(valid)},
       "valid": valid[:80], "valid_intro": valid_intro, "gov": gov[:60], "gov_intro": gov_intro,
       "vendors": inv["vendors"],
       "devices": [{k: v for k, v in x.items() if k not in ("sites", "subjects", "issuers", "asns", "samples")} for x in inv["devices"]], "undisclosed_note": undisclosed_note, "caveats": caveats, "sources": sources,
       "generated": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}
# monthly data for the time filter and the frequency graphs
if os.environ.get("MONTHLY_JSON"):
    tm = json.load(open(os.environ["MONTHLY_JSON"]))
    for cls in ("local_blockpage", "redirected"):
        tm["sites"][cls] = [[cc, sni, category(sni, cc), mask] for cc, sni, mask in tm["sites"][cls]]
    site_masks = {cls: {(cc, sni): mask for cc, sni, _, mask in tm["sites"][cls]} for cls in ("local_blockpage", "redirected")}
    dev_masks = collections.defaultdict(int)
    for cc, asn, vendor, product, mask in tm["devices"]:
        dev_masks[(cc, vendor, product)] |= mask
    det = out["map"]["details"]
    for cls in ("local_blockpage", "redirected"):
        for cc, rows_ in det[cls].items():
            for r in rows_:
                r["m"] = site_masks[cls].get((cc, r["sni"]), 0)
    for cc, rows_ in det["devices"].items():
        for r in rows_:
            r["m"] = dev_masks.get((cc, r["vendor"], r["product"]), 0)
    out["time"] = tm

# the classes table's "valid on an unusual chain" row reads this file (rows with their probe networks)
json.dump({"source": "valid-chain candidates after the root and CA-owner comparison (valid_chains.py)", "built": time.strftime("%Y-%m-%d"),
           "rows": [{"sni": v["sni"], "issuer": v["issuer"], "obs": next((c["obs"] for c in cands if c["sni"] == v["sni"] and c["issuer"] == v["issuer"]), 0),
                     "countries": v["countries"], "networks": v["net_list"]} for v in valid]},
          open(os.path.join(os.path.dirname(OUT), "valid-networks.json"), "w"), separators=(",", ":"))

# the dialog's full per-country lists go in their own file, fetched on the first click
details_out = os.path.join(os.path.dirname(OUT), "details.json")
details = out["map"].pop("details")
used = {a for layer in details.values() for rows in layer.values() for r in rows for a in r.get("asns", [])}
used |= {a for c in inv.get("net_site_samples", {}).values() for nets in c.values() for a in nets}
details["asn_names"] = {a: asn_names.get(a, "") for a in sorted(used, key=int)}
details["net_site_samples"] = inv.get("net_site_samples", {})
json.dump(details, open(details_out, "w"), separators=(",", ":"))
json.dump(out, open(OUT, "w"), indent=1)
print(f"wrote {OUT}: {os.path.getsize(OUT):,} bytes; valid rows {len(valid)}, needing a look {n_bad}, gov rows {len(gov)}")
