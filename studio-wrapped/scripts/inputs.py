"""Read the operator's local-time Mindbody exports and reconcile signed-in visits."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from itertools import chain
from pathlib import Path
from zoneinfo import ZoneInfo


def clean(value):
    return " ".join(str(value).split()) if value is not None else ""


def norm(value):
    return clean(value).casefold()


def date_value(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = clean(value)
    if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
        return date(1899, 12, 30) + timedelta(days=int(float(s)))
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Unrecognized report date {s!r}")


def local_clock(value, zone):
    if isinstance(value, datetime):
        stamp = value.astimezone(zone) if value.tzinfo else value
        return stamp.strftime("%H:%M")
    if isinstance(value, time):
        return value.strftime("%H:%M")
    s = clean(value)
    if not s:
        return ""
    if re.fullmatch(r"(?:0|0?\.\d+)", s):
        h, m = divmod(round(float(s) * 1440) % 1440, 60)
        return f"{h:02d}:{m:02d}"
    if "T" in s or re.match(r"^\d{4}-\d{2}-\d{2} ", s):
        return local_clock(datetime.fromisoformat(s.replace("Z", "+00:00")), zone)
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I:%M:%S %p"):
        try:
            return datetime.strptime(s.upper(), fmt).strftime("%H:%M")
        except ValueError:
            pass
    raise ValueError(f"Unrecognized class start {s!r}")


def clock_text(clock):
    h, m = map(int, clock.split(":"))
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def read_profile(path):
    p = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    for field in ("studio_number", "studio_name", "timezone", "from", "through"):
        if not clean(p.get(field)):
            raise ValueError(f"Fill in {field} in the studio profile.")
    p["studio_number"] = clean(p["studio_number"]).lstrip("#").strip()
    if not p["studio_number"].isdigit():
        raise ValueError("The studio number must contain digits.")
    p["zone"] = ZoneInfo(p["timezone"])
    p["begin"], p["end"] = date_value(p["from"]), date_value(p["through"])
    if p["begin"] > p["end"] or p["begin"].year != p["end"].year:
        raise ValueError("Choose a date range within one reporting year.")
    p["aliases"] = {norm(a):clean(b) for a,b in p.get("coach_aliases", {}).items()}
    p["exclude"] = set(map(clean,p.get("recognition_exclusions", [])))
    p["labels"] = {norm(s) for s in [p["studio_name"], *p.get("visit_location_labels", [])] if clean(s)}
    return p


def rows_with_header(rows, required):
    for idx, row in enumerate(rows):
        headers = [norm(x) for x in row]
        if required.issubset(headers):
            for values in rows:
                yield dict(zip(headers, values))
            return
        if idx >= 29:
            break
    raise ValueError("Missing report headers: " + ", ".join(sorted(required)))


def report_rows(path, required):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield from rows_with_header(iter(csv.reader(f)), required)
        return
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Supply a CSV or XLSX export.")
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            rows = iter(sheet.values)
            for _, row in zip(range(30), rows):
                if required.issubset(norm(x) for x in row):
                    yield from rows_with_header(chain([row],rows), required)
                    return
        raise ValueError("Missing report headers: " + ", ".join(sorted(required)))
    finally:
        book.close()


def number_in_location(value):
    match = re.search(r"(?:#\s*|^)(\d+)\s*$", clean(value))
    return int(match[1]) if match else None


def same_studio(value, profile):
    number = number_in_location(value)
    if number is not None:
        return number == int(profile["studio_number"])
    return norm(value) in profile["labels"]


def member_names(name):
    if "," in name:
        last, first = (clean(s) for s in name.split(",", 1))
    else:
        first, sep, last = name.rpartition(" ")
        if not sep:
            first, last = name, ""
    return first, (f"{first} {last[:1]}." if last else first)


@dataclass(frozen=True)
class Visit:
    client: str
    name: str
    day: date
    start: str
    kind: str
    coach: str
    entries: int = 1


def in_window(row, p):
    if not clean(row.get("client id")) or not clean(row.get("date")):
        return None
    day = date_value(row["date"])
    return day if p["begin"] <= day <= p["end"] else None


def attendance(schedule_path, attendance_path, p):
    required = {"date","time","client id","visit type","visit location","late cancel","no-show"}
    receipts, outbound, inbound = Counter(), set(), 0
    for r in report_rows(attendance_path, required):
        day = in_window(r, p)
        if day is None or any(norm(r[k]) in {"yes","true","1","y"} for k in ("late cancel","no-show")):
            continue
        client, start, kind = clean(r["client id"]),local_clock(r["time"],p["zone"]),norm(r["visit type"])
        if not start:
            raise ValueError("Attendance has a class without a start time.")
        if kind == "cross region visit" and not same_studio(r["visit location"],p):
            outbound.add((client,day,start))
            continue
        if not same_studio(r["visit location"],p):
            raise ValueError("Attendance contains an unrecognized visit location. Check the studio number or supply the exact local visit_location_labels.")
        key = client,day,start,kind
        receipts[key]+=1
        if norm(r.get("cross-regional visit")) in {"yes","true","1","y"}:
            inbound+=1
    visits = {}
    roster_counts = Counter()
    required = {"date","start time","client id","client","staff","description","status"}
    for r in report_rows(schedule_path,required):
        if norm(r["status"]) != "signed in":
            continue
        day = in_window(r,p)
        if day is None:
            continue
        client, name, kind = clean(r["client id"]),clean(r["client"]),clean(r["description"])
        start = local_clock(r["start time"],p["zone"])
        key = client,day,start,norm(kind)
        if key not in receipts and (client,day,start) in outbound:
            continue
        if not name or not start:
            raise ValueError("A signed-in class is missing its member label or start time.")
        coach = clean(r["staff"])
        visit = Visit(client,name,day,start,kind,p["aliases"].get(norm(coach),coach))
        if key in visits and visits[key] != visit:
            raise ValueError("Conflicting roster rows for one member and class. Review both source rows.")
        visits[key] = visit
        roster_counts[key]+=1
    left, right = roster_counts-receipts, receipts-roster_counts
    if left or right:
        raise ValueError(f"Attendance reconciliation failed: {len(left)} roster-only and {len(right)} attendance-only local sessions. Check studio, range and filters.")
    if not visits:
        raise ValueError("No reconciled signed-in local visits in this period.")
    unique=[replace(visit,entries=roster_counts[key]) for key,visit in visits.items()]
    repeats=sum(v.entries-1 for v in unique)
    if repeats:print(f"Matched duplicate ledger entries: {repeats}. Studio check-ins include them; individual class counts count each member session once.")
    return sorted(unique,key=lambda v:(v.day,v.start,v.kind,v.client)), outbound, inbound


def roster_data(visits, p, calendar):
    return {"studio_number":p["studio_number"],"timezone":p["timezone"],"rows":[
        {"date":v.day.isoformat(),"start_time_local":v.start,"class_format":v.kind,
         "member":member_names(v.name)[1],"mbo_client_id":v.client}
        for v in visits if v.day.isoformat() in calendar]}


def first_visits(path, p, visits):
    """Accept either the report cohort or first local visits reconciled with studio history."""
    observed={(v.client,v.day) for v in visits}
    first={}
    id_col, date_col="client id","first visit"
    if path.suffix.lower()==".csv":
        with path.open(encoding="utf-8-sig",newline="") as handle:
            header={norm(k) for k in next(csv.reader(handle),[])}
        if {"mbo_member_profile_id","first_attended_date"}<=header:
            id_col,date_col="mbo_member_profile_id","first_attended_date"
    reconciled=id_col=="mbo_member_profile_id"
    fields={id_col,date_col} if reconciled else {id_col,date_col,"visit location"}
    for r in report_rows(path,fields):
        mid=clean(r.get(id_col))
        if not mid or not clean(r.get(date_col)):continue
        if reconciled:
            if r.get("studio_number") and number_in_location(r["studio_number"])!=int(p["studio_number"]):
                raise ValueError("The first-visit list belongs to another studio.")
        elif not same_studio(r["visit location"],p):continue
        day=date_value(r[date_col])
        if p["begin"]<=day<=p["end"]:
            if (mid,day) not in observed:
                raise ValueError("A local first visit has no matching signed-in class. Check the First Visit export.")
            if mid in first and first[mid]!=day:raise ValueError("Conflicting first-visit dates.")
            first[mid]=day
    return first,reconciled


def first_since_history(path, visits):
    """Operator supplies all prior signed-in local clients up to the day before this period."""
    prior=set()
    for row in report_rows(path,{"id","signed-in visits"}):
        client=clean(row["id"])
        if client and float(clean(row["signed-in visits"]).replace(",","") or 0)>0:
            prior.add(client)
    first={}
    for visit in visits:
        if visit.client not in prior:
            first.setdefault(visit.client,visit.day)
    return first
