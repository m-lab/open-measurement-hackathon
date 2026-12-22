"""On-path interception confirmed by OONI's control, for the page's on-path section.

Input: h_ctrl.tsv (sql/h_ctrl.sql): invalid certificates seen by web_connectivity probes, per country,
probe network and certificate, with the control's TLS result for the same IP and site in the same
measurement. A wrong certificate on the probe's side while OONI's test helper completed a working
handshake with the same IP means something on the probe's path answered: not the server, not DNS.

Probe-side artefacts are excluded first: a public CA's certificate rejected as unknown_authority (an
outdated trust store) or as invalid_certificate (a wrong clock) is the real certificate, so the control
succeeds there too.

usage: python3 onpath_section.py WORKDIR CODE_DIR SAMPLES_VERIFIED_JSON OUT_JSON
"""
import collections, csv, json, os, re, sys

W, CODE, VERIFIED, OUT = sys.argv[1:5]
sys.path.insert(0, CODE)
csv.field_size_limit(10**9)
import classify_invalid as ci  # noqa: E402  (vendor names, product labels, public CA names)

MIN_CTRL_OK, MIN_SITES, MIN_SHARE = 5, 2, 0.5


def is_public(issuer):
    return issuer.strip().lower() in ci.PUBLIC_CA_NAMES or ci.issuer_valid_snis[issuer] >= ci.PUBLIC_ISSUER_MIN_SNIS


def blank(name):
    return not re.sub(r"[\s\\]", "", name)


