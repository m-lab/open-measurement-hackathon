"""Check on-path interception samples against their raw OONI measurements.

For each sample (a site, the IP the probe connected to, the probe's network) this reads the raw
web_connectivity measurement and reports:
  - the probe's certificate for that IP (subject, issuer, SANs) and its TLS handshake time
  - whether the probe's own DNS answers contained that IP, and which resolvers answered
  - whether OONI's control (the test helper, outside the probe's network) resolved the same IP and
    completed a TLS handshake with it for the same site
A working control handshake to the same IP, with a wrong certificate on the probe's side, places the
interception on the probe's path, not at the server and not in DNS.

usage: python verify_onpath.py SAMPLES_JSON RAW_CACHE_DIR OUT_JSON   (needs `cryptography`)
"""
import base64, json, os, sys, urllib.request

from cryptography import x509

SAMPLES, RAW, OUT = sys.argv[1:4]
API = "https://api.ooni.io/api/v1/raw_measurement?measurement_uid="


def raw(uid):
    path = os.path.join(RAW, f"{uid}.json")
    if not os.path.exists(path):
        with urllib.request.urlopen(API + uid, timeout=60) as r, open(path + ".tmp", "wb") as f:
            f.write(r.read())
        os.replace(path + ".tmp", path)
    return json.load(open(path))


def cert_summary(pc):
    if not pc:
        return None
    c = x509.load_der_x509_certificate(base64.b64decode(pc[0]["data"]))
    try:
        san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        san = []
    return {"subject": c.subject.rfc4514_string(), "issuer": c.issuer.rfc4514_string(), "san": san[:6],
            "not_before": c.not_valid_before.date().isoformat()}


def check(s):
    m = raw(s["sample"])
    tk = m.get("test_keys") or {}
    addr = f'{s["ip"]}:443' if ":" not in s["ip"] else f'[{s["ip"]}]:443'
    probe_dns = [a.get("ipv4") or a.get("ipv6") for q in tk.get("queries") or [] for a in q.get("answers") or []]
    resolvers = sorted({q.get("resolver_address") or q.get("engine") for q in tk.get("queries") or []})
    hs = [h for h in tk.get("tls_handshakes") or [] if h.get("address") == addr and h.get("server_name") == s["sni"]]
    h = hs[0] if hs else {}
    ctrl = tk.get("control") or {}
    ctrl_tls = (ctrl.get("tls_handshake") or {}).get(addr)
    ctrl_tcp = (ctrl.get("tcp_connect") or {}).get(addr)
    return {**s, "test_name": m.get("test_name"), "probe_resolver": f'{m.get("resolver_asn")} {m.get("resolver_network_name")}',
            "probe_dns_has_ip": s["ip"] in probe_dns, "probe_resolvers": resolvers,
            "control_dns_has_ip": s["ip"] in ((ctrl.get("dns") or {}).get("addrs") or []),
            "control_tcp": ctrl_tcp, "control_tls": ctrl_tls,
            "probe_tls_failure": h.get("failure"),
            "probe_hs_ms": round((h["t"] - h["t0"]) * 1000, 1) if h.get("t") and h.get("t0") else None,
            "probe_cert": cert_summary(h.get("peer_certificates"))}


picks = json.load(open(SAMPLES))
results = {}
for name, samples in picks.items():
    results[name] = []
    for s in samples:
        try:
            r = check(s)
        except Exception as e:  # report and continue: one bad sample should not hide the others
            r = {**s, "error": repr(e)[:200]}
        results[name].append(r)
        ct = r.get("control_tls") or {}
        pc = r.get("probe_cert") or {}
        print(f'{name:16s} {r["cc"]} AS{r["asn"]:<6} {r["sni"][:26]:26s} {r.get("test_name") or "?":16s} '
              f'dnsIP={str(r.get("probe_dns_has_ip"))[0]} ctrlDNS={str(r.get("control_dns_has_ip"))[0]} '
              f'ctrlTLS={ct.get("status")}/{(ct.get("failure") or "")[:18]} probe={r.get("probe_tls_failure")} '
              f'{r.get("probe_hs_ms")}ms | {pc.get("subject", "")[:40]} <- {pc.get("issuer", "")[:40]}'
              + (f' ERR {r["error"][:80]}' if r.get("error") else ""), flush=True)
json.dump(results, open(OUT, "w"), indent=1)
