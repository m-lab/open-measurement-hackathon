"""Find valid certificates whose chain differs by vantage point (possible mis-issuance).

A probe validates against its bundled Mozilla root store (probe-cli netxlite/certifi.go),
so 'valid' means a publicly trusted CA issued the certificate. We look for SNIs with an
established chain (many probe networks) where a few networks got a different chain.
Input: f_<partition>.tsv (sql/f_valid_chains_part.sql). Output: valid_chain_candidates.json
"""
import csv, collections, glob, json, sys

csv.field_size_limit(10**9)
W = sys.argv[1] if len(sys.argv) > 1 else "."
CAP = 50  # groupUniqArray cap for probe ASNs
MONTH = {"66ed98bd748b514d72ea172a58440c6e": "2026-05", "b4ce716096d98e81b3842b6ff15347c8": "2026-06",
         "0912e3b386c18976df39ab112e59430f": "2026-07", "d776f5d273aabd88eeb4ad66d1cfe81b": "2026-08",
         "4b101a48b5be811f41e82dfe91217444": "2026-09", "f2f8f44ce1cb645d70aa37f132a11f32": "2026-10"}

# CCADB: every disclosed CA certificate, its parent and owner, to follow an intermediate up to its root
CCADB_CSV = __import__("os").environ.get("CCADB_CSV", "ccadb.csv")
ccadb = {}
with open(CCADB_CSV, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        ccadb[r["SHA-256 Fingerprint"].lower()] = (r["Certificate Name"], r["Parent SHA-256 Fingerprint"].lower(), r["CA Owner"], r["Certificate Record Type"])


def root_of(fp):
    """(root name, CA owner) for a disclosed CA certificate, following parents up to a root."""
    seen = set()
    while fp in ccadb and fp not in seen:
        seen.add(fp)
        name, parent, owner, kind = ccadb[fp]
        if kind == "Root Certificate" or not parent or parent == fp:
            return name, owner
        if parent not in ccadb:
            return name, owner
        fp = parent
    return None


chains = {}
for fn in sorted(glob.glob(f"{W}/f_*.tsv")):
    if fn.endswith("f_valid_chains.tsv"):
        continue
    key = fn.rsplit("f_", 1)[1][:-4]
    month = MONTH.get(key, key)  # local extracts are named by partition id, production ones by month
    with open(fn, newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            k = (r["sni"], r["issuer"], r["inter_fp"])
            c = chains.get(k)
            if c is None:
                c = chains[k] = {"obs": 0, "asns": set(), "ccs": set(), "ip_asns": set(), "first": r["first"],
                                 "last": r["last"], "sample": r["sample_uid"], "leaf": r["a_leaf_fp"],
                                 "ip_org": r["an_ip_org"], "chain_len": r["chain_len"], "top": r.get("a_top_fp", "").lower(),
                                 "by_month": collections.defaultdict(set)}
            c["obs"] += int(r["obs"])
            c["by_month"][month].update(x for x in r["asn_set"].split(",") if x)
            c["asns"].update(x for x in r["asn_set"].split(",") if x)
            c["ccs"].update(x for x in r["cc_set"].split(",") if x)
            c["ip_asns"].update(x for x in r["ip_asn_set"].split(",") if x)
            c["first"] = min(c["first"], r["first"]); c["last"] = max(c["last"], r["last"])

by_sni = collections.defaultdict(list)
for (sni, issuer, fp), c in chains.items():
    c.update(sni=sni, issuer=issuer, inter_fp=fp)
    # the root this chain leads to: from the issuing intermediate, else from the top of the chain the server sent
    c["root"] = root_of(fp.lower()) or root_of(c["top"])
    by_sni[sni].append(c)

issuer_snis = collections.Counter(c["issuer"] for c in chains.values())
cands = []
for sni, cs in by_sni.items():
    if len(cs) < 2:
        continue
    top = max(len(c["asns"]) for c in cs)
    if top < 15:
        continue
    dom = [c for c in cs if len(c["asns"]) >= max(5, 0.2 * top)]
    dom_issuers = {c["issuer"] for c in dom}
    dom_fps = {c["inter_fp"] for c in dom}
    dom_ccs = set().union(*(c["ccs"] for c in dom))
    dom_ip = set().union(*(c["ip_asns"] for c in dom))
    for c in cs:
        if c in dom or len(c["asns"]) > 3 or len(c["ccs"]) > 2:
            continue
        months = set(c["by_month"])
        overlap = set().union(*(d["by_month"].get(m, set()) for d in dom for m in months))
        if len(overlap) < 5:
            continue  # the usual chain was not established in the same months: likely a certificate change
        # same root as a usual chain: an ordinary change of intermediate under the same CA, not flagged
        dom_roots = {d["root"] for d in dom if d.get("root")}
        if c.get("root") and c["root"] in dom_roots:
            continue
        # a different root of the same CA organisation (a root migration or cross-signature): not flagged either
        if c.get("root") and c["root"][1] in {r[1] for r in dom_roots}:
            continue
        same_name = c["issuer"] in dom_issuers and c["inter_fp"] not in dom_fps
        other_infra = not (c["ip_asns"] & dom_ip)
        same_country = bool(c["ccs"] & dom_ccs)
        score = 2 * other_infra + same_country + 2 * same_name + (issuer_snis[c["issuer"]] < 50)
        cands.append({
            "sni": sni, "issuer": c["issuer"], "inter_fp": c["inter_fp"], "leaf_fp": c["leaf"],
            "networks": len(c["asns"]), "countries": sorted(c["ccs"]), "obs": c["obs"],
            "served_from_asns": sorted(c["ip_asns"], key=int), "an_ip_org": c["ip_org"],
            "first": c["first"], "last": c["last"], "months": sorted(months), "sample": c["sample"],
            "usual_networks_same_months": len(overlap),
            "usual_issuers": sorted(dom_issuers), "usual_networks": top,
            "root": c["root"][0] if c.get("root") else None, "owner": c["root"][1] if c.get("root") else None,
            "usual_roots": sorted({f"{d['root'][0]} ({d['root'][1]})" for d in dom if d.get("root")}),
            "asns": sorted(c["asns"], key=int)[:50],
            "usual_served_from_asns": sorted(dom_ip, key=int)[:12],
            "flags": {"other_infrastructure": other_infra, "usual_chain_seen_in_same_country": same_country,
                      "same_issuer_name_other_key": same_name,
                      "rare_issuer": issuer_snis[c["issuer"]] < 50},
            "score": score})

cands.sort(key=lambda x: (-x["score"], -x["obs"]))
json.dump(cands, open(f"{W}/valid_chain_candidates.json", "w"), indent=1)
print(len(chains), "chains,", len(by_sni), "SNIs,", len(cands), "candidates")
print(collections.Counter(c["score"] for c in cands))
for c in cands[:40]:
    fl = "".join(k[0].upper() for k, v in c["flags"].items() if v)
    print(f'{c["score"]} {fl:4s} {c["sni"][:34]:34s} {c["issuer"][:34]:34s} usual={",".join(c["usual_issuers"])[:30]:30s} '
          f'{",".join(c["countries"]):6s} n={c["networks"]} obs={c["obs"]} ip={",".join(c["served_from_asns"][:3])} {c["an_ip_org"][:25]}')