# any country: one control-confirmed measurement per certificate and site, for the pattern tables' example sites
any_site_sample = {}
if os.path.exists(f"{W}/h_ctrl_site_samples.tsv"):
    for r in csv.DictReader(open(f"{W}/h_ctrl_site_samples.tsv", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE):
        k = ("blank certificate", "") if blank(r["issuer"]) and blank(r["subject_cn"]) else (r["issuer"], r["subject_cn"])
        any_site_sample.setdefault((k, r["sni"]), r["sample_uid"])


patterns = collections.defaultdict(lambda: {"obs": 0, "ok": 0, "fail": 0, "sites_ok": 0, "site_set": set(), "nets": set(), "nets_ok": set(),
                                            "ccs": collections.Counter(), "examples": collections.Counter(),
                                            "sample": "", "first": "9999", "last": "0000", "failures": collections.Counter()})
per_net = []
H_CTRL = os.environ.get("H_CTRL", "h_ctrl.tsv")  # h_ctrl_sites.tsv keeps up to 50 intercepted sites and 10 IPs per group
for r in csv.DictReader(open(f"{W}/{H_CTRL}", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE):
    issuer, subject, failure = r["issuer"], r["subject_cn"], r["failure"]
    if is_public(issuer) and failure in ("ssl_unknown_authority", "ssl_invalid_certificate"):
        continue
    key = ("blank certificate", "") if blank(issuer) and blank(subject) else (issuer, subject)
    p = patterns[key]
    ok = int(r["ctrl_ok"])
    p["obs"] += int(r["obs"]); p["ok"] += ok; p["fail"] += int(r["ctrl_fail"]); p["sites_ok"] += int(r["sites_ctrl_ok"])
    p["nets"].add(r["probe_asn"]); p["failures"][failure] += int(r["obs"])
    if ok:
        p["nets_ok"].add(r["probe_asn"]); p["ccs"][r["probe_cc"]] += ok
        for s in filter(None, r["example_sites"].split(",")):
            p["examples"][s] += 1
            p["site_set"].add(s)
        p["sample"] = p["sample"] or r["sample_uid"]
        per_net.append((key, r["probe_cc"], r["probe_asn"], r["probe_org"], ok,
                        [x for x in r["example_sites"].split(",") if x], [x for x in r.get("example_ips", "").split(",") if x],
                        r["sample_uid"]))
    p["first"] = min(p["first"], r["first"]); p["last"] = max(p["last"], r["last"])

MIN_DISTINCT_SITES = 3  # a box on the path intercepts many sites; one site's own firewall shows up as that site alone
passes = {k: p for k, p in patterns.items()
          if p["ok"] >= MIN_CTRL_OK and p["sites_ok"] >= MIN_SITES and p["ok"] / max(1, p["ok"] + p["fail"]) >= MIN_SHARE}
confirmed = {k: p for k, p in passes.items() if len(p["site_set"]) >= MIN_DISTINCT_SITES}
site_side = [{"site_samples": {x: any_site_sample.get((k, x), "") for x in p["site_set"]},
              "issuer": k[0], "subject": k[1], "sites": sorted(p["site_set"]), "networks": len(p["nets_ok"]),
              "countries": [c for c, _ in p["ccs"].most_common()], "ctrl_ok": p["ok"], "sample": p["sample"]}
             for k, p in passes.items() if len(p["site_set"]) < MIN_DISTINCT_SITES]
site_side.sort(key=lambda x: -x["networks"])


def label(key):
    issuer, subject = key
    if issuer == "blank certificate":
        return "Blank certificate (no issuer or subject names)", "unbranded box"
    if is_public(issuer):
        # a publicly trusted certificate for another name: the connection was handed to a different server
        return f"{subject} (issued by {issuer})", "another site's genuine certificate"
    vend = ci.vendor(issuer) or ci.vendor(subject)
    if vend:
        return ci.product(issuer, vend) if ci.vendor(issuer) else vend, vend
    if len(confirmed[key]["nets"]) >= 3:  # a name seen on 3+ networks is a product default, not one organisation
        return (issuer if issuer == subject or not subject else f"{subject} (issued by {issuer})"), "unidentified product"
    return "organisation or device CA", "organisation CA"


# the same test per country: a box counts there only if it intercepted 3+ distinct sites in that country
cc_sites = collections.defaultdict(set)
for key, cc, asn, org, ok, sites, ips, *_ in per_net:
    cc_sites[(cc, key)].update(sites)
qualifies = {ck for ck, ss in cc_sites.items() if ck[1] in confirmed and len(ss) >= MIN_DISTINCT_SITES}
site_side_cc = sorted({(cc, key[0], key[1], tuple(sorted(ss))) for (cc, key), ss in cc_sites.items()
                       if key in confirmed and (cc, key) not in qualifies}, key=lambda x: x[0])
per_net = [x for x in per_net if (x[1], x[0]) in qualifies]

rows = []
for key, p in sorted(confirmed.items(), key=lambda kv: -len(kv[1]["nets_ok"])):
    lab, kind = label(key)
    rows.append({"label": lab, "kind": kind, "countries": [c for c, _ in p["ccs"].most_common()], "networks": len(p["nets_ok"]),
                 "sites_confirmed": p["sites_ok"], "obs": p["obs"], "ctrl_ok": p["ok"],
                 "ctrl_share": round(p["ok"] / max(1, p["ok"] + p["fail"]), 2),
                 "examples": [s for s, _ in p["examples"].most_common(5)], "sample": p["sample"],
                 "first": p["first"], "last": p["last"]})
# merge rows with the same published label (e.g. several organisation CAs)
q_ccs = collections.defaultdict(collections.Counter); q_nets = collections.defaultdict(set)
for key, cc, asn, org, ok, *_ in per_net:
    q_ccs[label(key)[0]][cc] += ok; q_nets[label(key)[0]].add((cc, asn))
for x in rows:
    x["countries"] = [c for c, _ in q_ccs[x["label"]].most_common()]
    x["networks"] = len(q_nets[x["label"]])
rows = [x for x in rows if x["networks"]]
lab_keys = collections.defaultdict(list)
for k in confirmed:
    lab_keys[label(k)[0]].append(k)
for x in rows:
    x["example_samples"] = {e: next((any_site_sample[(k, e)] for k in lab_keys[x["label"]] if (k, e) in any_site_sample), "") for e in x["examples"]}
merged = collections.OrderedDict()
for x in rows:
    m = merged.setdefault((x["label"], x["kind"]), {**x, "countries": [], "networks": 0, "sites_confirmed": 0, "obs": 0, "ctrl_ok": 0, "examples": []})
    if m is not x:
        m["networks"] += x["networks"]; m["sites_confirmed"] += x["sites_confirmed"]; m["obs"] += x["obs"]; m["ctrl_ok"] += x["ctrl_ok"]
        m["countries"] = list(dict.fromkeys(m["countries"] + x["countries"])); m["examples"] = (m["examples"] + x["examples"])[:5]
    else:
        m.update(countries=list(x["countries"]), networks=x["networks"], sites_confirmed=x["sites_confirmed"], obs=x["obs"],
                 ctrl_ok=x["ctrl_ok"], examples=list(x["examples"]))

by_cc = collections.defaultdict(lambda: {"nets": set(), "labels": collections.Counter()})
for key, cc, asn, org, ok, *_ in per_net:
    if key in confirmed:
        by_cc[cc]["nets"].add(asn); by_cc[cc]["labels"][label(key)[0]] += ok

VERDICT = {
    "blank": "on-path: the helper reached the real server",
    "digi": "on-path: the helper reached the real server",
    "allot": "on-path: the helper reached the real server",
    "cato": "on-path: the helper reached the real server",
    "ertelecom_ru": "DNS redirection to the ISP's blockpage server, not on-path",
    "ertelecom_abroad": "the same blockpage server, from probes located abroad (VPS and VPN exits) using a Russian ISP's DNS",
    "is74": "not decided: the helper did not test this IP",
    "russian_trusted": "the site's own certificate: the helper got it too",
}
# per country: the confirmed boxes and products, for the map's click-through dialog
det = collections.defaultdict(lambda: collections.defaultdict(lambda: {"nets": set(), "ok": 0, "sites": collections.Counter(), "ips": [], "samples": {}}))
for key, cc, asn, org, ok, sites, ips, sample in per_net:
    if key in confirmed:
        lab, kind = label(key)
        d = det[cc][(lab, kind)]; d["nets"].add(asn); d["ok"] += ok
        d["sites"].update(sites)
        d["ips"] += [i for i in ips if i not in d["ips"]][: max(0, 10 - len(d["ips"]))]
        if sample:
            d["samples"].setdefault(asn, sample)  # control-confirmed: the helper reached the real server
# one control-confirmed measurement per country, certificate and intercepted site (sql/h_ctrl_site_samples.sql)
site_sample = {}
if os.path.exists(f"{W}/h_ctrl_site_samples.tsv"):
    for r in csv.DictReader(open(f"{W}/h_ctrl_site_samples.tsv", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE):
        k = ("blank certificate", "") if blank(r["issuer"]) and blank(r["subject_cn"]) else (r["issuer"], r["subject_cn"])
        if k in confirmed:
            site_sample.setdefault((r["probe_cc"], label(k)[0], r["sni"]), r["sample_uid"])


def sites_with_samples(cc, lab, sites):
    return {x: site_sample[(cc, lab, x)] for x in sites if (cc, lab, x) in site_sample}


details_by_cc = {cc: sorted(({"label": lab, "kind": kind, "nets": len(d["nets"]), "asns": sorted(d["nets"], key=int),
                                "ctrl_ok": d["ok"], "sites": [x for x, _ in d["sites"].most_common(150)], "n_sites": len(d["sites"]),
                                "ips": d["ips"], "samples": d["samples"], "sample": next(iter(d["samples"].values()), ""),
                                "site_samples": sites_with_samples(cc, lab, [x for x, _ in d["sites"].most_common(150)])}
                               for (lab, kind), d in v.items()),
                            key=lambda r: (-r["nets"], -r["ctrl_ok"])) for cc, v in det.items()}

# per published pattern: country -> networks, for the map's on-path filter
by_pattern = collections.defaultdict(lambda: collections.defaultdict(set))
for key, cc, asn, org, ok, *_ in per_net:
    if key in confirmed:
        by_pattern[label(key)[0]][cc].add(asn)

verified = json.load(open(VERIFIED))
checks = []
for name, samples in verified.items():
    for s in samples:
        if s.get("test_name") != "web_connectivity":
            continue
        ct = s.get("control_tls") or {}
        checks.append({"ip": s.get("ip"), "control_dns_has_ip": s.get("control_dns_has_ip"),
                       "verdict": VERDICT.get(name, ""), "pattern": name, "cc": s["cc"], "sni": s["sni"], "sample": s["sample"],
                       "probe_dns_has_ip": s.get("probe_dns_has_ip"), "control_tls_ok": ct.get("status"),
                       "control_failure": ct.get("failure"), "probe_cert": (s.get("probe_cert") or {}).get("subject", "")})

out = {"period": "about 2026-05-12 to 2026-10-08 (local build; this check joins the control table)",
       "rules": {"min_control_ok": MIN_CTRL_OK, "min_sites": MIN_DISTINCT_SITES, "min_share": MIN_SHARE},
       "site_side": site_side[:40],
       "site_side_by_country": [{"cc": cc, "issuer": i, "subject": sub, "sites": list(ss)} for cc, i, sub, ss in site_side_cc][:200],
       "patterns": list(merged.values()),
       "details_by_cc": details_by_cc,
       "asn_names": {asn: org for key, cc, asn, org, ok, *_ in per_net},
       "by_pattern": {lab: {cc: len(n) for cc, n in ccs.items()}
                      for lab, ccs in sorted(by_pattern.items(), key=lambda kv: -sum(len(n) for n in kv[1].values()))},
       "map": {cc: {"v": len(d["nets"]), "top": [l for l, _ in d["labels"].most_common(3)]} for cc, d in by_cc.items()},
       "checks": checks,
       "excluded": {"not_confirmed_patterns": len(patterns) - len(confirmed)}}
json.dump(out, open(OUT, "w"), indent=1)
print(f"{len(patterns)} certificate patterns after excluding probe-side artefacts; {len(confirmed)} confirmed on-path "
      f"({len(merged)} published rows), in {len(by_cc)} countries")
for x in list(merged.values())[:22]:
    print(f'{x["networks"]:4d} nets {x["sites_confirmed"]:5d} sites ok={x["ctrl_share"]:.2f} {x["kind"][:22]:22s} {x["label"][:48]:48s} {",".join(x["countries"][:8])}')
