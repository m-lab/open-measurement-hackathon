# Hold your bots

## Team

- Adrian Kunz, University of Kassel
- Lukas Kawollek, University of Kassel
- Paul Mertens, University of Kassel

**Contact:** a.kunz@uni-kassel.de

## TL;DR

<!-- 2-3 sentences: what you set out to do and what you found or built. -->

## Problem

<!-- What question or problem did you work on, and why does it matter? -->

On October 11, Ukraine carried out a strike against a Yandex data centre near Moscow, forcing the company to temporarily suspend operations at the affected location. 
Around the same time, several sources reported a decline in pro-Russian activity on social media.

This incident raised the question of how automated traffic, particularly bot traffic, responds to service disruptions. 
We therefore aimed to characterize the behavior of bot traffic following an outage and use the resulting patterns to identify other potential outages in network traffic data.

## What we did

Using Cloudflare Radar, we examined the Autonomous Systems (ASes) affected by the reported outage. 
Our analysis identified two Yandex ASes that were directly impacted. 
According to Cloudflare Radar, both ASes generate a substantial volume of bot traffic.

Based on the observed traffic patterns, we sought to identify characteristic indicators of bot traffic behavior during and after an outage. 
We subsequently used these indicators to search the Cloudflare Radar dataset for other outages exhibiting similar traffic patterns.

<!-- Your approach / methodology: data collected, analysis steps, what you built. -->

## Outcomes

The attack is clearly reflected in the Cloudflare Radar traffic data, demonstrating that the impact of the incident is observable at the network level.

![yandex_as](yandex_as.png)

However, characterizing outages based on bot traffic behavior proved to be challenging. 
Nevertheless, our analysis revealed several recurring observations:

* Variable recovery patterns: Bot traffic exhibits heterogeneous recovery behavior following an outage.
* Immediate resumption: Once an outage ends, bot traffic often resumes almost immediately.
* Slower long-term recovery: Despite this immediate resumption, bot traffic appears to recover more slowly than human-generated traffic in the long term.

## Datasets and tools used

<!-- List each dataset / platform / tool, e.g. M-Lab (NDT7), M-Lab (monthly stats), IYP, OONI, Cloudflare Radar, IODA, RIPE Atlas, ... -->

- Cloudflare Radar

## Project idea

The topic was an idea of our own.

## Status and next steps

<!-- What works, what is unfinished, do you plan to continue, and are you open to collaborators? -->
Given the poor results of our preliminary analyses, we do not plan to continue working on this topic.

## Links

- Code: https://github.com/ds-ukassel/imc-26-hackathon
- Presentation: [slides](slides.pdf)
