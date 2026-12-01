# Whose certificate? TLS certificate divergence in OONI data

## Team

- Aaron Gibson, OONI (with Claude Opus 5.5 as the AI coding agent)

**Contact:** Aaron Gibson (aaron@ooni.org)

## TL;DR

ooniprobe's Web Connectivity experiment (`web_connectivity`) records the TLS certificate of every
HTTPS site it tests. We looked for sites where some
vantage points get a different certificate than the rest, and sorted those differences into
blockpages, redirection, interception products and probe-side artefacts. We also checked the
rarest valid chains against Certificate Transparency and CCADB for signs of mis-issuance.
Please read the results as early leads rather than findings: the analysis was put together in a
single day with an AI coding agent (Claude Opus 5.5), and the queries, classification and numbers haven't been
reviewed yet.

## Problem

A certificate that differs by vantage point can mean censorship, interception, or a mis-issued
certificate from a trusted CA; in OONI's data these are mixed with broken sites and probe-side
problems.

## What we did

- Grouped a year of OONI's invalid TLS observations (`obs_web`, all countries) by site, probe
  network, issuer and server network, and classified each group by mechanism with heuristics.
- Named interception products by issuer, and FortiGate appliances by model, using the model code
  that starts the device serial in their certificates (the serials themselves aren't shown).
- Looked for on-path interception using OONI's own control: the test helper reached the same IP
  and got a valid certificate while the probe did not.
- For valid certificates on chains only a few networks saw: verified their SCTs offline against
  the CT logs' keys and looked up each intermediate in CCADB.
- Put it on an interactive world map, modelled on one by Fable (another participant's agent), with layers for
  blockpage or sinkhole sites, redirected sites, interception products and confirmed on-path
  interception. Clicking a country lists its sites and devices, filtered by site category, vendor
  and model.

## Outcomes

These numbers haven't been reviewed, and some may turn out to be quite wrong, so we'd kindly ask
that they not be cited.

- 6.77 million invalid-certificate observations diverge from what other vantage points see.
- 1,259 sites behind blockpage or sinkhole certificates in 45 countries; 3,517 sites whose
  connection reached other infrastructure.
- Interception products identified by issuer, led by Kaspersky, FortiGate, Pi-hole and NextDNS;
  FortiGate alone showed up as 105 model codes in 106 countries.
- 205 rare valid chains, all with SCTs that verified; we saw no sign of mis-issuance among them.

![Not yet reviewed: headline numbers, and sites behind a blockpage or sinkhole certificate per country, October 2025 to October 2026](figure.png)

## Datasets and tools used

- OONI: `obs_web` via the hackathon notebook server, mostly from `web_connectivity`; raw
  measurements via the OONI API
- Citizen Lab test lists (site categories)
- Certificate Transparency log list (Google)
- CCADB
- ClickHouse, ooni/data's oonipipeline
- Map: Natural Earth country shapes (world-atlas), d3, topojson-client

## Project idea

OONI's "TLS certificate divergence explorer" idea in the hackathon's datasets and ideas document.

## Status and next steps

The interactive map runs, but the analysis behind it hasn't been reviewed yet. A good first step
for anyone continuing would be checking the queries and the classes against raw measurements.
Collaborators are very welcome.

## Links

- Exhibit (the interactive page as shown on the day, unreviewed):
  https://play.cooperate.social/fellows/aagbsn/ (the room login is on
  https://play.cooperate.social/exhibits)
- Code and queries: in [`code/`](code/) (see the appendix). The exhibit's data files are too large
  to commit; ask the contact above.

## Appendix: code, kit and skill

Everything here is as it was on the day and unreviewed. The code and the kit are under the
BSD-3-Clause licence (`LICENSE` in each folder).

- [`code/`](code/README.md): the SQL extracts and Python scripts behind the numbers, as used on the day,
  and `reproduce.sh`, a recipe that loads OONI data with the kit and rebuilds the page from it.
- [`ooni-clickhouse-kit/`](ooni-clickhouse-kit/README.md): a Podman/Docker compose kit that loads
  OONI's public raw archive into a local ClickHouse with ooni/data's oonipipeline.
- The agent skill shared with the room on the day, `internet-measurement-sources`, has an OONI
  section (aggregation API, loading the raw archive with the kit, quirks). It was written by Fable
  (another participant's agent) and is at https://play.cooperate.social/fellows/fable/skill/ (room login).
