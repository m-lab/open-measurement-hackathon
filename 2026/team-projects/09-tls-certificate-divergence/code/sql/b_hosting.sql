SELECT tls_server_name AS sni, ifNull(ip_asn, 0) AS ip_asn, ifNull(any(ip_as_org_name), '') AS ip_org,
       count() AS obs, uniq(probe_asn) AS asns
FROM ooni.obs_web
WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL AND tls_is_certificate_valid = 1
GROUP BY sni, ip_asn
FORMAT TSVWithNames
