"""state_ca.json for the page: sites answered with a certificate from Russia's state CA (i_ru_state_ca.tsv).

From the hackathon session log, 2026-10-12 11:44:22 UTC (inline Python). Verbatim except: paths come from
the arguments, the three counts are read from untrusted_named_counts.json instead of being typed in
(on the day: 469, 56 and 354), and "period" is the second argument.

usage: python3 state_ca.py WORKDIR PERIOD
"""
import sys
W, PERIOD = sys.argv[1], sys.argv[2]
import csv, json
csv.field_size_limit(10**9)
rows = list(csv.DictReader(open(f"{W}/i_ru_state_ca.tsv"), delimiter="\t", quoting=csv.QUOTE_NONE))
out = {
  "period": PERIOD,
  **json.load(open(f"{W}/untrusted_named_counts.json")),
  "sites": [{"sni": r["sni"], "countries": r["rt_ccs"].split(","), "obs": int(r["rt_obs"]), "networks": int(r["rt_nets"]),
             "control_same_cert": int(r["ctrl_fail"]), "control_working_cert": int(r["ctrl_ok"]),
             "other_valid_obs": int(r["valid_obs"] or 0), "other_issuers": [i for i in (r["valid_issuers"] or "").split(" | ") if i][:3],
             "sample": r["sample"]} for r in rows],
}
json.dump(out, open(f"{W}/state_ca.json", "w"), indent=1)
print(len(out["sites"]), "sites;", sum(s["control_working_cert"] for s in out["sites"]), "control-confirmed interceptions")
