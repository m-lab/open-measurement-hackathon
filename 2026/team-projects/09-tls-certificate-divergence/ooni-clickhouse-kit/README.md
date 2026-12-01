# OONI data in a local ClickHouse

Load OONI's web measurements from the public raw archive (`s3://ooni-data-eu-fra`, anonymous
read) into your own ClickHouse, using OONI's own pipeline
([ooni/data](https://github.com/ooni/data) `oonipipeline`). You get the same tables as OONI's
production database: `obs_web`, `obs_web_ctrl`, `obs_http_middlebox` and
`analysis_web_measurement` ([schema docs](https://docs.ooni.org/data/oonidata-analysis-db/)).

Works with Podman or Docker.

```sh
cp .env.example .env          # pick days, countries, tests and memory caps
podman compose up -d clickhouse
podman compose up loader      # streams from S3, runs observations then analysis, exits
```

(`docker compose ...` works the same.) Then query on `http://127.0.0.1:8123` (user and password
from `.env`, database `ooni`):

```sh
curl -u ooni:ooni 'http://127.0.0.1:8123/?database=ooni' --data-binary \
  "SELECT probe_cc, count() FROM obs_web GROUP BY probe_cc ORDER BY 2 DESC LIMIT 10"
```

## What the loader does

`load.py` is the loader container's entrypoint. For each upload day, newest first:

1. **Observations** (`oonipipeline run --only-observations`), straight from S3; no download step.
2. **Analysis** (`--only-analysis`) in `ANALYSIS_SLICE_HOURS` slices, after the observations
   exist. One global day of analysis wants more than 30 GiB in a single query, so slices
   keep it within the memory caps.

A day is marked done in the `loader-state` volume only when it succeeds. Rows from a failed
attempt are deleted before the retry, limited to the countries and tests being loaded, so a
rerun never duplicates rows and never deletes another scope's data. Rerunning
`podman compose up loader` picks up where it stopped. To stop after the current day:
`podman compose exec loader touch /state/STOP`.

The end-of-run `OPTIMIZE TABLE ... PARTITION` is patched out: loading day by day, it would
rewrite the whole month's partition every day. Tables are ReplacingMergeTree, so copies from
reprocessing can coexist until a merge.

## Sizing (measured on a 16-core, 30 GB host)

- One global day: ~15M `obs_web` rows, ~2 GB on disk for all tables, ~15 minutes of
  observations. Start with one or two countries (`PROBE_CC`) and one day.
- The pipeline is CPU-bound (~24 MB/s of raw data on 14 workers), and each worker needs about
  1 GB: keep `MAX_WORKERS` below `LOADER_MEM_LIMIT` in GB.
- Iceland, web_connectivity, one day: ~10k `obs_web` rows, 1.5 minutes of observations,
  20 seconds of analysis.

## Memory: set the caps before loading

An uncapped ClickHouse takes 90% of RAM by default. Next to a busy pipeline, that can wake
the kernel's OOM killer, which may take your whole desktop session with it. This setup
has three layers, all configured in `.env`:

- ClickHouse's own server ceiling (`CH_MAX_SERVER_MEMORY_BYTES`) and per-query ceiling
  (`CH_MAX_QUERY_MEMORY_BYTES`): a query that needs more fails instead of growing.
- Container limits (`CH_MEM_LIMIT`, `LOADER_MEM_LIMIT`).
- Analysis in time slices.

Rootless Podman enforces container memory limits only when the memory cgroup controller is
delegated to your user (`cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/cgroup.controllers`
should list `memory`).

## Podman notes

`podman compose` hands the file to a compose provider: `podman-compose` if installed,
otherwise the `docker-compose` plugin, which talks to Podman's API socket. For the latter,
start the socket first: `systemctl --user start podman.socket`. If the build complains about
BuildKit or Bake, set `COMPOSE_BAKE=false`.

## Versions

- ClickHouse 24.8.6.70, production's version.
- ooni/data at `OONI_DATA_REF` (default: main on 2026-10-02). Only `oonipipeline` is
  installed: its package bundles `oonidata`, and installing both separately conflicts on
  `cryptography`.
