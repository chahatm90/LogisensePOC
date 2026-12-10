"""Temperature simulator (POC data source - diagram step 3).

Stands in for the data loggers / IoT devices on each truck. It reads the list
of shipments from the backend (including ones you created in the app) and sends
readings for each. Shipments named with --hot drift above 8 C (customs-hold
scenario); all others stay in range.

Usage:  python simulator.py                          (SHP-1042 goes out of range)
        python simulator.py --hot SHP-1050 SHP-1043  (choose which shipments go out of range)
        python simulator.py --delay 0.2              (faster)
        python simulator.py --base-url https://<your-app>.azurewebsites.net
"""
import argparse
import random
import time
from datetime import datetime, timedelta, timezone

import requests

# One reading every 15 simulated minutes (about 6 hours of transit)
EXCURSION_PROFILE = [5.0, 5.2, 5.1, 5.4, 5.3, 5.6, 6.1, 6.8, 7.6, 8.4, 9.1, 9.8, 9.6, 9.2, 8.6, 7.9, 6.9, 6.0,
                     5.4, 5.1, 5.0, 4.9, 5.0, 5.1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between readings")
    parser.add_argument("--hot", nargs="*", default=["SHP-1042"], help="shipments that go out of range")
    args = parser.parse_args()

    shipments = [s["id"] for s in requests.get(f"{args.base_url}/api/shipments", timeout=10).json()]
    hot = {h.upper() for h in args.hot}
    start = datetime.now(timezone.utc) - timedelta(minutes=15 * len(EXCURSION_PROFILE))
    print(f"Sending {len(EXCURSION_PROFILE)} readings for {len(shipments)} shipments to {args.base_url} "
          f"(out of range: {', '.join(sorted(hot)) or 'none'})")

    for step, hot_temp in enumerate(EXCURSION_PROFILE):
        at = (start + timedelta(minutes=15 * step)).isoformat()
        for sid in shipments:
            temp = hot_temp if sid in hot else round(random.uniform(3.8, 6.2), 1)
            r = requests.post(f"{args.base_url}/api/readings",
                              json={"shipment_id": sid, "temperature": temp, "recorded_at": at}, timeout=10)
            r.raise_for_status()
            out = r.json()
            flag = f"  -> INCIDENT {out['incident_id']}" if out["incident_id"] else ""
            print(f"{at[:16]}  {sid}  {temp:5.1f} C{flag}")
        time.sleep(args.delay)
    print("Done.")


if __name__ == "__main__":
    main()
