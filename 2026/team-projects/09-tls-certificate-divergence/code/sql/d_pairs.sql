SELECT tls_server_name AS sni, probe_asn,
       countIf(tls_is_certificate_valid = 1) AS valid_obs, countIf(tls_is_certificate_valid = 0) AS invalid_obs,
       uniqIf(probe_id, tls_is_certificate_valid = 1) AS valid_probes
FROM ooni.obs_web
WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL
  AND (tls_server_name, probe_asn) IN (
      SELECT DISTINCT tls_server_name, probe_asn FROM ooni.obs_web
      WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_is_certificate_valid = 0 AND tls_server_name IS NOT NULL)
GROUP BY sni, probe_asn
FORMAT TSVWithNames
