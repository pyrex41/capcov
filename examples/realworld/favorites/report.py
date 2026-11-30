"""Summarize a harness report: one line per case, details for mismatches."""

import json
import sys

report = json.load(open(sys.argv[1]))
evaluation = report["certificate"]["evaluation"]
requests = report["certificate"]["requests"]
results = evaluation["results"]
print("harness matches:", report["matches"], "cases:", len(results))
for index, (request, result) in enumerate(zip(requests, results)):
    ok = result["observed_matches"]
    args = request["args"]
    print(f"{index:2} {'match   ' if ok else 'MISMATCH'} {request['command']:10} "
          f"viewer={args['viewer'] or '-':4} slug={args['slug']:7} {json.dumps(request['outcome'])}")
    if not ok:
        print("   observed:", json.dumps(request.get("observed"))[:900])
        print("   admitted:", json.dumps(result["admissible"])[:900])
