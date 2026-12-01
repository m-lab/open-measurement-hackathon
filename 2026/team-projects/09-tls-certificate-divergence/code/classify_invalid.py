"""Classify OONI invalid-certificate observations into divergence mechanisms.

Inputs (TSV extracts from the local oonipipeline ClickHouse, see sql/):
  a_baseline.tsv  per (sni, issuer, valid): obs, asns, ccs
  b_hosting.tsv   per (sni, ip_asn) for valid certificates: obs, asns
  c_invalid.tsv   invalid-certificate observations grouped by sni, probe network, issuer, failure, ip_asn
  d_pairs.tsv     per (sni, probe_asn) valid vs invalid counts
Output: invalid_classified.json (aggregates only; no probe ids, no IPs).
"""
import csv, collections, json, os, re, sys

csv.field_size_limit(10**9)
W = sys.argv[1] if len(sys.argv) > 1 else "."


def rows(name):
    with open(f"{W}/{name}", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)


# Interception products and filtering services, by issuer name. Device serials
# (FortiGate) and organisation CAs are reported under a vendor or generic label,
# never by name: they can point to the workplace or school of a probe's user.
VENDORS = [
    (r"^(FGT?|F6KF|F2K|F7C|F78|FW|FGVM)[0-9A-Z]{8,}$|^FG-[0-9A-Z]{8,}$|fortinet|fortigate", "Fortinet FortiGate"),
    (r"pi\.hole", "Pi-hole"), (r"unifi", "Ubiquiti UniFi"), (r"whalebone", "Whalebone"), (r"starlink", "Starlink"),
    (r"netalerts", "NetAlerts"), (r"infoblox", "Infoblox"), (r"synology", "Synology"), (r"^zte$", "ZTE"),
    (r"usg_flex|zyxel", "Zyxel"), (r"mobilexpression", "MobileXpression"), (r"ishield", "iShield"),
    (r"^ospanel$", "OSPanel"), (r"blocking-page-authority", "generic blockpage CA"),
    (r"http debugger", "HTTP Debugger"), (r"fireware", "WatchGuard Fireware"), (r"allot", "Allot"),
    (r"cato networks", "Cato Networks"), (r"forticlient", "Fortinet FortiClient"), (r"ideco", "Ideco UTM"), (r"ruckus", "Ruckus"),
    (r"omniaccess", "Alcatel-Lucent OmniAccess"), (r"arista", "Arista"),
    (r"zapret|webblock|blockpage|block-page", "generic blockpage CA"),
    (r"kaspersky", "Kaspersky"), (r"\beset\b", "ESET"), (r"avast|\bavg\b", "Avast/AVG"),
    (r"bitdefender", "Bitdefender"), (r"norton|symantec", "Norton/Symantec"), (r"mcafee", "McAfee"),
    (r"sophos", "Sophos"), (r"cisco umbrella|opendns", "Cisco Umbrella"), (r"nextdns", "NextDNS"),
    (r"zscaler", "Zscaler"), (r"netskope", "Netskope"), (r"palo ?alto", "Palo Alto Networks"),
    (r"check ?point", "Check Point"), (r"forcepoint|websense", "Forcepoint"), (r"blue ?coat", "Blue Coat"),
    (r"watchguard", "WatchGuard"), (r"barracuda", "Barracuda"), (r"sonicwall", "SonicWall"),
    (r"cyberoam", "Sophos Cyberoam"), (r"sangfor", "Sangfor"), (r"hillstone", "Hillstone"),
    (r"untangle", "Untangle"), (r"pfsense|opnsense", "pfSense/OPNsense"), (r"mitmproxy", "mitmproxy"),
    (r"charles proxy", "Charles Proxy"), (r"do_not_trust|fiddler", "Fiddler"), (r"adguard", "AdGuard"),
    (r"dnsfilter", "DNSFilter"), (r"webfilter", "WebFilter"), (r"securly", "Securly"),
    (r"lightspeed", "Lightspeed"), (r"goguardian", "GoGuardian"), (r"contentkeeper", "ContentKeeper"),
    (r"smoothwall", "Smoothwall"), (r"iboss", "iboss"), (r"menlo", "Menlo Security"), (r"kerio", "Kerio"),
    (r"trend ?micro", "Trend Micro"), (r"f-secure", "F-Secure"), (r"dr\.?web", "Dr.Web"),
    (r"safedns", "SafeDNS"), (r"cleanbrowsing", "CleanBrowsing"), (r"burp|portswigger", "Burp Suite"),
    (r"cloudflare (for teams|gateway)|gateway ca", "Cloudflare Gateway"),
    (r"\b(t-mobile|telekom|vodafone|orange|telefonica|turkcell|mts|beeline|megafon|rostelecom|airtel|jio|etisalat|ooredoo|zain|mtn|"
     r"safaricom|telenor|tele2|tim)\b", "telecom operator CA"),
    (r"antivirus|anti-virus|firewall|\bproxy\b|ssl ?inspect|inspection|decrypt", "other security product"),
]
VENDORS = [(re.compile(p, re.I), v) for p, v in VENDORS]
PLACEHOLDER = re.compile(r"^(localhost(\.localdomain)?|example\.com|invalid\d?\.invalid|plesk|parallels panel|"
                         r"traefik default cert|kubernetes ingress controller fake certificate|default|none|)$", re.I)


