# Who holds QUIC back?

## Team

- Marcel Kempf, Technical University of Munich (TUM)
- Lion Steger, Technical University of Munich (TUM)

**Contact:** Marcel Kempf (GitHub: [@MPK1](https://github.com/MPK1), LinkedIn: [@marcelkempf](https://www.linkedin.com/in/marcelkempf))

## TL;DR

Every major browser supports HTTP/3 and Cloudflare enables it by default, yet only about one in five requests to Cloudflare uses it. We built a live dashboard on Cloudflare Radar data that breaks this gap down by party: bots, browsers, operating systems, networks and countries. Bots alone send about half of all non-HTTP/3 requests.

## Problem

QUIC deployment on the server side is well studied, but on the client side it is less clear who keeps HTTP/3 from growing. Is it old browsers, specific platforms, networks that block UDP, or automated traffic?

## What we did

Radar filters HTTP versions by bot class, device, OS, country and AS, but not by browser. We therefore derive per-group HTTP/3 rates with Bayes' rule from two composition summaries (all requests vs. HTTP/3 requests). Each group also gets a *headroom*: how many percentage points overall HTTP/3 would gain if the group matched a benchmark. All analysis runs in the browser on live data, behind a small caching Pages Function that proxies the Radar API.

## Outcomes

![The parties holding QUIC back, last 28 days (2–30 Nov 2026)](dashboard.png)

*Source: Cloudflare Radar (CC BY-NC 4.0), 2–30 November 2026.*

- 21 % of all requests use HTTP/3, compared with 33 % of human and 2 % of bot requests. Bots send 39 % of requests and 48 % of all non-HTTP/3 requests.
- Samsung Internet uses HTTP/3 for 2.5 % of its requests; Chrome on Android uses it for 61 %.
- Requests with an identified browser use HTTP/3 46 % of the time. Desktop Chrome (36 %) is the largest single browser gap; Chrome on phones reaches 58 %. Apple's networking stack is at about 37 %.
- Enterprise security proxies and relays (e.g. Netskope, Zscaler) use HTTP/3 for only 1–6 % of requests, and Iran for 0.3 %.
- The gap is closing slowly: human HTTP/3 share rose from about 28 % in early 2023 to about 33 % now.

## Datasets and tools used

- Cloudflare Radar API (`http/summary/*`, `http/top/*`, `http/timeseries_groups/http_version`)
- Cloudflare Pages and Pages Functions; plain JavaScript and SVG charts with no dependencies
- Python and Jupyter for the initial exploration
- Claude Opus 5.5 (Anthropic) in Claude Code for most of the coding and documentation

## Project idea

Started from Cloudflare Radar Project 1, *Aggregate and visualize metrics across platforms*.

## Status and next steps

The dashboard works and is deployed on Cloudflare Pages. We also thought about combining Radar's client-side view with our longitudinal server-side QUIC scans ([Kempf et al., IMC '26](https://doi.org/10.1145/3777912.3839803)) in the future.

## Links

- Code: https://github.com/MPK1/quic-radar-dashboard
- Live Dashboard: https://quic-radar-dashboard.pages.dev
