#!/bin/bash
# Rebuild the "Whose certificate?" page from OONI's public data, the way it was built on 2026-10-12:
#   1. load OONI's raw measurements into a local ClickHouse with ../ooni-clickhouse-kit
#   2. run the day's queries against it (sql_production/ and sql/)
#   3. fetch the reference data (CCADB, the CT log list, ISO country codes, Citizen Lab test lists)
#   4. run the day's analysis scripts, in the order they ran
#   5. assemble the page in $OUT/site
#
# usage: START_DATE=2026-10-01 END_DATE=2026-10-01 PROBE_CC=RU,ID ./reproduce.sh
#        then: python3 -m http.server -d out 8000   and open http://127.0.0.1:8000/site/
#
# START_DATE and END_DATE are upload days, inclusive; the page used 2025-10-12 to 2026-10-11, all
# countries and tests, which is far more than a laptop holds (see the kit's README for sizes).
# PROBE_CC and TEST_NAME are the kit's filters (empty: everything). Other knobs: OUT (default ./out),
# COMPOSE (default "docker compose"; "podman compose" works too), SKIP_LOAD=1 to reuse loaded data.
# Python runs in the kit's loader image, which has everything the scripts import.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
KIT=$(cd "$HERE/../ooni-clickhouse-kit" && pwd)
OUT=$(mkdir -p "${OUT:-$HERE/out}" && cd "${OUT:-$HERE/out}" && pwd)
COMPOSE=${COMPOSE:-docker compose}
: "${START_DATE:?set START_DATE (oldest upload day, YYYY-MM-DD)}" "${END_DATE:?set END_DATE (newest upload day)}"
P=$OUT/prodwork M=$OUT/monthly W=$OUT/work R=$OUT/refs RAW=$OUT/raw SITE=$OUT/site
mkdir -p "$P" "$M" "$W" "$R" "$RAW" "$SITE/data"
step() { printf '\n== %s\n' "$*"; }

# the kit's settings (.env), with this run's dates and filters on top
[ -f "$KIT/.env" ] || cp "$KIT/.env.example" "$KIT/.env"
run_env=(START_DATE="$START_DATE" END_DATE="$END_DATE" PROBE_CC="${PROBE_CC:-}" TEST_NAME="${TEST_NAME:-}")
set -a; . "$KIT/.env"; set +a
export "${run_env[@]}"
CH="http://127.0.0.1:${CH_HTTP_PORT:-8123}/?database=ooni&readonly=1&max_execution_time=1800&max_threads=4"
compose() { (cd "$KIT" && $COMPOSE "$@"); }

# python3 -I <script> <args>, in the loader image, with the code at /code and the outputs at /out
py() {
    compose run --rm --no-deps -T -v "$HERE:/code:ro" -v "$OUT:/out" \
        -e CCADB_CSV=/out/refs/ccadb.csv -e CH_URL=http://clickhouse:8123 -e CH_USER="${CH_USER:-ooni}" \
        -e CH_PASSWORD="${CH_PASSWORD:-ooni}" "${pyenv[@]}" --entrypoint python loader -I "$@"
}
pyenv=()