MIN_NETWORKS_TO_NAME = 3  # an issuer name seen on fewer probe networks may name an organisation


def product(issuer, vend):
    """A publishable device or product label: model codes and product names, never serials,
    per-customer ids or organisation names. A raw issuer name is used only when it was seen on
    at least MIN_NETWORKS_TO_NAME probe networks (a vendor default, not one organisation's CA)."""
    m = re.match(r"^(FGT?|F6KF|F2K|F7C|F78|FGVM|FG-)", issuer)
    if vend.startswith("Fortinet") and m:
        return f"FortiGate, model code {issuer[:6]}"  # Fortinet serials start with a 6-character model code
    if vend.startswith("organisation"):
        return vend
    if vend == "telecom operator CA":
        if re.search(r"block|stop\.|iwf", issuer, re.I):
            return f"ISP blockpage: {issuer}"
        if re.match(r"orange devices", issuer, re.I):
            return "Orange home router or fibre terminal (ISP-supplied)"
        return issuer
    z = re.match(r"^USG_FLEX_([0-9A-Z]+)_", issuer)
    if z:
        return f"Zyxel USG FLEX {z.group(1)}"
    if len(issuer_networks[issuer]) < MIN_NETWORKS_TO_NAME:
        return vend
    label = re.sub(r"\b[0-9a-f]{12,}\b", "", issuer, flags=re.I)        # per-customer hex ids
    label = re.sub(r"(?<![0-9A-Za-z])[0-9A-Za-z]*[0-9][0-9A-Za-z]*(?![0-9A-Za-z])", lambda m: "" if len(m.group()) >= 10 else m.group(), label).strip(" -_,")  # serial-like tokens, also after "_"
    return label or vend


def _ccadb_names():
    path = os.environ.get("CCADB_CSV", "ccadb.csv")
    with open(path, newline="", encoding="utf-8") as f:
        return {r["Certificate Name"].strip().lower() for r in csv.DictReader(f)}


PUBLIC_CA_NAMES = _ccadb_names()


def vendor(issuer):
    for rx, v in VENDORS:
        if rx.search(issuer):
            return v
    return None


# --- baselines --------------------------------------------------------------
sni_valid = collections.Counter(); sni_invalid = collections.Counter(); sni_valid_asns = collections.Counter()
issuer_valid_snis = collections.Counter()  # issuer CN -> number of SNIs where it validates
for r in rows("a_baseline.tsv"):
    obs, asns = int(r["obs"]), int(r["asns"])
    if r["valid"] == "1":
        sni_valid[r["sni"]] += obs
        sni_valid_asns[r["sni"]] = max(sni_valid_asns[r["sni"]], asns)
        issuer_valid_snis[r["issuer"]] += 1
    else:
        sni_invalid[r["sni"]] += obs
PUBLIC_ISSUER_MIN_SNIS = 20  # an issuer CN validating for this many SNIs is a public CA

hosting = collections.defaultdict(dict)  # sni -> {ip_asn: probe asns seeing a valid cert from it}
for r in rows("b_hosting.tsv"):
    hosting[r["sni"]][r["ip_asn"]] = int(r["asns"])

pair = {(r["sni"], r["probe_asn"]): (int(r["valid_obs"]), int(r["invalid_obs"])) for r in rows("d_pairs.tsv")}

# untrusted issuer -> SNIs per probe ASN, to spot interception devices that are not named vendors
issuer_asn_snis = collections.defaultdict(set)
issuer_networks = collections.defaultdict(set)
cin = list(rows("c_invalid.tsv"))
for r in cin:
    issuer_asn_snis[(r["issuer"], r["probe_asn"])].add(r["sni"])
    issuer_networks[r["issuer"]].add(r["probe_asn"])


def usual_host(sni, ip_asn):
    h = hosting.get(sni, {})
    total = sum(h.values()) or 1
    return h.get(ip_asn, 0) >= 2 or h.get(ip_asn, 0) / total >= 0.05


