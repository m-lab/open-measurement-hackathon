WITH w AS (
    SELECT measurement_uid, tls_server_name AS sni, ip, probe_cc, probe_asn,
           ifNull(tls_end_entity_certificate_issuer, '') AS issuer_full
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_failure = 'ssl_unknown_authority'
      AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL
      AND (has(tls_end_entity_certificate_san_list, tls_server_name)
           OR arrayExists(s -> startsWith(s, '*.') AND endsWith(tls_server_name, substring(s, 2)), tls_end_entity_certificate_san_list)
           OR tls_end_entity_certificate_subject_common_name = tls_server_name)
),
ctl AS (
    SELECT measurement_uid, ip, tls_server_name AS sni, max(tls_success) AS ok
    FROM ooni.obs_web_ctrl
    WHERE tls_server_name IS NOT NULL AND tls_success IS NOT NULL AND measurement_uid IN (SELECT measurement_uid FROM w)
    GROUP BY measurement_uid, ip, sni
)
SELECT w.issuer_full AS issuer_full, count() AS obs, uniq(w.sni) AS sites, uniq(w.probe_asn) AS nets,
       arrayStringConcat(topK(10)(w.probe_cc), ',') AS top_ccs, uniq(w.probe_cc) AS ccs,
       countIf(ctl.measurement_uid != '' AND ctl.ok = 1) AS ctrl_ok, countIf(ctl.measurement_uid != '' AND ctl.ok = 0) AS ctrl_fail,
       arrayStringConcat(groupUniqArray(6)(w.sni), ',') AS example_sites,
       anyIf(w.measurement_uid, ctl.measurement_uid != '' AND ctl.ok = 1) AS sample
FROM w LEFT JOIN ctl ON w.measurement_uid = ctl.measurement_uid AND w.ip = ctl.ip AND w.sni = ctl.sni
GROUP BY issuer_full
ORDER BY nets DESC
FORMAT TSVWithNames
