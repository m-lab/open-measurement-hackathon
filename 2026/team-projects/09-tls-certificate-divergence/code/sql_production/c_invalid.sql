SELECT tls_server_name AS sni, probe_cc, probe_asn, any(probe_as_org_name) AS probe_org,
       ifNull(tls_end_entity_certificate_issuer_common_name, '') AS issuer,
       ifNull(tls_end_entity_certificate_subject_common_name, '') AS subject_cn,
       ifNull(tls_failure, '') AS failure,
       ifNull(ip_asn, 0) AS ip_asn, ifNull(any(ip_as_org_name), '') AS ip_org, ifNull(any(ip_as_cc), '') AS ip_cc,
       max(ifNull(ip_is_bogon, 0)) AS bogon,
       max(tls_end_entity_certificate_issuer = tls_end_entity_certificate_subject) AS self_signed,
       count() AS obs, uniq(report_id) AS probes, uniq(measurement_uid) AS msmts,
       toDate(min(measurement_start_time)) AS first, toDate(max(measurement_start_time)) AS last,
       any(measurement_uid) AS sample_uid,
       arrayStringConcat(groupUniqArray(3)(tls_end_entity_certificate_fingerprint), ' ') AS fps,
       arrayStringConcat(topK(3)(concat(software_name, ' ', software_version)), '|') AS sw,
       arrayStringConcat(groupUniqArray(6)(test_name), ',') AS tests
FROM obs_web
WHERE bucket_date >= %(start)s AND bucket_date < %(end)s AND measurement_start_time >= toDate(substring(bucket_date, 1, 10)) - 30 AND tls_end_entity_certificate_fingerprint IS NOT NULL AND tls_server_name IS NOT NULL AND tls_is_certificate_valid = 0
GROUP BY sni, probe_cc, probe_asn, issuer, subject_cn, failure, ip_asn
