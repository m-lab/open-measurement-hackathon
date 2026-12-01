SELECT tls_server_name AS sni, ifNull(ip_asn, 0) AS ip_asn, ifNull(any(ip_as_org_name), '') AS ip_org,
       count() AS obs, uniq(probe_asn) AS asns
FROM obs_web
WHERE bucket_date >= %(start)s AND bucket_date < %(end)s AND measurement_start_time >= toDate(substring(bucket_date, 1, 10)) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL AND tls_is_certificate_valid = 1
GROUP BY sni, ip_asn
