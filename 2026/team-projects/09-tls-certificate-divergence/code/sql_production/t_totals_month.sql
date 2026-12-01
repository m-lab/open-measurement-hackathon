SELECT probe_cc, count() AS tls_obs, countIf(tls_is_certificate_valid = 0) AS invalid_obs, uniq(probe_asn) AS nets
FROM obs_web
WHERE bucket_date >= %(start)s AND bucket_date < %(end)s AND measurement_start_time >= toDate(substring(bucket_date, 1, 10)) - 30
  AND tls_end_entity_certificate_fingerprint IS NOT NULL
GROUP BY probe_cc
