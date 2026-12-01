WITH
inv AS (
    SELECT tls_server_name AS sni, ip, probe_cc, probe_asn, any(probe_as_org_name) AS probe_org,
           tls_end_entity_certificate_fingerprint AS leaf_fp,
           any(ifNull(tls_end_entity_certificate_issuer_common_name, '')) AS issuer,
           any(ifNull(tls_end_entity_certificate_subject_common_name, '')) AS subject_cn,
           any(ifNull(tls_failure, '')) AS failure,
           max(tls_end_entity_certificate_issuer = tls_end_entity_certificate_subject) AS self_signed,
           any(ifNull(ip_asn, 0)) AS ip_asn, any(ifNull(ip_as_org_name, '')) AS ip_org,
           count() AS inv_obs, uniq(probe_id) AS inv_probes,
           quantile(0.5)(tls_handshake_time) AS inv_hs_ms,
           toDate(min(measurement_start_time)) AS first, toDate(max(measurement_start_time)) AS last,
           any(measurement_uid) AS sample_uid
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30
      AND tls_is_certificate_valid = 0 AND tls_end_entity_certificate_fingerprint IS NOT NULL
      AND tls_server_name IS NOT NULL AND ip IS NOT NULL
    GROUP BY sni, ip, probe_cc, probe_asn, leaf_fp
),
valid_ip AS (
    SELECT tls_server_name AS sni, ip, count() AS v_obs, uniq(probe_asn) AS v_asns, uniq(probe_cc) AS v_ccs,
           toDate(min(measurement_start_time)) AS v_first, toDate(max(measurement_start_time)) AS v_last
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30
      AND tls_is_certificate_valid = 1 AND (tls_server_name, ip) IN (SELECT sni, ip FROM inv)
    GROUP BY sni, ip
),
valid_same_net AS (
    SELECT tls_server_name AS sni, ip, probe_asn, count() AS vn_obs, quantile(0.5)(tls_handshake_time) AS vn_hs_ms
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30
      AND tls_is_certificate_valid = 1 AND (tls_server_name, ip, probe_asn) IN (SELECT sni, ip, probe_asn FROM inv)
    GROUP BY sni, ip, probe_asn
)
SELECT inv.*, ifNull(valid_ip.v_obs, 0) AS v_obs, ifNull(valid_ip.v_asns, 0) AS v_asns, ifNull(valid_ip.v_ccs, 0) AS v_ccs,
       valid_ip.v_first AS v_first, valid_ip.v_last AS v_last,
       ifNull(valid_same_net.vn_obs, 0) AS vn_obs, valid_same_net.vn_hs_ms AS vn_hs_ms
FROM inv
LEFT JOIN valid_ip ON inv.sni = valid_ip.sni AND inv.ip = valid_ip.ip
LEFT JOIN valid_same_net ON inv.sni = valid_same_net.sni AND inv.ip = valid_same_net.ip AND inv.probe_asn = valid_same_net.probe_asn
FORMAT TSVWithNames
