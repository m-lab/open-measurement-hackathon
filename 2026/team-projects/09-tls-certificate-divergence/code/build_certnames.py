"""Build data/cert-names.json: for each sample measurement on the page, what its anomalous certificate
was issued for.

The certificate is the one from the *anomalous* connection (the probe's invalid handshake for that
site), not another connection in the same measurement. Names come from obs_web (subject CN, DNS SANs);
for certificates obs_web shows as nameless, from the raw certificate (raw_names.py): IP-address SANs,
which obs_web does not keep, and the full subject and issuer DNs.

usage: python3 build_certnames.py CERTNAMES_NEW_RAW_JSON RAW_NAMES_JSON DN_JSON OUT_JSON
"""
import ipaddress, json, sys

NEW, RAW, DN, OUT = sys.argv[1:5]
new = json.load(open(NEW))["new"]
raw = json.load(open(RAW))
dns = json.load(open(DN))  # "uid|sni" -> [subject DN, issuer DN] from obs_web, for certificates without a CN


def covers(name, sni):
    name, sni = name.lower().strip(), sni.lower().strip()
    if name.startswith("ip "):
        try:
            return ipaddress.ip_address(name[3:]) == ipaddress.ip_address(sni)
        except ValueError:
            return False
    if name == sni:
        return True
    return name.startswith("*.") and sni.count(".") == name.count(".") and sni.split(".", 1)[1] == name[2:]


out = {}
for uid, e in new.items():
    sni = e["sni"]
    names = [e["cn"]] if e["cn"].strip() else []
    names += [x for x in e["san"] if x not in names]
    entry = {"sni": sni, "cn": e["cn"], "issuer": e["issuer"], "valid": e["valid"]}
    subj_dn, iss_dn = dns.get(f"{uid}|{sni}", ["", ""])
    r = raw.get(f"{uid}|{sni}") or {}
    if r and "error" not in r:
        names += [x for x in r.get("san_all", []) if x not in names]  # IP-address names obs_web does not keep
        subj_dn, iss_dn = subj_dn or r.get("subject_dn", ""), iss_dn or r.get("issuer_dn", "")
    if not e["cn"].strip() and subj_dn:
        entry["subject_dn"] = subj_dn
    if not e["issuer"].strip() and iss_dn:
        entry["issuer_dn"] = iss_dn
    entry["san"] = [x for x in names if x != e["cn"]]
    entry["n_san"] = len(names)
    entry["match"] = any(covers(x, sni) for x in names)
    out[uid] = entry
json.dump(out, open(OUT, "w"), separators=(",", ":"))
nameless = sum(1 for v in out.values() if not v["cn"] and not v["san"])
print(f"{len(out)} samples; matching the requested name: {sum(v['match'] for v in out.values())}; "
      f"with an IP-address name: {sum(any(x.startswith('IP ') for x in v['san']) for v in out.values())}; "
      f"still without any name: {nameless} (of which with a subject DN: {sum(1 for v in out.values() if not v['cn'] and not v['san'] and v.get('subject_dn'))}); "
      f"issuer without CN: {sum(1 for v in out.values() if not v['issuer'])} (with an issuer DN: {sum(1 for v in out.values() if not v['issuer'] and v.get('issuer_dn'))})")