def classify(r):
    sni, issuer, failure = r["sni"], r["issuer"], r["failure"]
    v, i = sni_valid[sni], sni_invalid[sni]
    if v < 0.5 * (v + i) or sni_valid_asns[sni] < 3:
        return "broken_everywhere", None
    public = issuer_valid_snis[issuer] >= PUBLIC_ISSUER_MIN_SNIS or issuer.strip().lower() in PUBLIC_CA_NAMES
    vend = vendor(issuer) if not public else None
    if vend:
        return "security_product", vend
    if not public and r["self_signed"] != "1" and len(issuer_asn_snis[(issuer, r["probe_asn"])]) >= 5:
        return "security_product", "organisation or device CA (name withheld)"
    if r["self_signed"] == "1" or PLACEHOLDER.match(issuer):
        if usual_host(sni, r["ip_asn"]):
            return "site_inconsistent", None
        if r["bogon"] == "1" or r["ip_asn"] == r["probe_asn"] or r["ip_cc"] == r["probe_cc"]:
            return "local_blockpage", None
        return "redirected", None
    if public:
        if failure == "ssl_unknown_authority":
            return "probe_side", "trust store or missing intermediate"
        if failure == "ssl_invalid_certificate":
            return ("probe_side", "expired or not-yet-valid (probe clock or stale server)") if usual_host(sni, r["ip_asn"]) \
                else ("redirected", None)
        if failure == "ssl_invalid_hostname":
            return ("site_inconsistent", None) if usual_host(sni, r["ip_asn"]) else ("redirected", None)
    return "untrusted_other", None


LABELS = {
    "local_blockpage": "Placeholder or self-signed certificate from a server in the probe's own network or country: the pattern of a blockpage or sinkhole",
    "redirected": "Certificate for another name, from a server outside the domain's usual hosting: the connection reached different infrastructure (DNS or routing redirection, or IP reuse)",
    "untrusted_other": "Untrusted issuer seen only here, not a known product: needs a look",
    "security_product": "Interception by security software or a network middlebox (antivirus, firewall, DNS filter), usually chosen by the device owner or the network's operator",
    "site_inconsistent": "Wrong or self-signed certificate from the domain's usual hosting network: a server-side inconsistency, not interception",
    "probe_side": "A probe-side artefact: an outdated trusted-root bundle, a missing intermediate, or a wrong clock",
    "broken_everywhere": "The site's certificate fails from most vantage points: a broken site, not divergence",
}

out = collections.defaultdict(lambda: {"obs": 0, "probes": 0, "groups": 0, "snis": set(), "ccs": set(), "asns": set()})
detail = collections.defaultdict(lambda: collections.defaultdict(lambda: {
    "obs": 0, "probes": 0, "asns": set(), "issuers": set(), "subjects": set(), "ip_orgs": set(), "failures": set(),
    "first": "9999", "last": "0000", "samples": [], "valid_in_same_asn": 0, "invalid_in_same_asn": 0}))
vendors = collections.defaultdict(lambda: {"obs": 0, "ccs": collections.Counter(), "snis": set()})
devices = collections.defaultdict(lambda: {"obs": 0, "snis": collections.Counter(), "asns": set(), "probes": 0, "first": "9999", "last": "0000",
                                          "subjects": collections.Counter(), "issuers": collections.Counter(), "samples": {}})
devices_full = collections.defaultdict(lambda: {"obs": 0, "snis": set(), "probe_networks": set(), "first": "9999", "last": "0000"})

for r in cin:
    cls, sub = classify(r)
    o = out[cls]
    o["obs"] += int(r["obs"]); o["probes"] += int(r["probes"]); o["groups"] += 1
    o["snis"].add(r["sni"]); o["ccs"].add(r["probe_cc"]); o["asns"].add(r["probe_asn"])
    if cls == "security_product":
        vv = vendors[sub]; vv["obs"] += int(r["obs"]); vv["ccs"][r["probe_cc"]] += int(r["obs"]); vv["snis"].add(r["sni"])
        dv = devices[(sub, product(r["issuer"], sub), r["probe_cc"])]
        dv["obs"] += int(r["obs"]); dv["snis"][r["sni"]] += int(r["obs"]); dv["asns"].add(r["probe_asn"]); dv["probes"] += int(r["probes"])
        dv["subjects"][r["subject_cn"]] += int(r["obs"]); dv["issuers"][r["issuer"]] += int(r["obs"])
        dv["samples"].setdefault(r["probe_asn"], r["sample_uid"])
        vv.setdefault("sample", r["sample_uid"])
        dv["first"] = min(dv["first"], r["first"]); dv["last"] = max(dv["last"], r["last"])
        df = devices_full[(sub, r["issuer"], r["probe_cc"])]
        df["obs"] += int(r["obs"]); df["snis"].add(r["sni"]); df["probe_networks"].add(f'AS{r["probe_asn"]} {r["probe_org"]}')
        df["first"] = min(df["first"], r["first"]); df["last"] = max(df["last"], r["last"])
        continue  # reported by vendor and country only
    if cls == "broken_everywhere":
        continue
    # one row per country, site, issuer and certificate subject: different certificates are never merged
    d = detail[cls][(r["probe_cc"], r["sni"], r["issuer"], r["subject_cn"])]
    d["obs"] += int(r["obs"]); d["probes"] += int(r["probes"]); d["asns"].add(r["probe_asn"])
    d["issuers"].add(r["issuer"] if cls != "probe_side" else r["issuer"]); d["subjects"].add(r["subject_cn"])
    d["ip_orgs"].add(f'AS{r["ip_asn"]} {r["ip_org"]}'.strip()); d["failures"].add(r["failure"])
    d["first"] = min(d["first"], r["first"]); d["last"] = max(d["last"], r["last"])
    if len(d["samples"]) < 3:
        d["samples"].append(r["sample_uid"])
    pv, pi = pair.get((r["sni"], r["probe_asn"]), (0, 0))
    d["valid_in_same_asn"] += pv; d["invalid_in_same_asn"] += pi

