"""Pick up to 4 sample measurements per on-path pattern (one per probe network) for verify_onpath.py.

From the hackathon session log, 2026-10-12 11:32:09 UTC (inline Python, not saved as a file on the day).
Verbatim except: the work directory is the first argument instead of /home/aagbsn/imc/work.
The eight patterns were chosen by hand from what onpath.json showed on the day.

usage: python3 onpath_samples.py WORKDIR   (reads onpath.json, writes onpath_samples.json)
"""
import sys
W = sys.argv[1]
import json, collections
d = json.load(open(f'{W}/onpath.json'))
patterns = {
  "blank": lambda x: x["issuer"] == "" and x["subject"] == "" and x["cc"] == "RU",
  "ertelecom_ru": lambda x: x["subject"] == "*.ertelecom.ru" and x["cc"] == "RU",
  "ertelecom_abroad": lambda x: x["subject"] == "*.ertelecom.ru" and x["cc"] != "RU",
  "is74": lambda x: x["subject"] == "*.is74.ru",
  "digi": lambda x: x["issuer"] == "core1.netops.test",
  "russian_trusted": lambda x: "Russian Trusted" in x["issuer"],
  "allot": lambda x: "allot.com" in x["issuer"],
  "cato": lambda x: x["issuer"].startswith("Cato Networks"),
}
picks = {}
for name, test in patterns.items():
    seen_nets, out = set(), []
    for x in sorted((x for x in d["rows"] if test(x)), key=lambda x: -x["obs"]):
        if x["asn"] in seen_nets: continue
        seen_nets.add(x["asn"]); out.append({k: x[k] for k in ("sample", "sni", "ip", "cc", "asn", "probe_org", "issuer", "subject", "hs_ms", "valid_hs_ms", "valid_same_ip_networks")})
        if len(out) == 4: break
    picks[name] = out
    print(name, len(out), [(o["cc"], o["sni"], o["sample"][:20]) for o in out][:4])
json.dump(picks, open(f"{W}/onpath_samples.json", "w"), indent=1)
