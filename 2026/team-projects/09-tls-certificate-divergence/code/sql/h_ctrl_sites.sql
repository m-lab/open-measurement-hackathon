SELECT w.probe_cc AS probe_cc, w.probe_asn AS probe_asn, any(w.probe_org) AS probe_org,
       w.issuer AS issuer, w.subject_cn AS subject_cn, w.failure AS failure,
       count() AS obs, uniqExact(w.sni) AS sites, uniqExact(w.ip) AS ips,
       countIf(c.measurement_uid != '' AND c.ctl_tls_ok = 1) AS ctrl_ok,
       countIf(c.measurement_uid != '' AND c.ctl_tls_ok = 0) AS ctrl_fail,
       uniqExactIf(w.sni, c.measurement_uid != '' AND c.ctl_tls_ok = 1) AS sites_ctrl_ok,
       arrayStringConcat(groupUniqArrayIf(50)(w.sni, c.measurement_uid != '' AND c.ctl_tls_ok = 1), ',') AS example_sites,
       arrayStringConcat(groupUniqArrayIf(10)(w.ip, c.measurement_uid != '' AND c.ctl_tls_ok = 1), ',') AS example_ips,
       anyIf(w.measurement_uid, c.measurement_uid != '' AND c.ctl_tls_ok = 1) AS sample_uid,
       toDate(min(w.t)) AS first, toDate(max(w.t)) AS last
FROM (
    SELECT measurement_uid, tls_server_name AS sni, ip, probe_cc, probe_asn, probe_as_org_name AS probe_org,
           ifNull(tls_end_entity_certificate_issuer_common_name, '') AS issuer,
           ifNull(tls_end_entity_certificate_subject_common_name, '') AS subject_cn,
           ifNull(tls_failure, '') AS failure, measurement_start_time AS t
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30 AND test_name = 'web_connectivity'
      AND tls_is_certificate_valid = 0 AND tls_end_entity_certificate_fingerprint IS NOT NULL
      AND tls_server_name IS NOT NULL AND ip IS NOT NULL
) AS w
LEFT JOIN (
    SELECT measurement_uid, ip, tls_server_name AS sni, max(tls_success) AS ctl_tls_ok
    FROM ooni.obs_web_ctrl
    WHERE tls_server_name IS NOT NULL AND tls_success IS NOT NULL
      AND measurement_uid IN (
          SELECT measurement_uid FROM ooni.obs_web
          WHERE measurement_start_time >= toDate(bucket_date) - 30 AND test_name = 'web_connectivity'
            AND tls_is_certificate_valid = 0 AND tls_end_entity_certificate_fingerprint IS NOT NULL)
    GROUP BY measurement_uid, ip, sni
) AS c ON w.measurement_uid = c.measurement_uid AND w.ip = c.ip AND w.sni = c.sni
GROUP BY probe_cc, probe_asn, issuer, subject_cn, failure
FORMAT TSVWithNames
