// Runs in the signed-in staff page. Use the mounted report's own read action and
// its processed row model so the tracker's visibility and unit rules still apply.
async function readNativeReport({kind, date, event, trackerLabel, studioNumber, progressToken}) {
  const parts = [];
  const errors = [];
  const routes = {
    finishes: "/studio/leader-board/interactive-leader-board",
    prs: "/studio/leader-board/today-personal-records"
  };
  const reportNames = {finishes: "challenge-leader/interactive", prs: "personal/breakers"};
  const pr = kind === "prs";
  const marathon = event === "Marathon Month";
  const dateUS = date.slice(5, 7) + "/" + date.slice(8, 10) + "/" + date.slice(0, 4);
  const norm = x => String(x ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const number = studio => String(studio ?? "").trim().replace(/^#\s*/, "").replace(/^0+(?=\d)/, "");
  let viewLabel="";
  function progress(message) {
    if (!progressToken) return;
    document.documentElement.dataset.wrapReportToken=progressToken;
    document.documentElement.dataset.wrapReportStatus=[viewLabel,message].filter(Boolean).join(" · ");
  }
  function studioCheck() {
    if (location.origin !== "https://ct.orangetheory.com" ||
        number(document.querySelector(".studio-address")?.textContent) !== studioNumber)
      throw Error("The selected studio changed or the signed-in studio number is unavailable.");
  }
  async function until(read, failure) {
    const deadline=performance.now()+20000;
    for (;;) {
      studioCheck();
      if (location.hash.split("?")[0] !== "#" + routes[kind]) throw Error("Tracker left the selected studio report.");
      const result = read();
      if (result) return result;
      const remaining=deadline-performance.now();
      if (remaining<=0) throw Error(failure);
      await pause(Math.min(90,remaining));
    }
  }
  // The tracker publishes its report through React. Limit inspection to the
  // two displayed report components and their filter controls.
  function owner(element, accepts) {
    if (!element) return null;
    const key = Object.getOwnPropertyNames(element).find(k => /^__react(?:Fiber|InternalInstance)\$/.test(k));
    let node = element[key];
    for (let i = 0; node && i < 36; i++, node = node.return) {
      const component = node.stateNode;
      if (component?.props && accepts(component)) return component;
    }
    return null;
  }
  const panel = () => document.querySelector(pr ? ".personal-record" : ".interactive-leader-board-filter");
  const controller = () => owner(panel(), c => typeof c.handleChangeCalendar === "function" && c.props.challengeTemplate);
  const table = () => owner(document.querySelector((pr ? ".personal-record" : ".interactive-leader-board") + " .table-wrapper"),
    c => Array.isArray(c.props.data) && Array.isArray(c.props.columns) && c.props.actions?.core_table?.search);
  // The built-in export writes to a separate result list. Ordinary page loads
  // cannot satisfy our completion check with a late response from another view.
  function reportState(required=true) {
    const element = document.querySelector((pr ? ".personal-record" : ".interactive-leader-board") + " .table-wrapper");
    const key = element && Object.getOwnPropertyNames(element).find(k => /^__react(?:Fiber|InternalInstance)\$/.test(k));
    for (let node = element?.[key]; node; node = node.return) {
      const store = node.memoizedProps?.value?.store || node.stateNode?.props?.store || node.stateNode?.store;
      if (typeof store?.getState === "function") {
        const report = store.getState().core_table;
        if (Array.isArray(report?.dataExport)) return report;
      }
    }
    if (required) throw Error("This tracker version did not expose its native report export.");
    return null;
  }
  function ready() {
    const c = controller(), t = table();
    return c && t && !c.props.gettingChallenge && !c.props.isLoadingChallenge && !c.props.isLoading && !t.props.isLoading && t;
  }
  function optionsFor(labels) {
    const box = [...panel().querySelectorAll(".filter-item")].find(el => labels.includes(norm(el.querySelector(".title-filter")?.textContent)));
    if (!box) return null;
    const select = owner(box.querySelector(".react-select__control"), c => Array.isArray(c.props.options));
    if (!select?.props.options.length) throw Error("The report did not expose choices for " + labels.join(" / "));
    return select.props.options.filter(o => !o.isDisabled);
  }
  function requireContext() {
    studioCheck();
    const c = controller();
    const studio = pr ? c?.props.currentStudio : c?.props.studio;
    if (!studio?.StudioId || number(studio.StudioNumber) !== studioNumber) throw Error("The report's studio could not be verified.");
    if ((pr ? c.state.date : c.state.select.date) !== dateUS) throw Error("Report date changed.");
    if (!pr && (c.state.select.studioId !== studio.StudioId || norm(c.state.select.division) !== "studio"))
      throw Error("The report is outside the studio division.");
    if (table()?.props.baseUrl !== reportNames[kind]) throw Error("Unexpected report model.");
    return studio.StudioId;
  }
  async function requestPage(query, pageIndex, pageSize) {
    requireContext();
    progress("Reading page "+pageIndex);
    const grid = await until(ready, "The current report did not settle.");
    grid.props.actions.core_table.search({
      url: reportNames[kind], params: {pageIndex, pageSize, keyword: "", additionalQuery: {...query}}, isExport: true
    });
    // The native reducer clones the existing result buffer when a request
    // starts. Compare against that pending buffer, not the pre-request array.
    const pending = reportState();
    if (!pending.isLoading || pending.baseUrl !== reportNames[kind])
      throw Error("The tracker did not acknowledge this export request.");
    const p = await until(() => {
      const g = reportState();
      if (g.additionalQuery !== pending.additionalQuery) throw Error("Another tracker report interrupted this request.");
      if (g.isLoading || g.baseUrl !== reportNames[kind] || Number(g.pageIndex) !== pageIndex || g.dataExport === pending.dataExport) return null;
      if (!Object.entries(query).every(([k,v]) => String(g.additionalQuery?.[k]) === String(v)))
        throw Error("Report filters changed before the export returned.");
      return g;
    }, "The tracker did not return fresh report rows for page " + pageIndex + ".");
    requireContext();
    if (!Number.isInteger(Number(p.dataSize)) || Number(p.dataSize) < 0) throw Error("Report total unavailable.");
    return {rows: p.dataExport, total: Number(p.dataSize)};
  }
  function project(r, variant) {
    const value = pr ? r.NewRecord : r.Result;
    const member = r.FirstName ? String(r.FirstName).trim() + " " + String(r.LastName || "").trim().slice(0,1).toUpperCase() + "." : String(r.MemberName || "").trim();
    if (!member || value == null || value === "") throw Error("A row is missing its display name or score.");
    return {date, event, event_as_reported:r.ChallengeName || "", format: variant.format, equipment: r.EquipmentName || variant.equipment,
      rank: r.Rank ?? "", member, member_id: r.MemberUUId || "", class_time: r.ClassTime || "",
      unit: r.UnitOfMeasure ?? "", result: value, previous_pr: pr ? r.PreviousRecord ?? "" : "", new_pr: pr ? value : "",
      difference: pr ? r.DiffRecord ?? "" : "", studio_as_reported: r.StudioName || "",
      cumulative_distance: marathon && !pr ? value : "", as_of_reported: marathon ? r.AsOfDate || "" : "",
      completion_date: marathon ? r.CompletedDate || "" : ""};
  }
  async function collect(query, variant) {
    // The visible report may already have the total for these filters. Use
    // that only as a page-size hint and check the fresh response's own total.
    const pageSize = 15;
    const visible=reportState(false);
    const matching=visible && !visible.isLoading && visible.baseUrl===reportNames[kind] &&
      Object.entries(query).every(([k,v])=>String(visible.additionalQuery?.[k])===String(v));
    const hint=matching ? Number(visible.dataSize) : 0;
    const initialSize=Number.isSafeInteger(hint) && hint>0 ? hint : pageSize;
    let page = await requestPage(query, 1, initialSize);
    const total = page.total;
    let rows = page.rows;
    if (rows.length < total && total > 0) {
      if (initialSize !== total) page = await requestPage(query, 1, total);
      if (page.total !== total) throw Error("Result count changed during export.");
      rows = page.rows;
      if (rows.length < total) {
        rows = [];
        const seen = new Set();
        for (let i = 1; i <= Math.ceil(total / pageSize); i++) {
          page = await requestPage(query, i, pageSize);
          if (page.total !== total) throw Error("Result count changed during pagination.");
          const sig = JSON.stringify(page.rows.map(r => [r.Rank,r.MemberUUId || r.MemberName,r.ClassTime,r.Result ?? r.NewRecord]));
          if (page.rows.length && seen.has(sig)) throw Error("The tracker repeated a results page.");
          seen.add(sig);
          rows.push(...page.rows);
        }
      }
    }
    parts.push({...variant, total, rows: rows.map(r => project(r, variant))});
    if (rows.length !== total) errors.push(variant.format + " " + variant.equipment + ": " + rows.length + " visible rows of " + total + " reported.");
  }
  try {
    studioCheck();
    if (!routes[kind] || !/^\d{4}-\d\d-\d\d$/.test(date)) throw Error("Unsupported report.");
    progress("Opening the studio report");
    if (location.hash.split("?")[0] !== "#" + routes[kind]) location.hash = routes[kind];
    const c = await until(controller, "The tracker did not expose this report's date control.");
    const currentDate = () => pr ? c.state.date : c.state.select.date;
    const oldEvents = c.props.todayChallenge;
    const changed = currentDate() !== dateUS;
    progress("Checking the event calendar");
    if (changed) await c.handleChangeCalendar(new Date(date + "T12:00:00"));
    await until(() => currentDate() === dateUS && (!changed || c.props.todayChallenge !== oldEvents) && ready(),
      "The tracker did not confirm a fresh event list for " + date + ".");
    const studioId = requireContext();
    const templates = Object.values(c.props.challengeTemplate || {});
    const template = templates.find(t => norm(t?.TemplateName) === norm(trackerLabel));
    if (!template?.ChallengeTemplateId) throw Error("No tracker template matched " + trackerLabel + ".");
    const id = template.ChallengeTemplateId;
    if (pr) {
      const events = Array.isArray(c.props.todayChallenge) ? c.props.todayChallenge : [c.props.todayChallenge];
      const ids = [...new Set(events.filter(e => e?.ChallengeTemplateId === id).map(e => e.ChallengeId).filter(Boolean))];
      if (!ids.length) throw Error("The PR report did not list this event on this date.");
      for (const challengeId of ids) {
        progress("Selecting the personal-record report");
        if (c.props.todayChallengeActivated?.ChallengeId !== challengeId) {
          c.handleChangeTodayChallenge(challengeId);
          await until(() => c.props.todayChallengeActivated?.ChallengeId === challengeId && ready(), "PR event selection did not settle.");
        }
        await collect({studioId, date: dateUS, challengeId}, {format:"",equipment:""});
      }
    } else {
      progress("Selecting the event and its filters");
      if (c.state.select.challengeTemplateId !== id) {
        c.handleSelectChange("challengeTemplateId")({value: id, label: template.TemplateName});
        await until(() => c.state.select.challengeTemplateId === id && ready(), "Benchmark selection did not settle.");
      }
      const selected = c.state.select;
      const formats = optionsFor(["challengesubtype","classsize"]) || [{value:selected.challengeTemplateTypeId,label:""}];
      let equipment = optionsFor(["sortequipment","selectmetric"]) || [{value:selected.equipmentId,label:template.MetricEntry?.EquipmentId === 4 ? "Rower" : ""}];
      if (!equipment.length) throw Error("No eligible equipment was exposed.");
      let view=0;
      for (const f of formats) for (const eq of equipment) {
        const variant = {format:String(f.label || ""), equipment:String(eq.label || "")};
        viewLabel=["View "+(++view)+" of "+(formats.length*equipment.length),variant.format,variant.equipment].filter(Boolean).join(" · ");
        const q = {studioId, date:dateUS, challengeTemplateId:id, equipmentId:eq.value};
        if (!marathon) q.division = selected.division;
        if (selected.entryType) q.entryType = selected.entryType;
        if (f.value === "isOriginal") q.isOriginal = true;
        else if (template.ChallengeTemplateTypes?.length && f.value) q.challengeTemplateTypeId = f.value;
        try { await collect(q, variant); }
        catch (e) { errors.push([variant.format,variant.equipment,e.message].filter(Boolean).join(" · ")); return {parts,errors}; }
      }
    }
  } catch (e) { errors.push(e.message); }
  finally {
    const marker=document.documentElement.dataset;
    if (progressToken && marker.wrapReportToken===progressToken) {
      delete marker.wrapReportToken;
      delete marker.wrapReportStatus;
    }
  }
  return {parts,errors};
}
