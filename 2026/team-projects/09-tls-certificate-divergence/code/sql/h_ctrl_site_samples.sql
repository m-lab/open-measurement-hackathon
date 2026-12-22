SELECT w.probe_cc AS probe_cc, w.issuer AS issuer, w.subject_cn AS subject_cn, w.failure AS failure, w.sni AS sni,
       anyIf(w.measurement_uid, c.measurement_uid != '' AND c.ctl_tls_ok = 1) AS sample_uid
FROM (
    SELECT measurement_uid, tls_server_name AS sni, ip, probe_cc,
           ifNull(tls_end_entity_certificate_issuer_common_name, '') AS issuer,
           ifNull(tls_end_entity_certificate_subject_common_name, '') AS subject_cn,
           ifNull(tls_failure, '') AS failure
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30 AND test_name = 'web_connectivity'
      AND tls_is_certificate_valid = 0 AND tls_end_entity_certificate_fingerprint IS NOT NULL
      AND tls_server_name IS NOT NULL AND ip IS NOT NULL
) AS w
INNER JOIN (
    SELECT measurement_uid, ip, tls_server_name AS sni, max(tls_success) AS ctl_tls_ok
    FROM ooni.obs_web_ctrl
    WHERE tls_server_name IS NOT NULL AND tls_success IS NOT NULL
      AND measurement_uid IN (
          SELECT measurement_uid FROM ooni.obs_web
          WHERE measurement_start_time >= toDate(bucket_date) - 30 AND test_name = 'web_connectivity'
            AND tls_is_certificate_valid = 0 AND tls_end_entity_certificate_fingerprint IS NOT NULL)
    GROUP BY measurement_uid, ip, sni
    HAVING ctl_tls_ok = 1
) AS c ON w.measurement_uid = c.measurement_uid AND w.ip = c.ip AND w.sni = c.sni
GROUP BY probe_cc, issuer, subject_cn, failure, sni
FORMAT TSVWithNames
