"""Verify the Certificate Transparency SCTs embedded in suspicious leaf certificates, offline.

A publicly trusted certificate carries Signed Certificate Timestamps: signed promises from CT
logs that the certificate was submitted to them (browsers reject certificates without them).
Verifying each SCT's signature against the log's public key (from Google's CT log list) shows,
without querying any CT service, whether the certificate was really logged.

The certificates come from OONI's raw measurements (tls_handshakes[].peer_certificates), fetched
once per candidate from api.ooni.io and cached.

usage: python sct_check.py CANDIDATES_JSON LOG_LIST_JSON RAW_CACHE_DIR OUT_JSON [N]
Needs the `cryptography` package (>= 38).
"""
import base64
import concurrent.futures
import datetime
import hashlib
import json
import os
import struct
import sys
import urllib.request

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

CANDS, LOG_LIST, RAW, OUT = sys.argv[1:5]
N = int(sys.argv[5]) if len(sys.argv) > 5 else 200
API = "https://api.ooni.io/api/v1/raw_measurement?measurement_uid="


def load_logs():
    logs = {}
    for op in json.load(open(LOG_LIST))["operators"]:
        for log in op.get("logs", []) + op.get("tiled_logs", []):
            logs[base64.b64decode(log["log_id"])] = {
                "name": log.get("description") or log.get("submission_url") or log.get("url", "?"), "operator": op["name"],
                "key": serialization.load_der_public_key(base64.b64decode(log["key"])),
                "state": next(iter(log.get("state", {"unknown": 0}))),
            }
    return logs


def raw_measurement(uid):
    path = os.path.join(RAW, f"{uid}.json")
    if not os.path.exists(path):
        with urllib.request.urlopen(API + uid, timeout=60) as resp, open(path + ".tmp", "wb") as f:
            f.write(resp.read())
        os.replace(path + ".tmp", path)
    return json.load(open(path))


def chains_in(measurement):
    """Every certificate chain (list of DER) presented in the measurement's TLS handshakes."""
    for hs in (measurement.get("test_keys") or {}).get("tls_handshakes") or []:
        certs = [base64.b64decode(c["data"]) for c in hs.get("peer_certificates") or [] if c.get("format") == "base64"]
        if certs:
            yield hs.get("server_name"), certs


def verify_sct(sct, leaf, issuer, logs):
    log = logs.get(sct.log_id)
    if log is None:
        return {"log": base64.b64encode(sct.log_id).decode(), "known_log": False, "verified": False}
    ts = int(sct.timestamp.replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)
    issuer_key_hash = hashlib.sha256(issuer.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).digest()
    tbs = leaf.tbs_precertificate_bytes
    ext = sct.extension_bytes
    # RFC 6962 3.2: digitally-signed struct over a precert_entry
    signed = (struct.pack(">BBQH", 0, 0, ts, 1) + issuer_key_hash + len(tbs).to_bytes(3, "big") + tbs
              + struct.pack(">H", len(ext)) + ext)
    try:
        if isinstance(log["key"], ec.EllipticCurvePublicKey):
            log["key"].verify(sct.signature, signed, ec.ECDSA(hashes.SHA256()))
        elif isinstance(log["key"], rsa.RSAPublicKey):
            log["key"].verify(sct.signature, signed, padding.PKCS1v15(), hashes.SHA256())
        ok = True
    except InvalidSignature:
        ok = False
    return {"log": log["name"], "operator": log["operator"], "log_state": log["state"], "known_log": True,
            "verified": ok, "timestamp": sct.timestamp.isoformat()}


def check(cand, logs):
    out = {"sni": cand["sni"], "leaf_fp": cand["leaf_fp"], "sample": cand["sample"]}
    try:
        m = raw_measurement(cand["sample"])
    except Exception as e:  # network or API error: report, don't guess
        return {**out, "error": f"fetch: {e}"}
    for _, certs in chains_in(m):
        if hashlib.sha256(certs[0]).hexdigest() != cand["leaf_fp"].lower():
            continue
        leaf = x509.load_der_x509_certificate(certs[0])
        issuer_der = next((c for c in certs[1:] if x509.load_der_x509_certificate(c).subject == leaf.issuer), None)
        issuer = x509.load_der_x509_certificate(issuer_der) if issuer_der else None
        try:
            scts = leaf.extensions.get_extension_for_class(x509.PrecertificateSignedCertificateTimestamps).value
        except x509.ExtensionNotFound:
            scts = []
        results = [verify_sct(s, leaf, issuer, logs) for s in scts] if issuer else []
        operators = {r["operator"] for r in results if r["verified"]}
        return {**out, "found": True, "subject": leaf.subject.rfc4514_string(), "issuer": leaf.issuer.rfc4514_string(),
                "not_before": leaf.not_valid_before.isoformat(), "not_after": leaf.not_valid_after.isoformat(),
                # changed after the hackathon: a leaf without a SAN extension raised ExtensionNotFound
                "san": [n for n in leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
                        .get_values_for_type(x509.DNSName)][:20]
                       if any(isinstance(e.value, x509.SubjectAlternativeName) for e in leaf.extensions) else [],
                "issuer_in_chain": issuer is not None,
                "issuer_fp": hashlib.sha256(issuer_der).hexdigest() if issuer_der else None, "scts": results, "sct_count": len(scts),
                "verified_scts": sum(r["verified"] for r in results), "verified_operators": sorted(operators)}
    return {**out, "found": False}


def main():
    logs = load_logs()
    cands = [c for c in json.load(open(CANDS)) if c["score"] >= 2][:N]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda c: check(c, logs), cands))
    json.dump(results, open(OUT, "w"), indent=1)
    for r in results:
        if r.get("error") or not r.get("found"):
            print(f'  ?  {r["sni"]}: {r.get("error") or "leaf not in sample measurement"}')
        else:
            print(f'  {r["verified_scts"]}/{r["sct_count"]} SCTs verified ({", ".join(r["verified_operators"])})  {r["sni"]}')
    found = [r for r in results if r.get("found")]
    print(f"{len(results)} candidates, {len(found)} certificates recovered, "
          f"{sum(1 for r in found if r['verified_scts'] >= 2)} with >= 2 verified SCTs, "
          f"{sum(1 for r in found if r['sct_count'] == 0)} with none")


if __name__ == "__main__":
    main()
