"""For certificates whose names are missing from obs_web, read the raw certificate the probe received.

obs_web keeps only DNS names in tls_end_entity_certificate_san_list, so certificates issued for IP
addresses (e.g. Let's Encrypt's IP certificates) look as if they were issued for nothing. This
fetches each raw measurement once (sequentially, about one per second, cached) and records the full
subject and issuer DNs and every SAN entry (DNS names and IP addresses) of the anomalous connection.

usage: python raw_names.py IN_JSON RAW_DIR OUT_JSON   (needs `cryptography`)
"""
import base64, json, os, sys, time, urllib.request
from cryptography import x509

IN, RAW, OUT = sys.argv[1:4]
todo = json.load(open(IN))  # [[uid, sni], ...]
out = json.load(open(OUT)) if os.path.exists(OUT) else {}
for n, (uid, sni) in enumerate(todo):
    key = f"{uid}|{sni}"
    if key in out:
        continue
    path = os.path.join(RAW, uid + ".json")
    if not os.path.exists(path):
        time.sleep(1)  # one request at a time, gently
        try:
            with urllib.request.urlopen("https://api.ooni.io/api/v1/raw_measurement?measurement_uid=" + uid, timeout=60) as r:
                open(path + ".tmp", "wb").write(r.read())
            os.replace(path + ".tmp", path)
        except Exception as e:
            out[key] = {"error": repr(e)[:120]}
            continue
    m = json.load(open(path))
    best = None
    for h in (m.get("test_keys") or {}).get("tls_handshakes") or []:
        if h.get("server_name") != sni or not h.get("peer_certificates"):
            continue
        c = x509.load_der_x509_certificate(base64.b64decode(h["peer_certificates"][0]["data"]))
        try:
            san = [f"IP {g.value}" if isinstance(g, x509.IPAddress) else str(g.value) for g in
                   c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value]
        except x509.ExtensionNotFound:
            san = []
        entry = {"subject_dn": c.subject.rfc4514_string(), "issuer_dn": c.issuer.rfc4514_string(), "san_all": san,
                 "address": h.get("address"), "failure": h.get("failure")}
        if best is None or (h.get("failure") and not best.get("failure")):  # prefer the failing (anomalous) handshake
            best = entry
    out[key] = best or {"error": "no handshake for this site in the raw measurement"}
    if n % 20 == 0:
        json.dump(out, open(OUT, "w")); print(n, "of", len(todo), flush=True)
json.dump(out, open(OUT, "w"))
print("done", len(out), "errors", sum(1 for v in out.values() if "error" in v))
