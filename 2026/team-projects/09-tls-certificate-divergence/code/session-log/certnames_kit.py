"""Look up, in the local ClickHouse, the certificate behind each sample measurement on the page, for
build_certnames.py: certnames_new_raw.json (CN, SANs, issuer, validity), dn_all.json (full subject and
issuer DNs) and raw_names_todo.json (certificates with an empty subject, to read from the raw measurement
with raw_names.py).

Put together from four inline steps in the hackathon session log, 2026-10-12 UTC:
  14:03:03  certnames_rows.sql.tmpl and the local lookup (certnames_local.json)
  14:07:06  the merge into certnames_new_raw.json
  14:14:38  dn_rows.sql.tmpl and the local DN lookup
  14:17:35  the list of certificates with an empty subject DN (raw_names_todo3.json)
The two SQL templates and the merge are verbatim. What changed:
  - On the day, the sample list was the keys of an earlier cert-names.json, and whatever the local build
    (2026-05-12 to 2026-10-08) didn't hold was looked up on production through the notebook server.
    Here the samples are the (measurement, site) pairs of the blockpage and redirected rows of a first
    build of details.json, and everything is looked up in the local ClickHouse.
  - Connection settings come from the environment instead of the hackathon's local server.

usage: CH_URL=http://127.0.0.1:8123 CH_USER=ooni CH_PASSWORD=ooni python3 certnames_kit.py DETAILS_JSON WORKDIR
"""
import base64, json, os, sys, urllib.request

DETAILS, W = sys.argv[1:3]
URL = os.environ.get("CH_URL", "http://127.0.0.1:8123") + "/?readonly=1&max_threads=4&max_memory_usage=4000000000&max_execution_time=900"
AUTH = "Basic " + base64.b64encode(f'{os.environ.get("CH_USER", "ooni")}:{os.environ.get("CH_PASSWORD", "ooni")}'.encode()).decode()

# 14:03:03
CERTNAMES_ROWS = """SELECT measurement_uid, tls_server_name AS sni,
       argMin(tuple(ifNull(tls_end_entity_certificate_subject_common_name, ''), tls_end_entity_certificate_san_list,
                    ifNull(tls_end_entity_certificate_issuer_common_name, ''), ifNull(tls_is_certificate_valid, 1)),
              ifNull(tls_is_certificate_valid, 1)) AS chosen
FROM {table}
WHERE measurement_uid IN ({uids}) AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL
GROUP BY measurement_uid, sni
"""
# 14:14:38
DN_ROWS = """SELECT measurement_uid, tls_server_name AS sni,
       argMin(tuple(ifNull(tls_end_entity_certificate_subject, ''), ifNull(tls_end_entity_certificate_issuer, '')), ifNull(tls_is_certificate_valid, 1)) AS dn
FROM {table}
WHERE measurement_uid IN ({uids}) AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL
GROUP BY measurement_uid, sni
"""


def query(tmpl, uids):
    q = tmpl.format(table="ooni.obs_web", uids=",".join("'" + u + "'" for u in uids)) + " FORMAT JSONCompact"
    req = urllib.request.Request(URL, data=q.encode(), headers={"Authorization": AUTH})
    return json.load(urllib.request.urlopen(req, timeout=1000))["data"]


# the samples: (measurement, site) of every blockpage and redirected row
det = json.load(open(DETAILS))
cn = {}
for layer in ("redirected", "local_blockpage"):
    for rows in det.get(layer, {}).values():
        for r in rows:
            if r.get("sample") and r.get("sni"):
                cn.setdefault(r["sample"], {"sni": r["sni"]})
uids = list(cn)

# 14:03:03: the local lookup
out = {}
for i in range(0, len(uids), 5000):
    for uid, sni, (cn_, san, iss, valid) in query(CERTNAMES_ROWS, uids[i:i + 5000]):
        if sni == cn[uid]["sni"]:
            out[uid] = {"cn": cn_, "san": san, "issuer": iss, "valid": int(valid)}
local = out
print(len(uids), "samples;", len(out), "resolved locally")

# 14:07:06: the merge (no hub here)
old, hub = cn, {}
new, missing = {}, []
for uid, e in old.items():
    sni = e["sni"]
    if uid in local:
        c = local[uid]; cn_, san, iss, valid = c["cn"], c["san"], c["issuer"], c["valid"]
    elif f"{uid}|{sni}" in hub:
        cn_, san, iss, valid = hub[f"{uid}|{sni}"]
    else:
        missing.append(uid); continue
    new[uid] = {"sni": sni, "cn": cn_, "san": san, "issuer": iss, "valid": int(valid)}
print(len(old), "samples;", len(new), "re-derived;", len(missing), "not found")
json.dump({"new": new, "missing": missing}, open(f"{W}/certnames_new_raw.json", "w"))

# 14:14:38: full DNs for the nameless ones (empty CN and SAN, or empty issuer CN)
todo = [[u, e["sni"]] for u, e in new.items() if (not e["cn"].strip() and not e["san"]) or not e["issuer"].strip()]
want = {u: s for u, s in todo}
dns = {}
for i in range(0, len(todo), 5000):
    dns.update({f"{u}|{s}": dn for u, s, dn in query(DN_ROWS, [u for u, _ in todo[i:i + 5000]]) if want.get(u) == s})
json.dump(dns, open(f"{W}/dn_all.json", "w"))
print(len(todo), "nameless samples;", len(dns), "DNs locally")

# 14:17:35: an empty subject DN may be an IP-address certificate: read those from the raw measurement
need = [[k.split('|', 1)[0], k.split('|', 1)[1]] for k, (subj, iss) in dns.items() if not subj.strip()]
json.dump(need, open(f"{W}/raw_names_todo.json", "w"))
print(len(need), "to read from raw measurements")
