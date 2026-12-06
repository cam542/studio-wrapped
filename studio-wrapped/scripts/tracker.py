"""Read a user's authorized Tracker export. Check report coverage and class matches."""
from __future__ import annotations
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from inputs import clean, norm, member_names, local_clock, same_studio, number_in_location

CALENDAR = json.loads((Path(__file__).resolve().parents[1]/"assets"/"benchmark-calendar.json").read_text())


def score_value(raw):
    s = clean(raw)
    try:
        if ":" in s:
            m, sec = s.split(":")
            seconds = Decimal(sec)
            if not (0 <= seconds < 60 and int(m) >= 0):
                return None
            return Decimal(m)*60+seconds
        n = Decimal(s)
        return n if n.is_finite() else None
    except (InvalidOperation,ValueError):
        return None


def read_tracker(path, p, visits):
    with zipfile.ZipFile(path) as archive:
        cov = json.loads(archive.read("Coverage.json").decode("utf-8-sig"))
        number = number_in_location(cov.get("studio_number",cov.get("studio","")))
        if number != int(p["studio_number"]):
            raise ValueError("The Tracker coverage studio number does not match the profile.")
        def read(name):
            with archive.open(name) as f:
                return list(csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig",newline="")))
        finishes, prs = read("Finishes.csv"),read("PRs.csv")
        marathon = next((read(n) for n in ("Marathon_snapshots.csv","Marathon_Wrapped.csv") if n in archive.namelist()),[])
    first,last = p["begin"].isoformat(),p["end"].isoformat()
    if not any(day.startswith(first[:4]) for day in CALENDAR):
        raise ValueError("Supply the shared calendar for this reporting year.")
    marathon_dates = [d for d,events in CALENDAR.items() if ["Marathon Month","Marathon Month"] in events and d[:4]==first[:4]]
    final_marathon = max(marathon_dates,default="")
    expected = {(d,e,k) for d,events in CALENDAR.items() if first<=d<=last for e,_ in events
                for k in ("finishes","prs") if e!="Marathon Month" or (d==final_marathon and k=="finishes")}
    valid = set()
    report_counts = {}
    for report in cov.get("reports",[]):
        views = report.get("views",[])
        key = report["date"],report["event"],report["kind"]
        if not report.get("errors") and views and all(v.get("reported") is not None and v.get("reported")==v.get("exported") for v in views):
            valid.add(key)
            report_counts[key] = sum(int(v["exported"]) for v in views)
    # A complete manifest is insufficient if a CSV was truncated or came from another run.
    actual = Counter((r["date"],r["event"],kind) for rows,kind in [(finishes,"finishes"),(prs,"prs"),(marathon,"finishes")] for r in rows)
    valid = {k for k in valid if actual[k]==report_counts[k]}
    eligible = lambda r,k: (r["date"],r["event"],k) in expected and (r["date"],r["event"],k) in valid
    slots=defaultdict(set)
    names=defaultdict(set)
    for v in visits:
        slots[v.day.isoformat(),v.start,norm(member_names(v.name)[1])].add(v.client)
        names[v.client].add(norm(member_names(v.name)[1]))
    def distinct(rows, fields):
        result={}
        for r in rows:
            key=tuple(clean(r.get(k)) for k in fields)
            result.setdefault(key,r)
        return list(result.values())
    field_key=("date","event","format","equipment","member_id","member","class_time","unit","result","rank")
    events=distinct([r for r in finishes if eligible(r,"finishes") and r["event"]!="Marathon Month"],field_key)
    by_score=defaultdict(list)
    links=defaultdict(set)
    for r in events:
        start=local_clock(r.get("class_time"),p["zone"])
        candidates=slots[r["date"],start,norm(r["member"])]
        uid=clean(r.get("member_id"))
        client=uid if uid and uid in candidates else next(iter(candidates)) if len(candidates)==1 else ""
        r["client"]=client
        if client and uid:
            links[uid].add(client)
        by_score[r["date"],r["event"],norm(r["unit"]),score_value(r["result"])].append(r)
    reverse=defaultdict(set)
    for uid,clients in links.items():
        for client in clients:reverse[client].add(uid)
    for r in events:
        if len(reverse.get(r["client"],()))>1 or len(links.get(clean(r.get("member_id")),()))>1:
            r["client"]=""
    verified=[]
    assigned=set()
    for pr in distinct([r for r in prs if eligible(r,"prs") and r["event"]!="Marathon Month"],field_key):
        loc=clean(pr.get("studio_as_reported"))
        if loc and not same_studio(loc,p):
            continue
        new=score_value(pr.get("new_pr") or pr["result"])
        prev=score_value(pr.get("previous_pr"))
        if prev is None or new is None or prev==new:
            continue
        times=local_clock(pr.get("class_time"),p["zone"])
        def agrees(row):
            same_person=(pr["member_id"]==row["member_id"]) if pr.get("member_id") and row.get("member_id") else norm(pr["member"])==norm(row["member"])
            categories=all(not pr.get(k) or not row.get(k) or norm(pr[k])==norm(row[k]) for k in ("equipment","format"))
            return same_person and categories and (not times or times==local_clock(row.get("class_time"),p["zone"]))
        matches=[r for r in by_score[pr["date"],pr["event"],norm(pr["unit"]),new] if agrees(r)]
        if len(matches)==1 and id(matches[0]) not in assigned:
            assigned.add(id(matches[0]))
            verified.append(dict(matches[0],previous=pr["previous_pr"],best=pr.get("new_pr") or pr["result"]))
    final=[]
    if final_marathon and first<=final_marathon<=last and (final_marathon,"Marathon Month","finishes") in valid:
        entries={}
        for row in marathon:
            if row["date"]!=final_marathon:continue
            mid=clean(row.get("member_id"))
            value=score_value(row.get("cumulative_distance") or row["result"])
            if not mid or value is None or norm(row["unit"]) not in {"mile","miles","mi"}:continue
            group=(mid,row["format"],row["equipment"])
            if group in entries and entries[group]["miles"]!=float(value):
                raise ValueError("Conflicting final Marathon standings for the same entrant and division.")
            ids=links.get(mid,set())
            client=next(iter(ids)) if len(ids)==1 else mid if not ids and norm(row["member"]) in names.get(mid,set()) else ""
            if len(reverse.get(client,()))>1:client=""
            entries[group]={"client":client,"format":row["format"],"equipment":row["equipment"],"miles":float(value)}
        final=list(entries.values())
    return {"finishes":events,"prs":verified,"marathon":final,"marathon_date":final_marathon,
            "complete":expected.issubset(valid),"expected":len(expected),"checked":len(expected&valid)}
