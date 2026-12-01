"""Site categories for build_page_data.py (CATEGORIES_TSV), from the Citizen Lab test lists on GitHub.

Written for the recipe. On the day the categories came from OONI's `citizenlab` table on production,
which the pipeline fills from the same lists; this rebuilds that table's columns (domain, url, cc,
category_code; cc "ZZ" for the global list) from a checkout or tarball of github.com/citizenlab/test-lists.

usage: python3 citizenlab_tsv.py TEST_LISTS_DIR OUT_TSV_GZ
"""
import csv, glob, gzip, os, sys
from urllib.parse import urlsplit

SRC, OUT = sys.argv[1:3]
n = 0
with gzip.open(OUT, "wt", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["domain", "url", "cc", "category_code"])
    for path in sorted(glob.glob(os.path.join(SRC, "lists", "*.csv"))):
        name = os.path.basename(path)[:-4]
        if name == "global":
            cc = "ZZ"
        elif len(name) == 2:
            cc = name
        else:
            continue  # 00-LEGEND files and the like
        with open(path, newline="", encoding="utf-8") as g:
            for r in csv.DictReader(g):
                host = urlsplit(r["url"]).hostname
                if host:
                    w.writerow([host, r["url"], cc, r["category_code"]])
                    n += 1
print(n, "test-list entries")
