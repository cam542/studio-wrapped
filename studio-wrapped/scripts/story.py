"""Build shareable scene data from reconciled records. Private IDs stay in memory."""
from __future__ import annotations
import calendar
import math
from collections import Counter,defaultdict
from decimal import Decimal
from inputs import clean, clock_text, member_names, norm
from tracker import score_value


def ranked(counter):
    return sorted(counter.items(),key=lambda item:(-item[1],str(item[0]).casefold()))


def ordinal(n):
    suffix = "th" if 10<=n%100<=20 else {1:"st",2:"nd",3:"rd"}.get(n%10,"th")
    return f"{n}{suffix}"


def pretty_day(day):
    return f"{day.strftime('%B')} {day.day}"


def slide(label,title,caption="",rows=(),motif="pulse"):
    return {"label":label,"title":title,"caption":caption,"rows":[[str(a),str(b)] for a,b in rows],"motif":motif}


def boards(label,title,rows,caption="",motif="board"):
    rows=list(rows)
    if not rows:return []
    chunks=[rows[i:i+8] for i in range(0,len(rows),8)]
    return [slide(label,title if len(chunks)==1 else f"{title} · {j+1}/{len(chunks)}",caption,chunk,motif)
            for j,chunk in enumerate(chunks)]


def display_score(value,unit):
    s=clean(value)
    if ":" in s:
        a,b=s.split(":",1)
        return f"{int(a)}:{b}"
    u={"mile":"mi","miles":"mi","meter":"m","meters":"m","second":"s","seconds":"s","minute":"min"}.get(norm(unit),clean(unit))
    return f"{s} {u}".strip()


def gain(pr):
    diff=abs(score_value(pr["best"])-score_value(pr["previous"]))
    n=format(diff.normalize(),"f")
    if ":" in pr["best"] or norm(pr["unit"]) in {"second","seconds"}:
        return f"{n} seconds faster" if score_value(pr["best"])<score_value(pr["previous"]) else ""
    u=norm(pr["unit"])
    if score_value(pr["best"])>score_value(pr["previous"]) and u in {"meter","meters","mile","miles"}:
        return f"{n} {'m' if u.startswith('meter') else 'mi'} farther"
    return ""


def validate_activity(activity,member,p):
    if not activity:return {}
    if not member or clean(activity.get("member_id"))!=member:
        raise ValueError("Activity totals need the same member ID as the selected member.")
    if activity.get("from")!=p["from"] or activity.get("through")!=p["through"]:
        raise ValueError("Confirm the activity dates match the reporting period.")
    data={}
    for field in ["splats","steps","calories","tread_miles","row_miles","elevation_feet"]:
        if field in activity:
            v=activity[field]
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0:
                raise ValueError(f"Invalid activity total: {field}")
            data[field]=v
    if "zone_minutes" in activity:
        values=activity["zone_minutes"]
        allowed={"grey","blue","green","orange","red"}
        if not isinstance(values,dict) or set(values)-allowed or any(type(v) is not int or v<0 for v in values.values()):
            raise ValueError("Zone minutes must be nonnegative integers keyed by zone color.")
        data["zone_minutes"]=values
    return data


