"""Load seed/base_data.yaml idempotently.

Usage: uv run python -m app.scripts.seed [--shift-days N] [--file PATH]
A brand that already exists is skipped. Passwords are hashed at load time.
"""
import argparse
from datetime import datetime, timedelta
from pathlib import Path

import yaml
from sqlalchemy import text

from app.core.db import assert_safe_role, plain_session, session_scope
from app.core.security import hash_password

DEFAULT_FILE = Path(__file__).resolve().parents[2] / "seed" / "base_data.yaml"


def _dt(value: str | datetime, shift: timedelta) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return parsed + shift


def load_brand(brand: dict, shift: timedelta) -> None:
    with plain_session() as s:
        row = s.execute(
            text("INSERT INTO brands (name) VALUES (:n) ON CONFLICT (name) DO NOTHING RETURNING id"), {"n": brand["name"]}
        ).first()
        if row is None:
            print(f"[{brand['name']}] already seeded, skipped")
            return
        brand_id = row[0]
        user_ids: dict[str, int] = {}
        for u in brand["users"]:
            user_ids[u["login_id"]] = s.execute(
                text(
                    "INSERT INTO users (brand_id, login_id, email, name, password_hash) "
                    "VALUES (:b, :l, :e, :n, :p) RETURNING id"
                ),
                {"b": brand_id, "l": u["login_id"], "e": u["email"], "n": u["name"], "p": hash_password(u["password"])},
            ).scalar_one()

    groups: dict[str, dict[str, int]] = {}
    with session_scope(brand_id) as s:  # app.brand_id is set before any tenant insert
        event_ids: dict[str, int] = {}
        for e in brand["events"]:
            event_ids[e["key"]] = s.execute(
                text("INSERT INTO events (brand_id, title, event_date) VALUES (:b, :t, :d) RETURNING id"),
                {"b": brand_id, "t": e["title"], "d": _dt(e["event_date"], shift)},
            ).scalar_one()
            groups[e["key"]] = {"attended and reviewed": 0, "attended without a review": 0, "not attended": 0}

        participant_ids: dict[str, int] = {}
        for p in brand["participants"]:
            pid = s.execute(
                text("INSERT INTO participants (brand_id, name, email, notes) VALUES (:b, :n, :e, :t) RETURNING id"),
                {"b": brand_id, "n": p["name"], "e": p["email"], "t": p.get("notes")},
            ).scalar_one()
            participant_ids[p["key"]] = pid
            for ev_key, att in (p.get("attendance") or {}).items():
                s.execute(
                    text("INSERT INTO attendances (brand_id, participant_id, event_id, attended) VALUES (:b, :p, :e, :a)"),
                    {"b": brand_id, "p": pid, "e": event_ids[ev_key], "a": bool(att["attended"])},
                )
                if att.get("review_at"):
                    s.execute(
                        text("INSERT INTO reviews (brand_id, participant_id, event_id, reviewed_at) VALUES (:b, :p, :e, :r)"),
                        {"b": brand_id, "p": pid, "e": event_ids[ev_key], "r": _dt(att["review_at"], shift)},
                    )
                g = groups[ev_key]
                if not att["attended"]:
                    g["not attended"] += 1
                elif att.get("review_at"):
                    g["attended and reviewed"] += 1
                else:
                    g["attended without a review"] += 1

        for c in brand.get("campaigns", []):
            creator = user_ids[c["created_by"]]
            status = c.get("status", "draft")
            params = {"b": brand_id, "n": c["name"], "s": c["subject"], "m": c["message"], "st": status, "u": creator,
                      "rj_by": creator if status == "rejected" else None,
                      "rj_at": _dt(c["rejected_at"], shift) if status == "rejected" else None,
                      "ap_by": creator if status == "approved" else None,
                      "ap_at": _dt(c["approved_at"], shift) if status == "approved" else None}
            cid = s.execute(
                text(
                    "INSERT INTO campaigns (brand_id, name, subject, message, status, created_by, rejected_by, rejected_at, "
                    "approved_by, approved_at) VALUES (:b, :n, :s, :m, :st, :u, :rj_by, :rj_at, :ap_by, :ap_at) RETURNING id"
                ),
                params,
            ).scalar_one()
            for key in c.get("recipients", []):
                s.execute(
                    text("INSERT INTO campaign_recipients (brand_id, campaign_id, participant_id) VALUES (:b, :c, :p)"),
                    {"b": brand_id, "c": cid, "p": participant_ids[key]},
                )

    print(f"[{brand['name']}] seeded: {len(brand['participants'])} participants, brand_id={brand_id}")
    for e in brand["events"]:
        g = groups[e["key"]]
        shifted = _dt(e["event_date"], shift).strftime("%Y-%m-%d")
        print(f"    event '{e['title']}' ({shifted}): " + ", ".join(f"{k}={v}" for k, v in g.items()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shift-days", type=int, default=0, help="shift every date in the file by N days")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args()
    assert_safe_role()
    data = yaml.safe_load(args.file.read_text(encoding="utf-8"))
    for brand in data["brands"]:
        load_brand(brand, timedelta(days=args.shift_days))


if __name__ == "__main__":
    main()
