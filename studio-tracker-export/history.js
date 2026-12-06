function buildMemberHistory(finishes, attendance) {
  const slots = new Map();
  const normalize = name => String(name || "").normalize("NFKC").toUpperCase().replace(/\.$/,"").replace(/\s+/g," ").trim();
  const slotKey = (date,time,name) => JSON.stringify([date,time,normalize(name)]);
  for (const visit of attendance) {
    const key=slotKey(visit.date,visit.start_time_local,visit.member);
    if (!slots.has(key)) slots.set(key,new Set());
    slots.get(key).add(visit.mbo_client_id);
  }
  const records=finishes.map(f=>{
    const start=localClock(f.class_time);
    const candidates=slots.get(slotKey(f.date,start,f.member));
    const id=candidates?.size===1 ? [...candidates][0] : "";
    const matched=id?"Matched class roster":candidates?.size?"Shared name at class time":"No unique class roster match";
    return {date:f.date,start_time_local:start,event:f.event,format:f.format,equipment:f.equipment,unit:f.unit,result:f.result,
      member:f.member,tracker_member_id:f.member_id||"",mbo_client_id:id,roster_match:matched,
      previous_pr:f.previous_pr||"",pr_improvement:f.difference||"",previous_observed_date:"",previous_observed_result:""};
  });
  const identity=r=>r.mbo_client_id?"mbo/"+r.mbo_client_id:r.tracker_member_id?"tracker/"+r.tracker_member_id:"";
  records.sort((a,b)=>a.date.localeCompare(b.date)||a.start_time_local.localeCompare(b.start_time_local));
  const previous=new Map();
  for (let index=0;index<records.length;) {
    const day=records[index].date;
    const attempts=new Map();
    // Several scores on the same day can represent different class formats.
    // An ambiguous result cannot supply someone's previous dated attempt.
    while (index<records.length && records[index].date===day) {
      const r=records[index++], who=identity(r);
      if (!who) continue;
      const k=JSON.stringify([who,r.event,r.format,r.equipment,r.unit]);
      const prior=previous.get(k);
      if (prior) {r.previous_observed_date=prior.date;r.previous_observed_result=prior.result;}
      attempts.set(k,attempts.has(k)?null:r);
    }
    for (const [k,r] of attempts) previous.set(k,r);
  }
  return records.sort((a,b)=>normalize(a.member).localeCompare(normalize(b.member)) ||
    identity(a).localeCompare(identity(b)) || a.date.localeCompare(b.date) || a.start_time_local.localeCompare(b.start_time_local));
}

function rosterFiles(finishes, attendance, coverage) {
  const records=buildMemberHistory(finishes,attendance);
  const rosterCols=["date","start_time_local","class_format","member","mbo_client_id"];
  const historyCols=["member","mbo_client_id","tracker_member_id","roster_match","date","start_time_local","event","format","equipment","unit","result",
    "previous_observed_date","previous_observed_result","previous_pr","pr_improvement"];
  coverage.roster_rows=attendance.length;
  coverage.class_groups=new Set(attendance.map(r=>JSON.stringify([r.date,r.start_time_local,r.class_format]))).size;
  coverage.benchmark_history={finish_rows:records.length,matched_to_mbo:records.filter(r=>r.mbo_client_id).length,
    with_previous_observed_result:records.filter(r=>r.previous_observed_date).length};
  return {"Class_rosters.csv":csv(attendance,rosterCols),"Member_benchmark_history.csv":csv(records,historyCols)};
}

