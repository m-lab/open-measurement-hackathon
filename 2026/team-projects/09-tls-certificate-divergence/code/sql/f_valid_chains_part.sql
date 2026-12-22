SELECT tls_server_name AS sni,
       ifNull(tls_end_entity_certificate_issuer_common_name, '') AS issuer,
       tls_certificate_chain_fingerprints[1] AS inter_fp,
       any(tls_certificate_chain_fingerprints[-1]) AS a_top_fp,
       count() AS obs,
       arrayStringConcat(arrayMap(x -> toString(x), groupUniqArray(50)(probe_asn)), ',') AS asn_set,
       arrayStringConcat(groupUniqArray(20)(probe_cc), ',') AS cc_set,
       arrayStringConcat(arrayMap(x -> toString(x), groupUniqArray(10)(ifNull(ip_asn, 0))), ',') AS ip_asn_set,
       any(ip_as_org_name) AS an_ip_org,
       any(tls_end_entity_certificate_fingerprint) AS a_leaf_fp,
       any(tls_certificate_chain_length) AS chain_len,
       toDate(min(measurement_start_time)) AS first, toDate(max(measurement_start_time)) AS last,
       any(measurement_uid) AS sample_uid
FROM ooni.obs_web
WHERE measurement_start_time >= toDate(bucket_date) - 30 AND _partition_id = {pid:String}
  AND tls_is_certificate_valid = 1 AND tls_server_name IS NOT NULL AND tls_end_entity_certificate_fingerprint IS NOT NULL
GROUP BY sni, issuer, inter_fp
FORMAT TSVWithNames
