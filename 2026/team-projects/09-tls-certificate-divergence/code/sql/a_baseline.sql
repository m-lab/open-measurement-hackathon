SELECT tls_server_name AS sni,
       ifNull(tls_end_entity_certificate_issuer_common_name, '') AS issuer,
       tls_is_certificate_valid AS valid,
       count() AS obs, uniq(probe_asn) AS asns, uniq(probe_cc) AS ccs,
       uniq(tls_end_entity_certificate_fingerprint) AS fps
FROM ooni.obs_web
WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL
GROUP BY sni, issuer, valid
FORMAT TSVWithNames
