"""Weekly revenue rollup for demo-analytics."""

import csv
from datetime import date


def weekly():
    totals = {}
    for row in csv.DictReader(open("events.csv", encoding="utf-8")):
        # BUG: the date column is named "day", not "date"
        d = date.fromisoformat(row["date"])
        iso = d.isocalendar()
        key = f"{iso[0]}-W{iso[1]:02d}"
        totals[key] = totals.get(key, 0) + int(row["amount"])
    return totals


if __name__ == "__main__":
    print(weekly())
