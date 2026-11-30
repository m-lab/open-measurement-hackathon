# Integrate M-Lab Monthly Stats to IYP

## Team

- Malte Tashiro, IIJ Research Laboratory

**Contact:** Malte Tashiro - malte@iij.ad.jp

## TL;DR

We wanted to integrate the [M-Lab Monthly Stats
dataset](https://www.measurementlab.net/data/stats/) into IYP, since there is no
throughput-related data in the graph yet. Integration worked without problems
and we show some useful example queries below.

## Problem

The [Internet Yellow Pages (IYP)](https://iyp.iijlab.net/) is a knowledge graph
that combines over 80 Internet-related datasets.
Using a shared ontology for all these datasets simplifies analysis and enables
queries spanning multiple domains.
Although IYP already covers various domains, throughput-related data, like speed
tests, are still missing.
So far we refrained from integrating M-Lab data due to its scale: IYP is built
weekly and processing of the raw test results is daunting.
In addition, we prefer to integrate vetted datasets over running pre-processing
on our own.
The M-Lab Monthly Stats dataset is thus an ideal addition to the graph.

## What we did

We spent the main part of the hackathon writing a
[crawler](https://github.com/InternetHealthReport/internet-yellow-pages/tree/main/iyp/crawlers/mlab)
that fetches the data, transforms it to a suitable format, and adds it to the
graph.

To integrate new data into IYP we need to think of a model that fits or extends
the existing ontology.
The M-Lab stats data comes in various combinations of geographical and
topological aggregation.
The coarsest geographical unit is per-country, the most detailed
per-subdivision, and both can be combined with the source autonomous system (AS)
of the client.
Since we do not yet have a good model of cities in IYP, we decided to only
integrate the `country` and `country + asn` aggregations for now.

### Country aggregation

The per-country model is pretty straightforward: Connect existing `Country`
nodes to an `Estimate` node with a `SPEED_TEST` relationship.
Like with most datasets, the actual data is modeled as relationship properties.
Even though the download and upload statistics are available from separate
files, we decided to merge them to simplify the graph.
Thus, the per-country model is the following:

```cypher
(:Country)-[:SPEED_TEST]->(:Estimate {name: 'M-Lab Stats All Country'})
```

![Per-country aggregation model](country-model.svg)

The `SPEED_TEST` relationship contains the distributions as `download_*`,
`upload_*`, `loss_*`, and `latency_*` properties.

### Country + AS aggregation

The second aggregation separates measurements from a country additionally by the
AS of the client.
The modeling here was a bit trickier, because we need to connect two nodes with
the result.
The graph contains an `AS` node type, so a simple model would be:

```cypher
(:AS)-[:SPEED_TEST]->(:Country)
```

However, this model is ambiguous since it could easily be interpreted as “Speed
test from an AS to [servers in] a country”.
Instead, we decided to use the following model:

```cypher
(:AS)-[:SPEED_TEST]->(:Estimate {name: 'M-Lab Stats JP'})-[:COUNTRY]->(:Country)
```

![Country + AS aggregation model](country-asn-model.svg)

The `Estimate` node simplifies access to all results originating from a country.
For convenience, we also added a `country_code` property on the `SPEED_TEST`
relationship so that querying for the `Country` node is not strictly necessary.
The remaining properties of the `SPEED_TEST` relationship are the same as for
the per-country model above.

## Outcomes

The main outcome is the integration of the M-Lab stats data, which can now be
used in the context of all other datasets available in IYP.
Below we show two simple examples for potential use cases.

### Median download speed against population coverage

Link the M-Lab stats data with the [APNIC AS
Population](https://stats.labs.apnic.net/aspop) dataset to check how
much population the ASes with the highest median download speed serve.
Also get the AS name from [RIPE NCC](https://ftp.ripe.net/ripe/asnames/) data.

#### Cypher

```cypher
// Use Japan as an example, could also query for all countries.
WITH 'JP' AS cc
// Get median download speeds and number of samples for speed tests from ASes in Japan with more than 100 samples.
MATCH (a:AS)-[st:SPEED_TEST]->(:Estimate)
WHERE st.download_sample_count > 100
AND st.country_code = cc
WITH a, cc, st.download_p50 AS median_dl_mbps, st.download_sample_count AS dl_samples
// Get the population share that this AS covers in Japan.
MATCH (a)-[p:POPULATION]->(c:Country)
WHERE c.country_code = cc
// If available, also get the AS name from RIPE NCC.
OPTIONAL MATCH (a)-[:NAME {reference_name: 'ripe.as_names'}]->(n:Name)
RETURN a.asn AS asn, n.name AS as_name, p.rank AS pop_rank, p.percent AS pop_percent, p.samples AS pop_samples, median_dl_mbps, dl_samples
ORDER BY median_dl_mbps DESC
// Only top 5.
LIMIT 5
```

#### Result

```
╒═════╤════════════════════════════════════════════╤════════╤════════════════════╤═══════════╤══════════════════╤══════════╕
│asn  │as_name                                     │pop_rank│pop_percent         │pop_samples│median_dl_mbps    │dl_samples│
╞═════╪════════════════════════════════════════════╪════════╪════════════════════╪═══════════╪══════════════════╪══════════╡
│23775│"Tamatele-NET - Tamashima TV Inc."          │168     │0.012438200806417143│34047      │248.24299668623482│320.0     │
├─────┼────────────────────────────────────────────┼────────┼────────────────────┼───────────┼──────────────────┼──────────┤
│18274│"UCATV - Utsunomiya Cable TV Corporation"   │102     │0.03850154148642473 │105390     │220.28890920542938│731.0     │
├─────┼────────────────────────────────────────────┼────────┼────────────────────┼───────────┼──────────────────┼──────────┤
│24289│"KBN - Kagawa T.V Broadcast Network Co,.Ltd"│140     │0.01848578139059282 │50601      │212.93264069685748│171.0     │
├─────┼────────────────────────────────────────────┼────────┼────────────────────┼───────────┼──────────────────┼──────────┤
│23630│"CAC-NET - CAC Inc."                        │138     │0.01941407076261109 │53142      │201.03454293073963│238.0     │
├─────┼────────────────────────────────────────────┼────────┼────────────────────┼───────────┼──────────────────┼──────────┤
│18278│"CC9N - Cable TV Corporation"               │39      │0.14456910531682213 │395728     │197.36381858435965│1588.0    │
└─────┴────────────────────────────────────────────┴────────┴────────────────────┴───────────┴──────────────────┴──────────┘
```

With `ORDER BY pop_rank ASC` we can see where the largest ASes end up.

```
╒═════╤════════════════════════════════╤════════╤══════════════════╤═══════════╤══════════════════╤══════════╕
│asn  │as_name                         │pop_rank│pop_percent       │pop_samples│median_dl_mbps    │dl_samples│
╞═════╪════════════════════════════════╪════════╪══════════════════╪═══════════╪══════════════════╪══════════╡
│2516 │"KDDI - KDDI CORPORATION"       │1       │20.04598046318023 │54871722   │76.3755047477791  │539144.0  │
├─────┼────────────────────────────────┼────────┼──────────────────┼───────────┼──────────────────┼──────────┤
│17676│"GIGAINFRA - SoftBank Corp."    │2       │17.698563507815933│48446154   │62.6074630138244  │327369.0  │
├─────┼────────────────────────────────┼────────┼──────────────────┼───────────┼──────────────────┼──────────┤
│4713 │"OCN - NTT DOCOMO BUSINESS,Inc."│3       │11.053373168308983│30256321   │79.25206809576797 │420129.0  │
├─────┼────────────────────────────────┼────────┼──────────────────┼───────────┼──────────────────┼──────────┤
│9605 │"docomo - NTT DOCOMO, INC."     │4       │6.4299769882142686│17600731   │38.85105317741301 │204117.0  │
├─────┼────────────────────────────────┼────────┼──────────────────┼───────────┼──────────────────┼──────────┤
│9824 │"JTCL-JP-AS - JCOM Co., Ltd."   │5       │4.761906745094515 │13034734   │121.67551512257072│91695.0   │
└─────┴────────────────────────────────┴────────┴──────────────────┴───────────┴──────────────────┴──────────┘
```

### Where do we need more samples?

We can look for eyeball ASes that serve a large share of a country's population,
but which have few samples, so we know where do advertise M-Lab more :)

#### Cypher

```cypher
// Get measurements with less than 100 samples.
MATCH (a:AS)-[st:SPEED_TEST]->(:Estimate)
WHERE st.download_sample_count < 100
// Only consider ASes categorized as Eyeball by bgp.tools.
MATCH (a)-[:CATEGORIZED {reference_org: 'bgp.tools'}]->(:Tag {label: 'Eyeball'})
WITH a, st.download_sample_count AS dl_samples
// Check if the AS is in the top 3 of population coverage.
MATCH (a)-[p:POPULATION]->(c:Country)
WHERE p.rank <= 3
// If available, also get the AS name from RIPE NCC.
OPTIONAL MATCH (a)-[:NAME {reference_name: 'ripe.as_names'}]->(n:Name)
RETURN DISTINCT c.name AS country, a.asn AS asn, n.name AS as_name, p.rank as pop_rank, p.percent AS pop_percent
ORDER BY country, pop_rank
```

#### Result

```
╒════════════════╤══════╤══════════════════════════════════════════════════════════════╤════════╤══════════════════╕
│country         │asn   │as_name                                                       │pop_rank│pop_percent       │
╞════════════════╪══════╪══════════════════════════════════════════════════════════════╪════════╪══════════════════╡
│"Afghanistan"   │55330 │"GCN-DCN-AS - AFGHANTELECOM GOVERNMENT COMMUNICATION NETWORK" │1       │26.725262291076987│
├────────────────┼──────┼──────────────────────────────────────────────────────────────┼────────┼──────────────────┤
│"Afghanistan"   │131284│"ETISALATAFG-AS-AP - Etisalat Afghan"                         │2       │12.815100094646729│
├────────────────┼──────┼──────────────────────────────────────────────────────────────┼────────┼──────────────────┤
│"Afghanistan"   │38742 │"AWCC-AS-AP - Afghan Wireless Communication Company"          │3       │11.384162298176891│
├────────────────┼──────┼──────────────────────────────────────────────────────────────┼────────┼──────────────────┤
│"Albania"       │206262│"Telkos TelKos L.L.C"                                         │1       │11.521655733854631│
├────────────────┼──────┼──────────────────────────────────────────────────────────────┼────────┼──────────────────┤
│"American Samoa"│14593 │"SPACEX-STARLINK - Space Exploration Technologies Corporation"│3       │4.134142429426861 │
├────────────────┼──────┼──────────────────────────────────────────────────────────────┼────────┼──────────────────┤
│...             │      │                                                              │        │                  │
└────────────────┴──────┴──────────────────────────────────────────────────────────────┴────────┴──────────────────┘
```

## Datasets and tools used

- M-Lab stats
- IYP
- APNIC AS Population estimate
- RIPE NCC AS names
- bgp.tools AS tags

## Project idea

Based on the M-Lab / IIJ idea "Integrate M-Lab’s monthly stats dataset to
Internet Yellow Pages".

## Status and next steps

Although the integration is done, we have not yet used it for any analysis or
visualization, apart from the examples above.
We plan to play a bit more with it in the future.

## Links

- [IYP
  Crawler](https://github.com/InternetHealthReport/internet-yellow-pages/tree/main/iyp/crawlers/mlab)
- [IYP Tutorial](https://tutorial.iyp.ihr.live/) (if you want to learn how to
  use IYP)
