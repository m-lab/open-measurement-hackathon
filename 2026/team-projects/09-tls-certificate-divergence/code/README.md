# Code, queries and a recipe to rebuild the page

The scripts and queries behind the write-up, kept as they were used at the hackathon (12 October
2026), plus a recipe (`reproduce.sh`) that runs them in order against OONI's public data loaded with
[`../ooni-clickhouse-kit`](../ooni-clickhouse-kit/README.md). Nothing here has been reviewed; see the
write-up's caveats.

## Rebuild the page

You need Docker or Podman with compose, `curl`, `python3` and GNU `date`.

```sh
START_DATE=2026-11-20 END_DATE=2026-11-20 PROBE_CC=RU,ID,ES,IR,TR,KZ ./reproduce.sh
python3 -m http.server -d out 8000     # then open http://127.0.0.1:8000/site/
```

`START_DATE` and `END_DATE` are upload days, inclusive. `PROBE_CC` and `TEST_NAME` filter what the
kit loads; leave them empty for everything. The page on the day covered uploads from 2025-10-12 to
2026-10-11, all countries and all tests: at about 2 GB and 15 minutes of processing per global day
(see the kit's README), that is a server's job, not a laptop's. A few countries for a day or a week
give a small version of the same page. `SKIP_LOAD=1` reruns everything after the load.

Steps (each prints what it wrote):

1. **Load** the raw measurements into ClickHouse with the kit (`obs_web`, `obs_web_ctrl`, ...).
2. **Queries**: the three whole-period extracts and the per-month extracts from `sql_production/`
   (run against the kit with the period filled in), and the on-path and state-CA queries from `sql/`.
3. **Reference data**: CCADB's certificate records, Google's CT log list, ISO 3166 country codes, the
   Citizen Lab test lists.
4. **Analysis**, in the order it ran on the day: `classify_invalid.py`, `monthly.py`,
   `valid_chains.py`, `ct_check.py` (CCADB only, no CT lookups, as on the day), `sct_check.py`
   (fetches the sample measurements from api.ooni.io), then on-path: `onpath.py`,
   `session-log/onpath_samples.py`, `verify_onpath.py`, `onpath_section.py`, and the state CA:
   `session-log/untrusted_named_counts.py`, `session-log/state_ca.py`.
5. **Page**: `build_page_data.py` once to learn which sample measurements the page shows, then
   `session-log/certnames_kit.py`, `raw_names.py` and `build_certnames.py` for the "Issued for"
   column, and `build_page_data.py` again. The page is `out/site/index.html` with its data in
   `out/site/data/`.

## Where each file comes from

| Files | Origin |
|---|---|
| `*.py` in this folder | Verbatim: the scripts as saved in the working directory at the end of the day. |
| `sql_production/*.sql` | Verbatim: the extracts as run on OONI's production database through the hackathon notebook server. The recipe fills in `%(start)s` and `%(end)s` and runs them against the kit. |
| `sql/*.sql` | Verbatim: the same queries for a local oonipipeline build, and the on-path and state-CA queries, which only ran on the local build. |
| `session-log/*.py` | Steps that ran as inline Python on the day and were never saved as files, copied from the coding agent's session log. Each file's header gives the log time (UTC) and lists what was changed, mostly hard-coded paths. |
| `site/index.html` | Verbatim: the page as published at the end of the day (15:13 UTC). |
| `site/theme.css` | A stand-in for the hackathon room's shared stylesheet, which wasn't part of this project. |
| `reproduce.sh`, `recipe/` | Written afterwards, for the recipe. |

On the day, Aaron and the agent ran these steps by hand, in three working directories,
with production data for the main numbers and a local build (about 2026-05-12 to 2026-10-08) for the
on-path and state-CA sections. The recipe takes everything from one local load, so its numbers are
for the period and countries you load, not the page's.

Changes after the day, to make the scripts run on other data (each marked in the code with
"changed after the hackathon"):
- `sct_check.py`: a leaf certificate without a SAN extension crashed the check.
- `build_page_data.py`: the page's intro always said "between May and October 2026", the local
  build's period, whatever `PERIOD` said. The published page had this wrong too: its data covered
  October 2025 to October 2026.

What didn't carry over:
- The certificate names (`cert-names.json`) were first built by Fable (another participant's agent), then
  rebuilt by this project's agent from the local build plus production lookups through the notebook
  server. `session-log/certnames_kit.py` does the lookups in the local ClickHouse instead.
- `data/onpath-evidence.json` was added by Fable from hand-picked samples; no script for it survives.
  The page works without it (those drill-down rows have no evidence link).
- The on-path patterns in `session-log/onpath_samples.py`, the verdicts in `onpath_section.py` and
  the vendor list in `classify_invalid.py` were written by hand from what that year's data showed.
  On other data some patterns will find no samples.

## Credits

Written by Aaron Gibson (OONI) with Claude Opus 5.5 as the coding agent. The page also has
changes made at the hackathon, at Aaron's request, by two other participants' agents: Fable added
the "Issued for" column, `cert-names.json` and `onpath-evidence.json`, and another agent fixed the
dialog. The world map is modelled on the one on Fable's page: the same libraries, projection and
country shapes, with this project's own code.

## Data sources

- OONI web measurements: `obs_web` and `obs_web_ctrl`, built by ooni/data's oonipipeline from the
  public archive `s3://ooni-data-eu-fra`; measurements uploaded more than 30 days after they were
  made are left out. "Test runs" are distinct OONI report ids.
- Site categories: the Citizen Lab test lists.
- Certificates for the SCT and on-path checks: OONI raw measurements from https://api.ooni.io/.
- CT log keys: https://www.gstatic.com/ct/log_list/v3/all_logs_list.json (the day used v93.11).
- CA disclosures: CCADB's AllCertificateRecordsCSVFormatv4 (the day used the 2026-10-12 file).
- Map: Natural Earth country shapes from world-atlas 2.0.2 (`countries-110m.json`), drawn with d3
  7.9.0 and topojson-client 3.1.0; the page loads all three from CDNs.

The outputs hold aggregates only: no probe ids or probe IP addresses, no device serials, and an
issuer name is shown only when it was seen on at least 3 probe networks, so an organisation's own
CA isn't named.
