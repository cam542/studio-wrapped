const el = id => document.getElementById(id);
const tabId = Number(new URLSearchParams(location.search).get("tab"));
const status = text => { el("progress").textContent = text; };
let stopped = false, calendar, studioZone = "";
el("stop").onclick = () => { stopped = true; status("Saving after the current report…"); };

const rawFields = ["date","event","event_as_reported","format","equipment","rank","member","member_id","class_time","unit","result","previous_pr","new_pr","difference","studio_as_reported","completion_date","cumulative_distance","as_of_reported","finish_match","class_time_source","location_check"];
function csv(rows, fields=rawFields) {
  function escape(x) {
    let v = String(x ?? "");
    if (/^\s*[=+@-]/.test(v)) v = "'" + v;
    return '"' + v.replaceAll('"','""') + '"';
  }
  return [fields,...rows.map(r => fields.map(f => r[f]))].map(row => row.map(escape).join(",")).join("\r\n") + "\r\n";
}

function localClock(value) {
  const s = String(value ?? "").trim();
  const ampm = /^(\d{1,2}):(\d\d)\s*([AP])M$/i.exec(s);
  if (ampm && Number(ampm[1]) >= 1 && Number(ampm[1]) <= 12 && Number(ampm[2]) < 60)
    return String(Number(ampm[1]) % 12 + (ampm[3].toUpperCase() === "P" ? 12 : 0)).padStart(2,"0") + ":" + ampm[2];
  if (/(Z|[+-]\d\d:?\d\d)$/i.test(s) && Number.isFinite(Date.parse(s)))
    return !studioZone ? "" : new Intl.DateTimeFormat("en-GB",{timeZone:studioZone,hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(s));
  const local = /(?:T|^|\s)([01]?\d|2[0-3]):([0-5]\d)(?::\d\d(?:\.\d+)?)?$/.exec(s);
  return local ? local[1].padStart(2,"0") + ":" + local[2] : "";
}
function reportClock(value) {
  const clock=localClock(value);
  if (!clock) return "";
  const [hour,minute]=clock.split(":");
  return (Number(hour)%12 || 12) + ":" + minute + (Number(hour)<12 ? " AM" : " PM");
}

// Some PR reports omit class time. Use the local event results only if
// exactly one finish agrees on identity, event, score, unit and equipment.
function matchFinishes(prs, finishes, studioNumber, studioName) {
  const text = s => String(s ?? "").normalize("NFKC").trim().replace(/\s+/g," ").toLowerCase();
  function score(s) {
    const x = text(s), t = /^(\d+):([0-5]?\d(?:\.\d+)?)$/.exec(x);
    if (t) return "t"+(60*Number(t[1])+Number(t[2])).toFixed(3);
    return /^\d+(?:\.\d+)?$/.test(x) ? "n"+Number(x) : x;
  }
  const byResult = new Map();
  function key(r) {return JSON.stringify([r.date,r.event,text(r.unit),score(r.result)]);}
  for (const f of finishes) {
    const k=key(f); if (!byResult.has(k)) byResult.set(k,[]); byResult.get(k).push(f);
  }
  for (const p of prs) {
    p.class_time_source=p.class_time?"PR report":"";
    const reportedStudio=text(p.studio_as_reported);
    const reportedNumber=/(?:#\s*|^)(\d+)\s*$/.exec(reportedStudio)?.[1];
    const conflictingStudio=Boolean(reportedStudio && (reportedNumber
      ? Number(reportedNumber)!==Number(studioNumber)
      : !studioName || reportedStudio!==text(studioName)));
    const candidates=(byResult.get(key(p))||[]).filter(f=>
      (p.member_id && f.member_id ? p.member_id===f.member_id : text(p.member)===text(f.member)) &&
      (!p.format || !f.format || text(p.format)===text(f.format)) &&
      (!p.equipment || !f.equipment || text(p.equipment)===text(f.equipment)) &&
      (!p.class_time || !f.class_time || (localClock(p.class_time)||text(p.class_time))===(localClock(f.class_time)||text(f.class_time))));
    p.finish_match=candidates.length===1?"unique":candidates.length?"ambiguous":"unmatched";
    p.location_check=conflictingStudio?"Review reported studio":candidates.length===1?"Matched studio leaderboard":"Needs location check";
    if (!conflictingStudio && !p.class_time && candidates.length===1 && candidates[0].class_time) {
      p.class_time=candidates[0].class_time; p.class_time_source="matched finish";
    }
    if (p.location_check==="Matched studio leaderboard") {
      candidates[0].previous_pr=p.previous_pr;
      candidates[0].difference=p.difference;
    }
  }
}

// The existing member Wrapped builder joins these rows to a signed-in name at
// the same class time. Keep rows without a usable start in the raw files.
function memberFiles(finishes, prs, studioNumber) {
  const finishCols=["member_id","date","event","equipment_or_format","place","tracker_name","class_time","unit","result","matched_previous_PR","matched_improvement","history_status","view_coverage","source"];
  const prCols=["member_id","event_date","place","tracker_name","challenge","equipment","unit","class_time","previous_pr","new_pr","improvement","location_check","verified_studio"];
  const member=r=>r.member.trim().toUpperCase();
  const timed=finishes.filter(r=>reportClock(r.class_time)).map(r=>({
    ...r, equipment_or_format:[r.equipment,r.format].filter(Boolean).join(" / "),place:r.rank,tracker_name:member(r),
    class_time:reportClock(r.class_time),matched_previous_PR:r.previous_pr,matched_improvement:r.difference,
    history_status:"Studio event finish",view_coverage:r.view_coverage,source:"Challenge Tracker"
  }));
  const verified=prs.filter(r=>r.location_check==="Matched studio leaderboard" && reportClock(r.class_time)).map(r=>({
    ...r,event_date:r.date,place:r.rank,tracker_name:member(r),challenge:r.event,class_time:reportClock(r.class_time),
    improvement:r.difference,verified_studio:"#"+studioNumber
  }));
  return {"Member_finishes.csv":csv(timed,finishCols),"PR_report_location_audit.csv":csv(verified,prCols)};
}

async function inTracker(func, args=[]) {
  const [answer] = await chrome.scripting.executeScript({target:{tabId},world:"MAIN",func,args});
  if (!answer || answer.error) throw Error(answer?.error?.message || "Tracker did not return a report.");
  return answer.result;
}
function reportTitle(job) {
  if (job.kind==="prs") return job.event+" personal records";
  if (job.event==="Marathon Month") return "Marathon Month cumulative standings";
  return job.event+" finishes";
}

async function readWithProgress(job, heading, prior) {
  const token=crypto.randomUUID();
  const started=performance.now();
  let reading=false, finished=false;
  // The indicator reads text from the open tab. Only the report action itself requests tracker data.
  const timer=setInterval(async()=>{
    if (reading || stopped) return;
    reading=true;
    try {
      const message=await inTracker(expected=>{
        const marker=document.documentElement.dataset;
        return marker.wrapReportToken===expected ? marker.wrapReportStatus : "";
      },[token]);
      if (!finished && !stopped) {
        const seconds=Math.floor((performance.now()-started)/1000);
        status([heading,(message||"Waiting for Challenge Tracker")+" · "+seconds+"s on this report",prior].filter(Boolean).join("\n"));
      }
    } catch { /* Report errors are handled by the original request. */ }
    finally {reading=false;}
  },2000);
  try { return await inTracker(readNativeReport,[{...job,progressToken:token}]); }
  finally {finished=true;clearInterval(timer);}
}

async function tabContext() {
  return await inTracker(() => {
    if (location.origin !== "https://ct.orangetheory.com") return null;
    const match = /^#?\s*(\d+)\s*$/.exec(document.querySelector(".studio-address")?.textContent.trim() || "");
    return match && {number:match[1].replace(/^0+(?=\d)/,""), route:location.hash};
  });
}

function planReports(mode, day) {
  const jobs = [];
  const marathonDays = Object.keys(calendar).filter(d=>calendar[d].some(([name])=>name==="Marathon Month")).sort();
  const finalMarathon = marathonDays.at(-1);
  for (const [date,events] of Object.entries(calendar)) {
    if (mode === "check" && date !== day) continue;
    for (const [event,trackerLabel] of events) for (const kind of ["finishes","prs"]) {
      if (mode === "wrapped" && event === "Marathon Month" && (date !== finalMarathon || kind !== "finishes")) continue;
      jobs.push({date,event,trackerLabel,kind});
    }
  }
  return jobs;
}

async function exportRun(mode) {
  const context = await tabContext();
  if (!context) throw Error("Open the signed-in Challenge Tracker studio tab and launch the extension there.");
  const studio = context.number, day = el("day").value;
  const jobs = planReports(mode,day);
  const coverage = {studio_number:studio, studio:"#"+studio, export_mode:mode,
    generated_at:new Date().toISOString(), reports_requested:jobs.length, reports:[], cache_errors:[]};
  let attendance=[];
  const rosterFile=el("roster").files[0];
  if (rosterFile) {
    const roster=JSON.parse(await rosterFile.text());
    if (String(roster.studio_number).replace(/^0+(?=\d)/,"")!==studio || !Array.isArray(roster.rows)) throw Error("The selected roster must belong to this studio.");
    attendance=roster.rows.filter(r=>calendar[r.date] && (mode!=="check" || r.date===day));
    studioZone=roster.timezone;
  } else studioZone=el("zone").value.trim();
  if (studioZone) new Intl.DateTimeFormat("en",{timeZone:studioZone});
  coverage.timezone=studioZone || null;
  coverage.roster_source=rosterFile ? "Operator supplied Mindbody roster" : "Roster can be joined in the offline builder";
  const files={finishes:[],prs:[],marathon:[]};
  let prior="";
  try {
    for (const [index,job] of jobs.entries()) {
      if (stopped) break;
      if ((await tabContext())?.number!==studio) throw Error("Studio changed during export.");
      const heading="Studio #"+studio+" · "+(index+1)+" of "+jobs.length+" · "+job.date+" · "+reportTitle(job);
      status([heading,prior].filter(Boolean).join("\n"));
      const key=["studio-wrapped-v2",studio,job.kind,job.date,job.event,job.trackerLabel].join("|");
      const useCache=mode!=="check" && el("reuse").checked;
      const cached=useCache ? (await chrome.storage.local.get(key))[key] : null;
      const validCache=cached?.studio_number===studio;
      const fresh=validCache ? cached : await readWithProgress({...job,studioNumber:studio},heading,prior);
      if (!Array.isArray(fresh?.parts)||!Array.isArray(fresh.errors)) throw Error("Unexpected report result.");
      if ((await tabContext())?.number!==studio) throw Error("Studio changed during export.");
      const capturedAt=validCache?cached.captured_at:new Date().toISOString();
      if (!validCache && mode!=="check" && el("reuse").checked && !fresh.errors.length)
        await chrome.storage.local.set({[key]:{...fresh,captured_at:capturedAt,studio_number:studio}}).catch(e=>coverage.cache_errors.push(e.message));
      const section=job.event==="Marathon Month" && job.kind==="finishes"?"marathon":job.kind;
      for (const part of fresh.parts) for (const row of part.rows)
        files[section].push({...row,view_coverage:part.total===part.rows.length?"All reported rows":"Partial view"});
      const views=fresh.parts.map(p=>({format:p.format,equipment:p.equipment,reported:p.total,exported:p.rows.length}));
      coverage.reports.push({date:job.date,event:job.event,kind:job.kind,source:validCache?"saved":"live",captured_at:capturedAt,views,errors:fresh.errors});
      prior="Previous report · "+views.reduce((a,v)=>a+v.exported,0)+" rows";
      if (fresh.errors.some(e=>/studio changed|signed-in|studio could not|outside the studio|left the selected|unexpected report model|interrupted this request|did not return fresh report/i.test(e))) break;
    }
  } catch(e) {coverage.interruption=e.message;}
  finally {
    if ((await tabContext().catch(()=>null))?.number===studio) {
      await inTracker(route=>{
        if (["#/studio/leader-board/interactive-leader-board","#/studio/leader-board/today-personal-records"].includes(location.hash.split("?")[0])) location.hash=route;
      },[context.route]).catch(()=>{});
    }
  }
  coverage.unattempted=jobs.slice(coverage.reports.length).map(({date,event,kind})=>({date,event,kind}));
  const incomplete=!!(coverage.interruption || coverage.unattempted.length || coverage.reports.some(r=>r.errors.length||!r.views.length||r.views.some(v=>v.exported!==v.reported)));
  coverage.status=incomplete?"partial":"all requested report views checked";
  matchFinishes(files.prs,files.finishes,studio,el("name").value.trim());
  const archive={"Finishes.csv":csv(files.finishes),"PRs.csv":csv(files.prs),"Marathon_snapshots.csv":csv(files.marathon),
    ...memberFiles(files.finishes,files.prs,studio),...rosterFiles(files.finishes,attendance,coverage),"Coverage.json":JSON.stringify(coverage,null,2)};
  const url=URL.createObjectURL(zipFiles(archive)), link=document.createElement("a");
  link.download=["Studio",studio,jobs[0].date.slice(0,4),mode,incomplete?"partial":""].filter(Boolean).join("_")+".zip";
  link.href=url;link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
  status([coverage.status+" · Studio #"+studio,files.finishes.length+" finishes · "+files.prs.length+" reported PRs · "+files.marathon.length+" mileage rows",coverage.interruption].filter(Boolean).join("\n"));
}

async function start(mode) {
  await navigator.locks.request("studio-wrapped-report-export",{ifAvailable:true},async lock=>{
    if (!lock) return status("An export is already running.");
    stopped=false;el("stop").disabled=false;
    for (const id of ["wrapped","year","check","day","zone","name","roster","reuse"]) el(id).disabled=true;
    try {await exportRun(mode);} catch(e) {status(e.message);}
    finally {
      el("stop").disabled=true;
      for (const id of ["wrapped","year","check","day","zone","name","roster","reuse"]) el(id).disabled=false;
    }
  });
}
async function init(){
  if (!tabId) throw Error("Open the extension from your signed-in Tracker tab.");
  calendar=await (await fetch(chrome.runtime.getURL("benchmark-calendar.json"))).json();
  const context=await tabContext();
  if (!context) throw Error("Select your studio in Challenge Tracker first.");
  for (const [date,events] of Object.entries(calendar)) {
    const option=document.createElement("option");
    option.value=date;option.textContent=date+" · "+events.map(x=>x[0]).join(", ");el("day").append(option);
  }
  for (const mode of ["wrapped","year","check"]) {el(mode).disabled=false;el(mode).onclick=()=>start(mode);}
  status("Selected studio #"+context.number+" · "+Object.keys(calendar)[0].slice(0,4)+" benchmark calendar");
}
init().catch(e=>status(e.message));
