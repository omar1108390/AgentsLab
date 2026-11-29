"""Generate the demo datasets.

    python sample-data/generate.py

Produces (deterministic, seeded):
  transactions_clean.csv  - well-formed data, expected score >= 90 ("ready")
  transactions_dirty.csv  - same data with injected problems:
                            missing customer_id, duplicate rows, invalid dates,
                            non-numeric amounts and extreme outliers
  users.json              - nested JSON records (shaped like a typical public users API)
"""
from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROWS = 5000
SEED = 42

CURRENCIES = ["EUR", "USD", "GBP", "MAD"]
STATUSES = ["completed", "pending", "refunded", "failed"]
FIELDS = ["transaction_id", "customer_id", "amount", "currency", "transaction_date", "status"]


def clean_rows(rng: random.Random) -> list[dict]:
    start = datetime(2025, 1, 1)
    rows = []
    for i in range(ROWS):
        ts = start + timedelta(seconds=rng.randint(0, 365 * 24 * 3600))
        rows.append(
            {
                "transaction_id": 100000 + i,
                "customer_id": rng.randint(1, 800),
                # log-normal amounts look like real payments (many small, few large)
                "amount": f"{min(rng.lognormvariate(3.5, 0.6), 2000):.2f}",
                "currency": rng.choices(CURRENCIES, weights=[50, 30, 15, 5])[0],
                "transaction_date": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "status": rng.choices(STATUSES, weights=[80, 10, 6, 4])[0],
            }
        )
    return rows


def make_dirty(rows: list[dict], rng: random.Random) -> list[dict]:
    rows = [dict(r) for r in rows]
    n = len(rows)
    # 1. missing customer_id (~12%)
    for i in rng.sample(range(n), int(n * 0.12)):
        rows[i]["customer_id"] = ""
    # 2. invalid dates
    bad_dates = ["2025-13-45 10:00:00", "not a date", "31/02/2025", "2025-02-30", "??"]
    for i in rng.sample(range(n), 200):
        rows[i]["transaction_date"] = rng.choice(bad_dates)
    # 3. missing dates
    for i in rng.sample(range(n), 120):
        rows[i]["transaction_date"] = ""
    # 4. non-numeric amounts
    for i in rng.sample(range(n), 60):
        rows[i]["amount"] = rng.choice(["N/A ", "twelve", "12,50", "-"])
    # 5. extreme outliers
    for i in rng.sample(range(n), 7):
        rows[i]["amount"] = f"{rng.uniform(250000, 900000):.2f}"
    # 6. inconsistent category spelling
    for i in rng.sample(range(n), 250):
        rows[i]["currency"] = rows[i]["currency"].lower()
    # 7. exact duplicate rows (~12%)
    dups = [dict(rows[i]) for i in rng.sample(range(n), int(n * 0.12))]
    rows.extend(dups)
    rng.shuffle(rows)
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def users(rng: random.Random) -> list[dict]:
    first = ["Amina", "Leo", "Sara", "Yanis", "Ines", "Noah", "Lina", "Adam", "Maya", "Omar"]
    last = ["Benali", "Martin", "Haddad", "Dubois", "El Idrissi", "Moreau", "Rossi", "Lopez"]
    cities = ["Casablanca", "Paris", "Lyon", "Rabat", "Marseille", "Tangier"]
    out = []
    for i in range(1, 51):
        fn, ln = rng.choice(first), rng.choice(last)
        email = f"{fn}.{ln}{i}@example.com".lower().replace(" ", "")
        if i in (7, 23):
            email = email.replace("@", "_at_")  # invalid emails
        out.append(
            {
                "id": i,
                "name": f"{fn} {ln}",
                "username": f"{fn.lower()}{i}",
                "email": email,
                "address": {
                    "street": f"{rng.randint(1, 200)} Rue {rng.choice(last)}",
                    "city": rng.choice(cities),
                    "zipcode": f"{rng.randint(10000, 99999)}",
                    "geo": {"lat": f"{rng.uniform(30, 50):.4f}", "lng": f"{rng.uniform(-10, 8):.4f}"},
                },
                "phone": None if i % 11 == 0 else f"+33 6 {rng.randint(10, 99)} {rng.randint(10, 99)} {rng.randint(10, 99)} {rng.randint(10, 99)}",
                "signup_date": (datetime(2023, 1, 1) + timedelta(days=rng.randint(0, 900))).strftime("%Y-%m-%d"),
                "is_active": rng.random() > 0.2,
            }
        )
    return out


def main() -> None:
    rng = random.Random(SEED)
    clean = clean_rows(rng)
    write_csv(OUT / "transactions_clean.csv", clean)
    write_csv(OUT / "transactions_dirty.csv", make_dirty(clean, rng))
    (OUT / "users.json").write_text(json.dumps(users(rng), indent=2), encoding="utf-8")
    print("Wrote transactions_clean.csv, transactions_dirty.csv, users.json to", OUT)


if __name__ == "__main__":
    main()