# one query to TSV: production's %(start)s and %(end)s become this run's dates, as on the day
sql() {  # FILE OUT [START END]
    local q; q=$(cat "$1")
    if [ $# -ge 4 ]; then q=${q//%(start)s/\'$3\'}; q=${q//%(end)s/\'$4\'}; fi
    grep -q 'FORMAT TSVWithNames' <<<"$q" || q+=$'\nFORMAT TSVWithNames'
    curl -fsS -u "${CH_USER:-ooni}:${CH_PASSWORD:-ooni}" "$CH" --data-binary "$q" -o "$2"
    echo "  $(basename "$1") -> $(basename "$2"): $(($(wc -l <"$2") - 1)) rows"
}

step "1. load ${START_DATE}..${END_DATE} ${PROBE_CC:-all countries} ${TEST_NAME:-all tests} with the kit"
compose up -d --wait clickhouse
[ -n "${SKIP_LOAD:-}" ] || compose up --build --exit-code-from loader loader

step "2. queries"
END_EXCL=$(date -u -d "$END_DATE + 1 day" +%F)
# the 12-month extracts of the day (sql_production), over the whole loaded range
for x in a_baseline b_hosting c_invalid; do sql "$HERE/sql_production/$x.sql" "$P/$x.tsv" "$START_DATE" "$END_EXCL"; done
# session log 2026-10-12 11:05:22: production had no d_pairs extract; the classifier got a header-only file
printf 'sni\tprobe_asn\tvalid_obs\tinvalid_obs\tvalid_probes\n' > "$P/d_pairs.tsv"
# one query per month, as on production: valid chains, invalid groups and totals
m=$(date -u -d "$START_DATE" +%Y-%m-01)
while [[ "$m" < "$END_EXCL" ]]; do
    next=$(date -u -d "$m + 1 month" +%F); s=$m e=$next
    [[ "$s" < "$START_DATE" ]] && s=$START_DATE
    [[ "$e" > "$END_EXCL" ]] && e=$END_EXCL
    sql "$HERE/sql_production/f_valid_chains_part.sql" "$P/f_${m:0:7}.tsv" "$s" "$e"
    for x in k_invalid_month t_totals_month; do
        sql "$HERE/sql_production/$x.sql" "$M/${x}_${m:0:7}.tsv" "$s" "$e" && gzip -f "$M/${x}_${m:0:7}.tsv"
    done
    m=$next
done
# the on-path and state-CA steps ran on the local build on the day (sql/), over everything loaded; they import
# classify_invalid.py, which reads the local a-d extracts from the same directory (as in the day's rerun_all.sh)
for x in a_baseline b_hosting c_invalid d_pairs g_onpath h_ctrl_sites h_ctrl_site_samples i_ru_state_ca j_untrusted_named; do
    sql "$HERE/sql/$x.sql" "$W/$x.tsv"
done

step "3. reference data"
dl() { [ -s "$2" ] || curl -fsSL -A "ooni-imc-hackathon-reproduce/1" -o "$2" "$1"; echo "  $(basename "$2"): $(wc -c <"$2") bytes"; }
dl "https://ccadb.my.salesforce-sites.com/ccadb/AllCertificateRecordsCSVFormatv4" "$R/ccadb.csv"
dl "https://www.gstatic.com/ct/log_list/v3/all_logs_list.json" "$R/all_logs_list.json"
dl "https://raw.githubusercontent.com/lukes/ISO-3166-Countries-with-Regional-Codes/master/all/all.json" "$R/iso.json"
dl "https://codeload.github.com/citizenlab/test-lists/tar.gz/refs/heads/master" "$R/test-lists.tar.gz"
mkdir -p "$R/test-lists" && tar -xzf "$R/test-lists.tar.gz" -C "$R/test-lists" --strip-components=1
python3 -I "$HERE/recipe/citizenlab_tsv.py" "$R/test-lists" "$R/citizenlab.tsv.gz"

step "4a. invalid certificates, monthly view, valid chains (the day's production steps)"
py /code/classify_invalid.py /out/prodwork | tail -1
py /code/monthly.py /out/prodwork /code /out/monthly /out/prodwork/monthly.json | tail -1
py /code/valid_chains.py /out/prodwork | head -3
py /code/ct_check.py /out/prodwork /out/refs/ccadb.csv 0 | tail -1
py /code/sct_check.py /out/prodwork/valid_chain_candidates.json /out/refs/all_logs_list.json /out/raw /out/prodwork/sct_results.json 400 | tail -1

step "4b. on-path interception and the state CA (the day's local steps)"
py /code/onpath.py /out/work /code | tail -2
py /code/session-log/onpath_samples.py /out/work
py /code/verify_onpath.py /out/work/onpath_samples.json /out/raw /out/work/onpath_verified.json | tail -3
pyenv=(-e H_CTRL=h_ctrl_sites.tsv)
py /code/onpath_section.py /out/work /code /out/work/onpath_verified.json /out/work/onpath_section.json | grep -E '^[0-9]+ certificate' || true
pyenv=()
py /code/session-log/untrusted_named_counts.py /out/work /code | head -2
py /code/session-log/state_ca.py /out/work "${START_DATE} to ${END_DATE} (local build)"

step "5. the page"
PERIOD="$START_DATE and $END_DATE"
SOURCE_HTML="OONI web measurements: the observation table <code>obs_web</code>, built with <a href=\"https://github.com/ooni/data\">ooni/data</a>&#39;s pipeline from <code>s3://ooni-data-eu-fra</code> in a local ClickHouse (ooni-clickhouse-kit); uploads ${START_DATE} to ${END_DATE}, ${PROBE_CC:-all countries}. Site categories: Citizen Lab test lists. Browser trust and CA owners: CCADB."
page() {
    pyenv=(-e PERIOD="$PERIOD" -e COUNT_LABEL="Test runs" -e ISO_JSON=/out/refs/iso.json -e CATEGORIES_TSV=/out/refs/citizenlab.tsv.gz
           -e ONPATH_JSON=/out/work/onpath_section.json -e STATE_CA_JSON=/out/work/state_ca.json -e MONTHLY_JSON=/out/prodwork/monthly.json
           -e SOURCE_HTML="$SOURCE_HTML" "$@")
    py /code/build_page_data.py /out/prodwork /out/prodwork/sct_results.json /out/refs/ccadb.csv /out/refs/all_logs_list.json /out/site/data/tls_divergence.json | tail -1
    pyenv=()
}
page   # first pass, to know which sample measurements the page shows
py /code/session-log/certnames_kit.py /out/site/data/details.json /out/work
py /code/raw_names.py /out/work/raw_names_todo.json /out/raw /out/work/raw_names.json | tail -1
py /code/build_certnames.py /out/work/certnames_new_raw.json /out/work/raw_names.json /out/work/dn_all.json /out/site/data/cert-names.json
page -e CERTNAMES_JSON=/out/site/data/cert-names.json
cp "$HERE/site/index.html" "$SITE/index.html"
cp "$HERE/site/theme.css" "$OUT/theme.css"   # the page links ../theme.css
echo
echo "done: python3 -m http.server -d '$OUT' 8000, then open http://127.0.0.1:8000/site/"
