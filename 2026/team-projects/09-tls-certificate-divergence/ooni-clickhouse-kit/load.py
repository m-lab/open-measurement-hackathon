"""Load OONI web measurements from the public S3 archive into ClickHouse with oonipipeline.

Runs as the loader container's entrypoint. Settings come from the environment (see .env.example):

  START_DATE, END_DATE   upload days to load, inclusive (YYYY-MM-DD); loaded newest first
  PROBE_CC, TEST_NAME    optional comma-separated filters; empty means everything
  STEPS                  "observations,analysis" (default), or just one of them
  ANALYSIS_SLICE_HOURS   analysis runs in slices of this many hours (default 2): one global
                         day of analysis needs more than 30 GiB in a single query
  CLICKHOUSE_URL         read by oonipipeline itself, and used here to clean up failed days
  MAX_WORKERS            read by oonipipeline itself

Each day is marked done in /state/done only when it succeeds, and rows left by a failed
attempt are deleted before the retry, so an interrupted day never looks loaded.
Create /state/STOP to stop after the current day.
"""

import logging
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

STATE = Path("/state")
# obs_web last: obs_web_ctrl has no probe_cc or test_name, so a filtered cleanup finds its
# rows through obs_web's measurement_uids
OBS_TABLES = ["obs_web_ctrl", "obs_http_middlebox", "obs_web"]

log = logging.getLogger("load")


def pipeline_main(args):
    """Run `oonipipeline <args>` in this process (the package declares no console script).

    The end-of-run OPTIMIZE TABLE ... PARTITION is patched out: loading day by day, it would
    rewrite the whole month's partition after every day.
    """
    import oonipipeline.cli.commands as commands

    commands.optimize_tables = lambda params: None
    sys.argv = ["oonipipeline", *args]
    commands.cli()


def pipeline(*args):
    """Run one oonipipeline step in a fresh process, so its memory is returned when it ends."""
    filters = []
    if os.environ.get("PROBE_CC"):
        filters += ["--probe-cc", os.environ["PROBE_CC"]]
    if os.environ.get("TEST_NAME"):
        filters += ["--test-name", os.environ["TEST_NAME"]]
    cmd = [sys.executable, __file__, "pipeline", *args]
    if args[0] == "run":
        cmd += filters
    return subprocess.run(cmd).returncode == 0


def clickhouse():
    from clickhouse_driver import Client

    return Client.from_url(os.environ["CLICKHOUSE_URL"])


def scope_filter(table="obs_web"):
    """SQL fragment and parameters restricting a DELETE to the countries and tests being loaded,
    so that reloading one country or test never deletes rows loaded for others."""
    def csv_env(name, upper=False):
        values = [v.strip() for v in os.environ.get(name, "").split(",") if v.strip()]
        return tuple(v.upper() if upper else v for v in values)

    ccs, tests = csv_env("PROBE_CC", upper=True), csv_env("TEST_NAME")
    conds = (["probe_cc IN %(ccs)s"] if ccs else []) + (["test_name IN %(tests)s"] if tests else [])
    if not conds:
        return "", {}
    params = {"ccs": ccs, "tests": tests}
    if table == "obs_web_ctrl":
        return (f"AND measurement_uid IN (SELECT measurement_uid FROM obs_web "
                f"WHERE bucket_date = %(day)s AND {' AND '.join(conds)})", params)
    return "AND " + " AND ".join(conds), params


def load_observations(day, marker):
    db = clickhouse()
    for table in OBS_TABLES:
        where, params = scope_filter(table)
        db.execute(f"DELETE FROM {table} WHERE bucket_date = %(day)s {where}", {"day": str(day), **params})
    started = datetime.now()
    if not pipeline("run", "--start-at", str(day), "--end-at", str(day + timedelta(days=1)), "--only-observations"):
        return False
    where, params = scope_filter()
    rows = db.execute(f"SELECT count() FROM obs_web WHERE bucket_date = %(day)s {where}", {"day": str(day), **params})[0][0]
    log.info("observations %s: %d obs_web rows in %s", day, rows, datetime.now() - started)
    marker.touch()
    return True


def load_analysis(day, marker, slice_hours):
    db, (where, params) = clickhouse(), scope_filter("analysis_web_measurement")
    start = datetime(day.year, day.month, day.day)
    db.execute(
        f"DELETE FROM analysis_web_measurement WHERE measurement_start_time >= %(start)s "
        f"AND measurement_start_time < %(end)s {where}",
        {"start": start, "end": start + timedelta(days=1), **params},
    )
    started = datetime.now()
    for hour in range(0, 24, slice_hours):
        frm = start + timedelta(hours=hour)
        to = frm + timedelta(hours=slice_hours)
        if not pipeline("run", "--start-at", frm.isoformat(), "--end-at", to.isoformat(), "--only-analysis"):
            log.error("analysis slice %s failed", frm)
            return False
    log.info("analysis %s done in %s", day, datetime.now() - started)
    marker.touch()
    return True


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    first = date.fromisoformat(os.environ["START_DATE"])
    last = date.fromisoformat(os.environ["END_DATE"])
    steps = {s.strip() for s in os.environ.get("STEPS", "observations,analysis").split(",")}
    slice_hours = int(os.environ.get("ANALYSIS_SLICE_HOURS", "2"))
    scope = f'{os.environ.get("PROBE_CC") or "all"}_{os.environ.get("TEST_NAME") or "all"}'.replace(",", "-")
    done = STATE / "done"
    done.mkdir(parents=True, exist_ok=True)

    log.info("creating tables if missing")
    if not pipeline("checkdb", "--create-tables", "--no-print-create"):
        sys.exit("checkdb failed")

    day = last
    while day >= first:
        if (STATE / "STOP").exists():
            log.info("STOP file found, stopping before %s", day)
            break
        obs_marker = done / f"obs_{scope}_{day}"
        if "observations" in steps and not obs_marker.exists():
            log.info("observations %s (%s)", day, scope)
            if not load_observations(day, obs_marker):
                sys.exit(f"observations failed for {day}")
        analysis_marker = done / f"analysis_{scope}_{day}"
        if "analysis" in steps and not analysis_marker.exists():
            log.info("analysis %s in %dh slices", day, slice_hours)
            if not load_analysis(day, analysis_marker, slice_hours):
                sys.exit(f"analysis failed for {day}")
        day -= timedelta(days=1)
    log.info("finished")


if __name__ == "__main__":
    if sys.argv[1:2] == ["pipeline"]:
        pipeline_main(sys.argv[2:])
    else:
        main()