def build_story(p,visits,outbound,inbound,tracker,member=None,activity=None):
    people={v.client:v.name for v in visits}
    if member and member not in people:raise ValueError("Member ID has no signed-in local classes in the reporting period.")
    visits_of=[v for v in visits if not member or v.client==member]
    counts=Counter(v.client for v in visits)
    names={mid:member_names(name)[1] for mid,name in people.items()}
    # Ambiguous public labels can be disambiguated by the operator; otherwise omit named standings for those labels.
    for mid,label in p.get("recognition_labels",{}).items():
        if mid in names and clean(label):names[mid]=clean(label)
    duplicates=Counter(norm(n) for mid,n in names.items() if mid not in p["exclude"])
    def public(mid):
        if not mid or mid not in names or mid in p["exclude"] or duplicates[norm(names[mid])]>1:return ""
        return names[mid]
    days=Counter(v.day.weekday() for v in visits_of)
    starts=Counter(v.start for v in visits_of)
    if member:
        coaches=Counter(v.coach for v in visits_of if v.coach)
    else:
        coaches=Counter(coach for _,_,coach in {(v.day,v.start,v.coach) for v in visits if v.coach})
    if not member:
        days=Counter()
        starts=Counter()
        for v in visits:
            days[v.day.weekday()]+=v.entries
            starts[v.start]+=v.entries
    volume=p.get("show_exact_studio_attendance_volume",False)
    year=p["begin"].year
    member_first=member_names(people[member])[0] if member else ""
    period=f"{pretty_day(p['begin'])} – {pretty_day(p['end'])}, {year}"
    scenes=[slide(f"{year} Studio Wrapped", member_first or p["studio_name"],
                  "Your year in class." if member else "Who kept coming back?",motif="opener")]
    if member:
        n=len(visits_of)
        rank=1+sum(c>n for c in counts.values()); top=math.ceil(100*rank/len(counts))
        away=sum(mid==member for mid,_,_ in outbound)
        scenes.append(slide("Your attendance",f"{n:,} {'class' if n==1 else 'classes'}",f"At {p['studio_name']}."+ (f" Plus {away} away "+("visit." if away==1 else "visits.") if away else ""),motif="grid"))
        first=visits_of[0]
        scenes.append(slide("Your first class this year" if p["begin"].timetuple().tm_yday==1 else "Your first class in this period",
                            pretty_day(first.day),clock_text(first.start)+(f" with {first.coach}." if first.coach else "."),motif="ticket"))
        candidates=[v for v in [10,25,50,75,100,*range(125,n+1,25)] if v<=n]
        if candidates:
            milestone=candidates[-1]; v=visits_of[milestone-1]
            scenes.append(slide("Class milestones",f"Your {ordinal(milestone)} class",f"{pretty_day(v.day)} · {clock_text(v.start)}"+(f" with {v.coach}" if v.coach else ""),motif="ticket"))
        if top<=25:
            scenes.append(slide("Classes attended",f"Top {top}%",f"Among {p['studio_name']} attendees.",motif="orbit"))
        scenes+=boards("Your week","Days in class",[(calendar.day_name[i],days[i]) for i in range(7)])
        scenes+=boards("Your favorite hour","Class starts",[(clock_text(t),n) for t,n in ranked(starts)])
    else:
        leaders=[(public(mid),n) for mid,n in ranked(counts) if public(mid)]
        if leaders:
            scenes+=boards("Member roll call","Classes attended",leaders[:5])
        if volume:
            scenes.append(slide("In the studio",f"{sum(v.entries for v in visits):,} check-ins",period,motif="grid"))
        for label,title,rows in [("Studio rhythm","Busiest class starts",[(clock_text(t),n) for t,n in ranked(starts)]),
                                 ("Studio rhythm","Busiest days",[(calendar.day_name[i],n) for i,n in ranked(days)])]:
            counts_to_rank={n:1+sum(v>n for _,v in rows) for _,n in rows}
            include=[(s,n if volume else f"#{counts_to_rank[n]}") for s,n in rows if counts_to_rank[n]<=3]
            scenes+=boards(label,title,include,"Ranked by local check-ins.")
    scenes+=boards("Your coaching crew" if member else "The coaching crew",
                   "Classes together" if member else "Classes coached",ranked(coaches))
    quality=None
    if tracker is not None:
        quality={key:tracker[key] for key in ("expected","checked","complete")}
        finishes=[r for r in tracker["finishes"] if not member or r["client"]==member]
        prs=[r for r in tracker["prs"] if not member or r["client"]==member]
        coverage_text="" if quality["complete"] else "Across the available reports."
        if finishes:
            scenes.append(slide("Challenge Tracker",f"{len(finishes):,} "+("finish" if len(finishes)==1 else "finishes"),
                    f"{len(set(r['event'] for r in finishes))} event"+(" type. " if len(set(r['event'] for r in finishes))==1 else " types. ")+coverage_text,motif="finish"))
        if prs:
            desc="Your personal bests." if member else "Times someone beat their own best."
            scenes.append(slide("Personal records",f"{len(prs):,} PR"+("s" if len(prs)!=1 else ""),coverage_text or desc,motif="orbit"))
        if not member:
            by_person=defaultdict(set)
            for r in finishes:
                if public(r['client']):by_person[r['client']].add(r['date'])
            scores=ranked({k:len(d) for k,d in by_person.items()})[:5]
            scenes+=boards("Benchmark roll call","Event days logged",[(public(k),v) for k,v in scores],coverage_text)
        if finishes:
            total=Counter(r['event'] for r in finishes); best=Counter(r['event'] for r in prs)
            scenes+=boards("Benchmarks & specialties","Your results" if member else "Studio results",
                           [(k,f"{v} · {best[k]}") for k,v in ranked(total)],"Finishes · verified PRs")
        highlights=sorted([r for r in prs if member or public(r["client"])],key=lambda r:r["date"],reverse=True)
        seen=set()
        for r in highlights:
            if r['event'] in seen:continue
            seen.add(r['event'])
            label=r['event'] if member else f"{public(r['client'])} · {r['event']}"
            scenes.append(slide(label,gain(r) or "A new personal best",r["date"],
                 [("Previous best",display_score(r["previous"],r["unit"])),("New best",display_score(r["best"],r["unit"]))],motif="finish"))
            if len(seen)==3:break
        marathon=[r for r in tracker["marathon"] if not member or r["client"]==member]
        if marathon:
            miles=Counter()
            for r in marathon:
                miles[f"{r['format']} · {r['equipment']}"]+=Decimal(str(r["miles"]))
            scenes+=boards("Marathon Month","Finish-line mileage",[(k,f"{v:,.2f} mi") for k,v in ranked(miles)],
                           "Final cumulative standings · "+tracker["marathon_date"])
    data=validate_activity(activity,member,p)
    for k,unit,label,motif in [("splats","Splat Points","Your effort","pulse"),("tread_miles","miles on the tread","Treadmill","finish"),
                               ("row_miles","miles on the rower","Rower","orbit"),("elevation_feet","feet climbed","Incline","finish"),
                               ("steps","steps","In motion","grid"),("calories","workout calories","Your activity","pulse")]:
        if k not in data:continue
        caption=unit
        if k=="tread_miles" and data[k]>=26.22:
            caption+=f" · About {data[k]*1.609344/42.195:.1f} marathons."
        if k=="row_miles" and data[k]>=1.25:
            caption+=f" · About {data[k]*1609.344/2000:,.0f} trips down a 2,000 m course."
        scenes.append(slide(label,f"{data[k]:,}",caption,motif=motif))
    if data.get("zone_minutes"):
        zones=data["zone_minutes"]
        scenes+=boards("Heart rate zones","Minutes in each zone",[(k.title(),zones[k]) for k in ("grey","blue","green","orange","red") if k in zones])
    if member:
        favorite=ranked(days)
        ending=f"See you {calendar.day_name[favorite[0][0]]}." if len(favorite)==1 or favorite[0][1]>favorite[1][1] else "See you in class."
        scenes.append(slide(p["studio_name"],ending,member_first,motif="opener"))
    else:
        scenes.append(slide(p["studio_name"],"See you in class.","Tag your workout partner. Share your Wrapped.",motif="opener"))
    result={"schema_version":1,"edition":"member" if member else "studio","studio":p["studio_name"],
            "from":p["from"],"through":p["through"],"scenes":scenes}
    if quality is not None:result["tracker_coverage"]=quality
    return result
