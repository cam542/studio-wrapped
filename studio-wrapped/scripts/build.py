"""Build from user-supplied exports, or re-render existing display data."""
from __future__ import annotations

import argparse
import csv
import json
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
from inputs import read_profile, attendance, roster_data, first_visits, first_since_history
from story import build_story, slide, boards
from tracker import read_tracker, CALENDAR


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def add_studio_stories(story, args, p, visits, inbound):
    opening=[]
    if args.first_visits or args.prior_attendance:
        if args.prior_attendance:
            first,reconciled=first_since_history(args.prior_attendance,visits),True
        else:
            first,reconciled=first_visits(args.first_visits,p,visits)
        if first:
            returns=Counter(v.client for v in visits if v.client in first and v.day>=first[v.client])
            hundreds=sum(n>=100 for n in returns.values())
            phrase=(f"{hundreds} made it to class 100." if hundreds else
                    f"{sum(n>1 for n in returns.values())} came back for another class.")
            label="Your first class" if reconciled else "Recorded first visits"
            opening.append(slide(label,f"{len(first):,} first-timers",phrase,motif="ticket"))
    if args.odometers:
        data=read_json(args.odometers)
        if str(data.get("studio_number"))!=p["studio_number"] or (data.get("from"),data.get("through"))!=(p["from"],p["through"]):
            raise ValueError("Odometer studio and dates must match the reporting window.")
        miles={}
        for name,value in data["miles_by_station"].items():
            n=Decimal(str(value))
            if not n.is_finite() or n<0:raise ValueError("Mileage must be a nonnegative finite number.")
            miles[name]=n
        if miles:
            opening.append(slide("Treadmill odometers",f"{sum(miles.values()):,.2f} miles",
                                 f"Across {len(miles)} treadmills.",motif="orbit"))
            opening+=boards("Treadmill mileage","Station standings",[(k,f"{v:,.2f} mi") for k,v in sorted(miles.items(),key=lambda i:(-i[1],i[0]))])
    if inbound and p.get("show_exact_studio_attendance_volume"):
        opening.append(slide("Visiting members",f"{inbound:,} guest visits","Inbound cross-regional check-ins.",motif="ticket"))
    story["scenes"][1:1]=opening


def write_json(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    create=sub.add_parser("build",help="Make a studio recap, or choose one member ID.")
    roster=sub.add_parser("roster",help="Prepare an optional event-day roster for the Tracker exporter.")
    replay=sub.add_parser("render",help="Rebuild from previously saved display JSON.")
    for op in (create,roster):
        op.add_argument("--profile",required=True,type=Path)
        op.add_argument("--schedule",required=True,type=Path)
        op.add_argument("--attendance",required=True,type=Path)
    roster.add_argument("--out",required=True,type=Path,help="Destination roster JSON")
    create.add_argument("--tracker",type=Path,help="Tracker export ZIP")
    create.add_argument("--member-id",help="Mindbody client ID as printed in the roster")
    create.add_argument("--activity",type=Path,help="Confirmed app totals for this member")
    first_source=create.add_mutually_exclusive_group()
    first_source.add_argument("--first-visits",type=Path,help="Studio First Visit report or reconciled first-visit CSV")
    first_source.add_argument("--prior-attendance",type=Path,help="Same studio’s inception-to-prior-day Attendance Analysis export")
    create.add_argument("--odometers",type=Path,help="Studio mileage data by station")
    replay.add_argument("--data",required=True,type=Path)
    for op in (create,replay):
        op.add_argument("--out",required=True,type=Path,help="New or empty destination folder")
        op.add_argument("--format",choices=["all","html","mp4","data"],default="all")
        op.add_argument("--logo",type=Path)
        op.add_argument("--display-font",type=Path)
        op.add_argument("--body-font",type=Path)
        sound=op.add_mutually_exclusive_group()
        sound.add_argument("--audio",type=Path,help="Studio-supplied soundtrack")
        sound.add_argument("--silent",action="store_true")
    args=parser.parse_args()
    if args.action=="render":
        story=read_json(args.data)
    else:
        p=read_profile(args.profile)
        visits,outbound,inbound=attendance(args.schedule,args.attendance,p)
        if args.action=="roster":
            args.out.parent.mkdir(parents=True,exist_ok=True)
            with args.out.open("x",encoding="utf-8") as handle:
                json.dump(roster_data(visits,p,CALENDAR),handle,ensure_ascii=False)
            return
        tracker=read_tracker(args.tracker,p,visits) if args.tracker else None
        activity=read_json(args.activity) if args.activity else {}
        story=build_story(p,visits,outbound,inbound,tracker,args.member_id,activity)
        if not args.member_id:add_studio_stories(story,args,p,visits,inbound)
    dest=args.out
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):raise ValueError("Choose a new or empty output folder.")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/"release"
        stage.mkdir()
        write_json(stage/"Wrapped-data.json",story)
        if args.format!="data":
            from render import render
            render(story,stage,("mp4","html") if args.format=="all" else (args.format,),
                   display=args.display_font,body=args.body_font,logo_file=args.logo,audio_file=args.audio,silent=args.silent)
        if dest.exists(): dest.rmdir()  # Only an empty destination can be removed.
        stage.rename(dest)
    coverage=story.get("tracker_coverage")
    if coverage:print(f"Verified calendar reports in window: {coverage['checked']} of {coverage['expected']}")
    print(f"Created {len(story['scenes'])} scenes in {dest}")


if __name__=="__main__":
    main()