result = {"classes": {}, "vendors": [], "devices": [], "cases": {}}
# one sample measurement per class, country and probe network: the evidence behind each network listed on the page
# one sample per class, country, network and site: the evidence that this site was affected on this network
net_samples = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(dict)))
for r in cin:
    cls_, _ = classify(r)
    if cls_ in ("local_blockpage", "redirected", "untrusted_other"):
        net_samples[cls_][r["probe_cc"]][r["probe_asn"]].setdefault(r["sni"], r["sample_uid"])
result["net_site_samples"] = {c: {cc: dict(nets) for cc, nets in v.items()} for c, v in net_samples.items()}
for (v, prod, cc), d in sorted(devices.items(), key=lambda kv: -kv[1]["obs"]):
    result["devices"].append({"vendor": v, "product": prod, "cc": cc, "obs": d["obs"], "snis": len(d["snis"]),
                              "networks": len(d["asns"]), "asns": sorted(d["asns"], key=int),
                              "sites": [x for x, _ in d["snis"].most_common(60)], "subjects": [x for x, _ in d["subjects"].most_common(10)],
                              "issuers": [x for x, _ in d["issuers"].most_common(5)],
                              "samples": d["samples"], "sample": next(iter(d["samples"].values()), ""), "probe_count_sum": d["probes"], "first": d["first"], "last": d["last"]})
# full names, serials and organisations: for the analyst only, never published
json.dump([{"vendor": v, "issuer": iss, "cc": cc, "obs": d["obs"], "snis": len(d["snis"]),
            "probe_networks": sorted(d["probe_networks"]), "first": d["first"], "last": d["last"]}
           for (v, iss, cc), d in sorted(devices_full.items(), key=lambda kv: -kv[1]["obs"])],
          open(f"{W}/interception_devices_full.json", "w"), indent=1)
for cls, o in out.items():
    result["classes"][cls] = {"label": LABELS[cls], "obs": o["obs"], "probe_count_sum": o["probes"], "snis": len(o["snis"]),
                              "countries": len(o["ccs"]), "networks": len(o["asns"])}
for v, vv in sorted(vendors.items(), key=lambda kv: -kv[1]["obs"]):
    result["vendors"].append({"vendor": v, "obs": vv["obs"], "snis": len(vv["snis"]), "sample": vv.get("sample", ""),
                              "countries": [c for c, _ in vv["ccs"].most_common()]})
for cls, cases in detail.items():
    lst = []
    for (cc, sni, issuer, subject), d in cases.items():
        lst.append({"cc": cc, "sni": sni, "issuer": issuer, "subject": subject, "obs": d["obs"], "probes": d["probes"], "networks": sorted(d["asns"], key=int),
                    "issuers": sorted(d["issuers"]), "subjects": sorted(d["subjects"])[:5], "served_from": sorted(d["ip_orgs"])[:5],
                    "failures": sorted(d["failures"]), "first": d["first"], "last": d["last"], "samples": d["samples"],
                    "same_network_valid_obs": d["valid_in_same_asn"], "same_network_invalid_obs": d["invalid_in_same_asn"],
                    "sni_valid_networks": sni_valid_asns[sni]})
    lst.sort(key=lambda x: (-x["probes"], -x["obs"]))
    result["cases"][cls] = lst

json.dump(result, open(f"{W}/invalid_classified.json", "w"), indent=1)
for cls, c in sorted(result["classes"].items(), key=lambda kv: -kv[1]["obs"]):
    print(f'{cls:18s} obs={c["obs"]:8d} snis={c["snis"]:6d} ccs={c["countries"]:4d} nets={c["networks"]:5d}')
