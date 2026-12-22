"""On-path interception: wrong certificates for a site's real IP address.

The destination IP's network (ip_asn) says where the probe *sent* its connection, not who answered.
A transparent box on the path answers for the real server's IP, so a forged certificate looks like
it came from the domain's usual hosting. This separates the cases with evidence that does not
depend on the IP's network:

  same_ip_valid   other networks got a valid certificate from the very same IP for the same site,
                  in overlapping dates: the real server at that IP serves a valid certificate
  one_for_many    in the probe's network, the same wrong leaf certificate answered for 3+ sites
  faster          the wrong handshake was under half the median time of valid handshakes to the same
                  IP from the same network: something closer than the server answered

Input: g_onpath.tsv (sql/g_onpath.sql). Output: onpath.json
"""
import collections, csv, json, re, statistics, sys

sys.path.insert(0, sys.argv[2] if len(sys.argv) > 2 else ".")
csv.field_size_limit(10**9)
W = sys.argv[1]
import classify_invalid as ci  # vendor names and public CA names  # noqa: E402

rows = list(csv.DictReader(open(f"{W}/g_onpath.tsv", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE))
rows = [{k.split(".", 1)[-1]: v for k, v in r.items()} for r in rows]

leaf_snis = collections.defaultdict(set)  # (probe_asn, leaf) -> sites it answered for
for r in rows:
    leaf_snis[(r["probe_asn"], r["leaf_fp"])].add(r["sni"])


def f(x):
    try:
        return float(x)
    except ValueError:
        return 0.0


out, stats = [], collections.Counter()
for r in rows:
    public = r["issuer"].strip().lower() in ci.PUBLIC_CA_NAMES or ci.issuer_valid_snis[r["issuer"]] >= ci.PUBLIC_ISSUER_MIN_SNIS
    if public and r["failure"] == "ssl_invalid_certificate":
        stats["skipped: expired public certificate (probe clock or stale server)"] += 1
        continue
    overlap = r["v_first"] != "1970-01-01" and r["v_first"] <= r["last"] and r["v_last"] >= r["first"]
    same_ip_valid = int(r["v_asns"]) >= 3 and overlap
    one_for_many = len(leaf_snis[(r["probe_asn"], r["leaf_fp"])]) >= 3
    inv_hs, vn_hs = f(r["inv_hs_ms"]), f(r["vn_hs_ms"])
    faster = int(r["vn_obs"]) >= 3 and vn_hs > 0 and 0 < inv_hs < 0.5 * vn_hs
    vend = None if public else ci.vendor(r["issuer"])
    if not same_ip_valid:
        stats["no valid baseline for this IP"] += 1
        continue
    kind = ("security product or middlebox" if vend else
            "on-path box (one certificate for many sites)" if one_for_many else
            "on-path, faster than the real server" if faster else
            "wrong certificate for a working IP")
    stats[kind] += 1
    out.append({"kind": kind, "vendor": vend, "sni": r["sni"], "ip": r["ip"], "cc": r["probe_cc"], "asn": r["probe_asn"],
                "probe_org": r["probe_org"], "issuer": r["issuer"], "subject": r["subject_cn"], "failure": r["failure"],
                "self_signed": r["self_signed"] == "1", "ip_org": f'AS{r["ip_asn"]} {r["ip_org"]}', "obs": int(r["inv_obs"]),
                "probes": int(r["inv_probes"]), "valid_same_ip_networks": int(r["v_asns"]), "valid_same_ip_countries": int(r["v_ccs"]),
                "valid_same_net_obs": int(r["vn_obs"]), "hs_ms": round(inv_hs * 1000, 1),
                "valid_hs_ms": round(vn_hs * 1000, 1) if vn_hs else None,
                "sites_same_leaf_in_net": len(leaf_snis[(r["probe_asn"], r["leaf_fp"])]),
                "first": r["first"], "last": r["last"], "sample": r["sample_uid"]})

# per network: the strongest on-path signal, ranked by sites affected
nets = collections.defaultdict(lambda: {"sites": set(), "obs": 0, "kinds": collections.Counter(), "issuers": collections.Counter(),
                                        "faster": 0, "probes": 0})
for x in out:
    if x["kind"] == "security product or middlebox":
        continue
    n = nets[(x["cc"], x["asn"], x["probe_org"])]
    n["sites"].add(x["sni"]); n["obs"] += x["obs"]; n["kinds"][x["kind"]] += 1; n["issuers"][x["issuer"]] += x["obs"]
    n["faster"] += x["kind"] == "on-path, faster than the real server"; n["probes"] += x["probes"]
ranked = sorted(nets.items(), key=lambda kv: -len(kv[1]["sites"]))
json.dump({"stats": stats, "rows": out,
           "networks": [{"cc": cc, "asn": asn, "org": org, "sites": len(n["sites"]), "obs": n["obs"], "kinds": dict(n["kinds"]),
                         "top_issuers": [i for i, _ in n["issuers"].most_common(3)], "top_sites": sorted(n["sites"])[:8]}
                        for (cc, asn, org), n in ranked]},
          open(f"{W}/onpath.json", "w"), indent=1)
for k, v in stats.most_common():
    print(f"{v:8d}  {k}")
print("\nnetworks with the most sites behind on-path wrong certificates (security products excluded):")
for (cc, asn, org), n in ranked[:25]:
    print(f'{cc} AS{asn:<7} {org[:28]:28s} sites={len(n["sites"]):4d} obs={n["obs"]:6d} {dict(n["kinds"])}  issuers={[i[:28] for i, _ in n["issuers"].most_common(2)]}')
