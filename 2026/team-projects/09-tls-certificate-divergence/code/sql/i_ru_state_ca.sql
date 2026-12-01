WITH rt AS (
    SELECT measurement_uid, tls_server_name AS sni, ip, probe_cc, probe_asn, test_name, tls_failure,
           tls_end_entity_certificate_issuer_common_name AS issuer, tls_end_entity_certificate_subject_common_name AS subject,
           tls_end_entity_certificate_san_list AS san
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL
      AND tls_server_name IS NOT NULL
      AND (tls_end_entity_certificate_issuer ILIKE '%Russian Trusted%' OR tls_end_entity_certificate_issuer ILIKE '%Минцифр%'
           OR tls_end_entity_certificate_issuer ILIKE '%Ministry of Digital Development%')
),
ctl AS (
    SELECT measurement_uid, ip, tls_server_name AS sni, max(tls_success) AS ok
    FROM ooni.obs_web_ctrl
    WHERE tls_server_name IS NOT NULL AND tls_success IS NOT NULL AND measurement_uid IN (SELECT measurement_uid FROM rt)
    GROUP BY measurement_uid, ip, sni
),
other AS (
    SELECT tls_server_name AS sni, count() AS valid_obs, uniq(probe_asn) AS valid_nets,
           arrayStringConcat(groupUniqArray(4)(ifNull(tls_end_entity_certificate_issuer_common_name, '')), ' | ') AS valid_issuers,
           countIf(probe_cc = 'RU') AS valid_obs_ru
    FROM ooni.obs_web
    WHERE measurement_start_time >= toDate(bucket_date) - 30 AND tls_is_certificate_valid = 1 AND tls_server_name IN (SELECT sni FROM rt)
    GROUP BY sni
)
SELECT rt.sni AS sni, any(rt.issuer) AS issuer, any(rt.subject) AS subject,
       max(has(rt.san, rt.sni) OR rt.subject = rt.sni) AS names_site,
       arrayStringConcat(groupUniqArray(3)(ifNull(rt.tls_failure, '')), ',') AS failures,
       count() AS rt_obs, uniq(rt.probe_asn) AS rt_nets, arrayStringConcat(groupUniqArray(8)(rt.probe_cc), ',') AS rt_ccs,
       countIf(rt.probe_cc != 'RU') AS rt_obs_outside_ru,
       countIf(ctl.measurement_uid != '' AND ctl.ok = 1) AS ctrl_ok, countIf(ctl.measurement_uid != '' AND ctl.ok = 0) AS ctrl_fail,
       anyIf(rt.measurement_uid, ctl.measurement_uid != '' AND ctl.ok = 1) AS sample_ctrl_ok, any(rt.measurement_uid) AS sample,
       any(other.valid_obs) AS valid_obs, any(other.valid_nets) AS valid_nets, any(other.valid_obs_ru) AS valid_obs_ru,
       any(other.valid_issuers) AS valid_issuers
FROM rt
LEFT JOIN ctl ON rt.measurement_uid = ctl.measurement_uid AND rt.ip = ctl.ip AND rt.sni = ctl.sni
LEFT JOIN other ON rt.sni = other.sni
GROUP BY sni
ORDER BY ctrl_ok DESC, rt_obs DESC
FORMAT TSVWithNames
