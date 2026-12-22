# How good is Starlink today? Its latency is decided on the ground

## Team

- Yuyang Qin, ETH Zürich
- Zuyao Xu, Nankai University

**Contact:** Yuyang Qin (yuyqin@student.ethz.ch)

## TL;DR

We split Starlink speed-test latency into the satellite part (home to Starlink's point of presence, PoP) and the terrestrial part (PoP to server). In Europe the satellite part costs about 19 ms almost everywhere; country differences come from where traffic leaves Starlink and from server selection that ignores the PoP.

## Problem

Starlink traffic enters the internet at a PoP, often in another country, but server and CDN selection assumes it enters at the client's IP location. How much of Starlink's latency is the satellite link, and how much is this mismatch?

## What we did

- **Global view:** Cloudflare Radar latency for Starlink (AS14593) vs. all other networks in its 100 largest countries.
- **Europe:** for 72,853 traced Starlink NDT tests in 10 countries, took T as the RTT from the M-Lab server to Starlink's last router (the PoP) and access as A = MinRTT − T. PoPs from Starlink's published IP-to-PoP list.
- Estimated latency with the best server for each test's PoP.

## Outcomes

- Starlink is slower than local networks in 62 of 100 countries, but faster wherever local median latency exceeds 116.4 ms.
- A is 18–20 ms in nine of ten European countries (Norway: 30.5 ms). T is about 0 ms where the PoP is in-country (Spain, Great Britain, Italy, Poland), 26 ms for Norway and 42 ms for Greece.
- In six countries, 94–100% of Starlink tests used a server that was wrong for their PoP. A PoP-aware choice brings eight countries to about 19–20 ms; Greece drops from 60.5 to 19.5 ms.
- For CDNs and measurement platforms: map Starlink clients by PoP, not by geolocation.

![Median Starlink latency per country, observed and with a server chosen for the PoP](starlink-pop-optimal.png)

## Datasets and tools used

- M-Lab NDT7 (`ndt.ndt7`) and server-side traceroutes (`ndt_raw.scamper1`), BigQuery, September 2026
- Cloudflare Radar API (latency and speed tests)
- Starlink geofeed and PoP list history ([clarkzjw/starlink-geoip-data](https://github.com/clarkzjw/starlink-geoip-data))
- CAIDA RouteViews prefix2as, OurAirports, GeoNames

## Project idea

Our own idea: use existing open datasets to see how Starlink works today.

## Status and next steps

Analysis covers one month (five traceroute days). Caveats: the fixed-line baseline uses a provisional list of fixed-only ISPs; host-managed M-Lab servers (no traceroutes) are excluded. Next: more months and regions beyond Europe.

## Links

- Code: not released
- Presentation: [research note (PDF)](starlink-latency-research-note.pdf), also as an [interactive version](https://claude.ai/artifact/NvJsawVJQrk7HW4YQoFPm6)
