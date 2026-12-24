import argparse
import json

from .scan import impact, scan

parser = argparse.ArgumentParser(description="Map local Python imports")
parser.add_argument("root")
parser.add_argument("--impact", metavar="MODULE")
args = parser.parse_args()
try:
    report = scan(args.root)
except NotADirectoryError:
    parser.error("Select a local directory")
if args.impact:
    if args.impact not in report["imports"]:
        parser.error("Unknown module. Check the imports map for valid names.")
    report["affected"] = impact(report["imports"], args.impact)
print(json.dumps(report, indent=2))
