"""Check OONI's valid TLS chains against public CA disclosures and Certificate Transparency.

1. Every issuing intermediate seen in OONI's valid chains is looked up in CCADB (the Common CA
   Database, where every publicly trusted CA certificate must be disclosed). An intermediate that
   chains to a trusted root but is not in CCADB is a red flag on its own.
2. For the top-ranked divergent chains (valid_chains.py), the leaf certificate is looked up in
   Certificate Transparency logs via crt.sh (with retries), falling back to Cert Spotter. A
   publicly trusted leaf that was never logged is the signature of a mis-issued certificate.
3. Chains issued by government-operated CAs are listed, with the domains they were seen for.

usage: python3 ct_check.py WORKDIR CCADB_CSV [N_LEAF_LOOKUPS]
Output: WORKDIR/ct_check.json
"""
import collections
import csv
import glob
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

csv.field_size_limit(10**9)
WORK, CCADB_CSV = sys.argv[1], sys.argv[2]
N_LEAF = int(sys.argv[3]) if len(sys.argv) > 3 else 60
UA = {"User-Agent": "ooni-imc-hackathon-tls-divergence/0.1 (research; contact via ooni.org)"}
GOVERNMENT = re.compile(r"government|ministry|ministerio|minist[eè]re|national|state |federal|"
                        r"republic|agency|post\b|hongkong post|tuntrust|fnmt|"
                        r"bundes|presidency|administration", re.I)


def load_ccadb():
    db = {}
    with open(CCADB_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            db[r["SHA-256 Fingerprint"].lower()] = {
                "owner": r["CA Owner"], "name": r["Certificate Name"], "type": r["Certificate Record Type"],
                "country": r["Country"], "revocation": r["Revocation Status"],
                "mozilla": r["Mozilla Status"] or r["Status of Root Cert"], "parent": r["Parent Certificate Name"],
                "subordinate_owner": r["Subordinate CA Owner"]}
    return db


def load_chains():
    """(issuer CN, intermediate fingerprint) -> SNIs, countries and networks it was seen with."""
    chains = collections.defaultdict(lambda: {"snis": collections.Counter(), "ccs": set(), "obs": 0, "tops": set(), "sample": ""})
    for fn in glob.glob(f"{WORK}/f_*.tsv"):
        if fn.endswith("f_valid_chains.tsv"):
            continue
        with open(fn, newline="") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                c = chains[(r["issuer"], r["inter_fp"].lower())]
                c["snis"][r["sni"]] += int(r["obs"])
                c["ccs"].update(x for x in r["cc_set"].split(",") if x)
                c["obs"] += int(r["obs"])
                c["tops"].add(r.get("a_top_fp", "").lower())
                c["sample"] = c["sample"] or r.get("sample_uid", "")
    return chains


def get_json(url, tries=4, timeout=30):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 429:
                time.sleep(60)
            else:
                time.sleep(5 * (attempt + 1))
    return None


CRTSH_FAILURES = 0  # consecutive crt.sh failures; after 3, stop trying it


def leaf_in_ct(sni, leaf_fp):
    """Is this leaf certificate in CT? Returns (answer, source): True, False or None (unknown)."""
    global CRTSH_FAILURES
    if CRTSH_FAILURES < 3:
        found = get_json(f"https://crt.sh/?q={leaf_fp}&output=json", tries=2)
        if found is not None:
            CRTSH_FAILURES = 0
            return bool(found), "crt.sh"
        CRTSH_FAILURES += 1
    # Cert Spotter only lists unexpired certificates; a miss there is weaker evidence
    url = ("https://api.certspotter.com/v1/issuances?" +
           urllib.parse.urlencode({"domain": sni, "include_subdomains": "false", "expand": "dns_names"}))
    found = get_json(url, tries=2)
    if found is None:
        return None, "unreachable"
    return any(i.get("cert_sha256", "").lower() == leaf_fp for i in found), "certspotter (unexpired only)"


def main():
    ccadb = load_ccadb()
    chains = load_chains()
    # sanity check: the fingerprint format matches CCADB's for the bulk of observations
    matched = sum(c["obs"] for (_, fp), c in chains.items() if fp in ccadb or c["tops"] & ccadb.keys())
    total = sum(c["obs"] for c in chains.values())
    print(f"{len(chains)} (issuer, intermediate) pairs; {matched / total:.1%} of valid observations "
          f"have an intermediate disclosed in CCADB")

    undisclosed = []
    for (issuer, fp), c in chains.items():
        # some servers send an extra certificate (an old or duplicate leaf) before the real
        # intermediate: the chain is disclosed if its top certificate is in CCADB
        if fp and fp not in ccadb and not (c["tops"] & ccadb.keys()):
            undisclosed.append({"issuer": issuer, "inter_fp": fp, "obs": c["obs"], "countries": sorted(c["ccs"]),
                                "snis": len(c["snis"]), "top_snis": [s for s, _ in c["snis"].most_common(8)]})
    undisclosed.sort(key=lambda x: -x["obs"])

    revoked = []
    government = []
    for (issuer, fp), c in chains.items():
        ca = ccadb.get(fp)
        if not ca:
            continue
        entry = {"sample": c["sample"], "issuer": issuer, "inter_fp": fp, "ca_owner": ca["owner"], "ca_country": ca["country"],
                 "ca_name": ca["name"], "revocation": ca["revocation"], "obs": c["obs"],
                 "countries": sorted(c["ccs"]), "snis": len(c["snis"]),
                 "top_snis": [s for s, _ in c["snis"].most_common(10)]}
        if ca["revocation"] and ca["revocation"].lower() not in ("not revoked", ""):
            revoked.append(entry)
        if GOVERNMENT.search(ca["owner"]) or GOVERNMENT.search(ca["subordinate_owner"] or ""):
            government.append(entry)
    revoked.sort(key=lambda x: -x["obs"])
    government.sort(key=lambda x: (x["ca_owner"], -x["obs"]))

    cands = json.load(open(f"{WORK}/valid_chain_candidates.json"))
    for c in cands:
        ca = ccadb.get(c["inter_fp"].lower())
        c["intermediate_in_ccadb"] = ca is not None
        c["intermediate_ca_owner"] = ca["owner"] if ca else None
        c["intermediate_ca_country"] = ca["country"] if ca else None
    looked = 0
    for c in cands:
        if looked >= N_LEAF:
            break
        if c["score"] < 3 and c["intermediate_in_ccadb"]:
            continue
        c["leaf_in_ct"], c["ct_source"] = leaf_in_ct(c["sni"], c["leaf_fp"].lower())
        looked += 1
        print(f'  CT {c["leaf_in_ct"]!s:5} ({c["ct_source"]}) ccadb={c["intermediate_in_ccadb"]!s:5} '
              f'{c["sni"]} via {c["issuer"]} [{",".join(c["countries"])}]', flush=True)
        time.sleep(3)

    json.dump({"ccadb_match_share": matched / total, "undisclosed_intermediates": undisclosed,
               "revoked_intermediates": revoked, "government_ca_chains": government, "candidates": cands},
              open(f"{WORK}/ct_check.json", "w"), indent=1)
    print(f"undisclosed intermediates: {len(undisclosed)}; revoked: {len(revoked)}; "
          f"government-operated CA chains: {len(government)} ({len({g['ca_owner'] for g in government})} owners)")


if __name__ == "__main__":
    main()
