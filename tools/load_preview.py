import argparse
import http.client
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

parser = argparse.ArgumentParser()
parser.add_argument("--base", default="http://127.0.0.1:3001")
parser.add_argument("--site", default="generic-demo")
parser.add_argument("--item", default="sample-item")
parser.add_argument("--rounds", type=int, default=3)
args = parser.parse_args()
url = urlsplit(args.base)
if url.scheme != "http" or url.hostname not in {"localhost","127.0.0.1"}:
    parser.error("Test target must be the local preview")

def run(test):
    kind, resource, body = test
    start = time.perf_counter()
    conn = http.client.HTTPConnection(url.hostname,url.port,timeout=10)
    try:
        conn.request("POST" if body else "GET",resource,body,headers={
            "Origin":args.base,"Content-Type":"application/x-www-form-urlencoded",
        } if body else {})
        response = conn.getresponse()
        response.read()
        expected = 303 if body else 200
        return kind,(time.perf_counter()-start)*1000,response.status==expected,str(response.status)
    except (OSError,http.client.HTTPException) as error:
        return kind,(time.perf_counter()-start)*1000,False,type(error).__name__
    finally:
        conn.close()

results = []
start = time.perf_counter()
with ThreadPoolExecutor(125) as workers:
    for _ in range(args.rounds):
        payload = urlencode({"key":uuid4().hex,"company":"Load fixture","email":"load@example.invalid",
                             "item":args.item,"consent":"yes"})
        batch = [("portal",f"/preview/{args.site}/en/catalog",None)]*100
        batch += [("admin",f"/admin/{args.site}/overview",None)]*20
        batch += [("rfq",f"/preview/{args.site}/en/rfq",payload)]*5
        results.extend(workers.map(run,batch))
output = {"requests":len(results),"seconds":round(time.perf_counter()-start,3)}
for kind in ("portal","admin","rfq"):
    group = [x for x in results if x[0]==kind]
    ordered = sorted(x[1] for x in group)
    output[kind] = {"p95_ms":round(ordered[math.ceil(.95*len(ordered))-1],2),
                    "p99_ms":round(ordered[math.ceil(.99*len(ordered))-1],2),
                    "errors":[x[3] for x in group if not x[2]], "n":len(group)}
print(json.dumps(output,indent=2))
