"""Offline, read-only operational workbench generated from actual run evidence.

No synthetic agent states: every displayed node comes from the supplied JSON.
The output is a standalone HTML artifact with no CDN or network dependency.
"""

import argparse
import json
from pathlib import Path
from typing import Any

from .causal_graph import native_graph, normalize
from .event_journal import EventJournal
from .workbench_projection import project

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Execution Control | Agentic Systems</title>
<style>
:root{font:14px/1.45 Inter,Segoe UI,system-ui,sans-serif;color:#dce5f4;background:#0a101b}
*{box-sizing:border-box}body{margin:0}button,input,select{font:inherit}
button{cursor:pointer}button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid #8db9ff;outline-offset:2px}
.shell{min-height:100vh;display:grid;grid-template-rows:auto auto 1fr}
.topbar{padding:16px 24px;border-bottom:1px solid #2c3850;display:flex;align-items:center;justify-content:space-between;gap:16px;background:#101827}
.eyebrow{font-size:11px;letter-spacing:.11em;color:#84a3cd;text-transform:uppercase}
h1{font-size:20px;letter-spacing:-.03em;margin:2px 0 0}h2{font-size:14px;margin:0}
.state{border:1px solid #3d586f;border-radius:8px;padding:8px 13px;font-weight:650}
.state.pass{border-color:#26765c;color:#66dfb3}.state.failed{border-color:#963e55;color:#ffa2b1}
.summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;padding:18px 24px;background:#0b1220}
.metric{background:#151f30;border:1px solid #293b54;border-radius:10px;padding:14px 16px;min-width:0}
.metric label{display:block;font-size:10px;letter-spacing:.09em;text-transform:uppercase;color:#92a9c6;margin-bottom:7px}
.metric strong{font-size:15px;overflow-wrap:anywhere}
.main{padding:0 24px 24px;display:grid;grid-template-columns:minmax(0,1.7fr) minmax(340px,1fr);gap:14px;min-height:0}
.panel{background:#121b2a;border:1px solid #2a3950;border-radius:10px;overflow:hidden;min-width:0}
.panelhead{padding:17px 18px;border-bottom:1px solid #2a3950;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.muted{color:#94a6be;font-size:12px}.lanes{padding:18px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.lane{background:#0e1725;border:1px solid #2d405a;border-radius:9px;padding:14px;min-width:0}
.lane{cursor:pointer;text-align:left;color:inherit}.lane:hover,.lane:focus-visible{border-color:#6e9bd0;background:#192a40}.lane.active{border-color:#78b6ff;box-shadow:inset 0 0 0 1px #78b6ff}.lane h3{font-size:12px;color:#9bbbe6;margin:0 0 10px;text-transform:uppercase;letter-spacing:.08em}
.lane .value{font-size:15px;font-weight:650;overflow-wrap:anywhere}.lane small{display:block;color:#91a3be;margin-top:8px}
.arrow{display:none}.tools{display:flex;gap:9px;align-items:center;flex-wrap:wrap;padding:12px 18px;border-top:1px solid #26364b}
input,select{background:#0c1522;border:1px solid #3a4b65;color:#e5ecf8;padding:9px 10px;border-radius:7px}
input{min-width:180px;flex:1}
.eventwrap{max-height:540px;overflow:auto}
table{border-collapse:collapse;width:100%;table-layout:fixed}th{text-align:left;color:#9aacc4;background:#172438;position:sticky;top:0;font-size:11px;letter-spacing:.05em;padding:11px 12px}
td{border-top:1px solid #223148;padding:11px 12px;font-size:12px;vertical-align:top;overflow-wrap:anywhere}
th:nth-child(1){width:48px}th:nth-child(2){width:112px}th:nth-child(3){width:34%}th:nth-child(4){width:100px}
tr.event{cursor:pointer}tr.event:hover{background:#1b2c42}tr.event.selected{background:#1e3c58}
.tag{font-size:11px;color:#b9d5fc;text-transform:capitalize;white-space:nowrap}.time{font-variant-numeric:tabular-nums;color:#a8bad1}
.details{padding:20px}.details dl{margin:14px 0;display:grid;grid-template-columns:110px 1fr;gap:9px;font-size:12px}
dt{color:#95a9c4}dd{margin:0;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:420px;overflow:auto;background:#09111e;border:1px solid #2a3b54;padding:15px;border-radius:8px;font-size:12px;color:#c1d5f0}
.btn{background:#223b5b;border:1px solid #395d88;color:#e2efff;border-radius:7px;padding:7px 12px}
.stageflow{padding:12px 18px 18px;display:flex;flex-wrap:nowrap;overflow-x:auto;align-items:stretch;gap:8px;border-bottom:1px solid #26364b}
.stagebutton{border:1px solid #355070;background:#14273c;color:#dbeafa;padding:10px 13px;min-width:176px;max-width:260px;flex:0 0 auto;text-align:left;border-radius:8px}
.stagebutton:hover,.stagebutton.selected{border-color:#85b8fc;background:#233b58}
.stagebutton strong{display:block;font-size:12px;overflow-wrap:anywhere}
.stagebutton small{color:#98b3d2;display:block;margin-top:5px}
.flowconnector{align-self:center;color:#8caccb}
.detail-summary{margin:14px 0;padding:12px;border:1px solid #304765;border-radius:8px;background:#101e30}
.detail-summary div{font-size:12px;margin-bottom:6px;overflow-wrap:anywhere}
.raw-toggle{margin:10px 0}
.foot{padding:12px 24px;color:#859ab7;font-size:11px}
@media(max-width:1100px){.main{grid-template-columns:1fr}.details{min-height:200px}}
@media(max-width:640px){.summary{grid-template-columns:repeat(2,minmax(0,1fr));padding:12px}.main{padding:0 12px 12px}.lanes{grid-template-columns:1fr}.topbar{padding:14px}}
</style></head><body><div class="shell">
<header class="topbar"><div><div class="eyebrow">Recorded execution · read-only evidence</div><h1>Agent Execution Workbench</h1></div><div class="state" id="state"></div></header>
<section class="summary" id="summary"></section>
<main class="main">
<section class="panel"><div class="panelhead"><div><h2>Execution overview</h2><div class="muted">Agent stages and journal-backed tool activity</div></div><span class="muted" id="count"></span></div>
<div class="lanes" id="lanes"></div><div class="detail-summary" id="business-outcome" aria-label="Observed correction and publication"></div><div class="stageflow" id="lifecycle" aria-label="Observed operator lifecycle"></div><div class="stageflow" id="stageflow" aria-label="Recorded stage flow"></div>
<div class="tools"><input aria-label="Search recorded events" id="search" placeholder="Search event name, ID or payload"><select aria-label="Filter activity" id="filter"><option value="all">All activity</option><option value="engineering">Engineering</option><option value="catalog">Catalog</option><option value="system">Orchestration</option></select><button class="btn" id="clear">Clear</button></div>
<div class="tools"><button class="btn" id="operation-mode" aria-pressed="true">Paired operations</button><button class="btn" id="event-mode" aria-pressed="false">Native events</button><span class="muted">Tool pairs use actual parent-event references</span></div><div class="eventwrap"><table><thead><tr><th>#</th><th>Lane</th><th>Observed event</th><th>Parent ID</th><th>Duration / result</th></tr></thead><tbody id="events"></tbody></table></div>
</section>
<section class="panel"><div class="panelhead"><div><h2>Evidence inspector</h2><div class="muted">Select a recorded entry</div></div><button class="btn" id="copy">Copy JSON</button></div>
<div class="details"><h2 id="detail-title">Run overview</h2><div class="detail-summary" id="detail-summary"></div><dl id="metadata"></dl><button class="btn raw-toggle" id="raw-toggle" aria-expanded="false">Show raw evidence JSON</button><pre id="details" tabindex="0" hidden></pre></div></section>
</main><footer class="foot">Read-only snapshot. A reported outcome does not establish release authorization.</footer>
</div><script type="application/json" id="run-evidence">__EVIDENCE__</script>
<script>
"use strict";
const data=JSON.parse(document.getElementById("run-evidence").textContent);
const nodes=data.execution_graph?.nodes||[];
const view=data.operator_view||{lifecycle:[],operations:[],stages:[]};
const native=data.execution_graph?.schema_version===2;
const repair=data.engineering;
const status=String(data.state||"UNKNOWN");
document.querySelector(".eyebrow").textContent=!nodes.length?"No events · Not verified":native?"Journal chain checked · Report claims unverified":"Report only · Unverified · Order inferred";
document.querySelector(".panelhead .muted").textContent=native?"Recorded journal events":"Report entries in recorded order";
if(!native)document.getElementById("event-mode").textContent="Report entries";
const stateEl=document.getElementById("state");stateEl.textContent=nodes.length?"Reported · "+status:status;if(status==="FAILED")stateEl.classList.add("failed");
const summary=[["Run ID",data.run_id||"UNAVAILABLE"],["Reported execution",status],["Reported engineering",data.engineering?.status||"UNOBSERVED"],["Reported catalog",data.reported_blocker||data.catalog?.status||(data.catalog?.verified?"VERIFIED":"UNOBSERVED")]];
if(!data.catalog&&!data.reported_blocker){
 summary[3]=["Candidate ref",repair?.events?.find(e=>e.stage==="persistent_candidate")?.ref||"UNOBSERVED"];
}
for(const [name,value] of summary){const el=document.createElement("div");el.className="metric";const label=document.createElement("label");label.textContent=name;const strong=document.createElement("strong");strong.textContent=value;el.append(label,strong);document.getElementById("summary").append(el)}
const stages=data.stages||[];
const byId=new Map(nodes.map(n=>[n.id,n]));
function ancestorStage(n){let current=n,seen=new Set();while(current&&!seen.has(current.id)){seen.add(current.id);if(current.kind==="stage_started")return current;current=byId.get(current.parent_id)}return null}
function lane(n){if(!native&&n.label?.startsWith("engineering /"))return "engineering";const stage=ancestorStage(n);const name=String(stage?.observation?.name||n?.observation?.name||"").toLowerCase();if(name.includes("engineering"))return "engineering";if(name.includes("catalog"))return "catalog";return "system"}
const lanes=[["Reported engineering",data.engineering?.status||"UNOBSERVED","engineering"],["Reported catalog",data.reported_blocker||data.catalog?.status||(data.catalog?.verified?"VERIFIED":"UNOBSERVED"),"catalog"],["Orchestration",status,"system"]];
let laneFilter="all",stageFilter=null,activeId=null,shown=data;
const stageNodes=nodes.filter(n=>n.kind==="stage_started");
const stageFlow=document.getElementById("stageflow");
const lifecycleRoot=document.getElementById("lifecycle");
let operationsMode=view.operations.length>0;
document.getElementById("operation-mode").disabled=!operationsMode;
document.getElementById("operation-mode").setAttribute("aria-pressed",String(operationsMode));
document.getElementById("event-mode").setAttribute("aria-pressed",String(!operationsMode));
function selectNative(id){const node=byId.get(id);if(node){operationsMode=false;stageFilter=null;document.getElementById("filter").value="all";document.getElementById("event-mode").setAttribute("aria-pressed","true");document.getElementById("operation-mode").setAttribute("aria-pressed","false");inspect(node);render();}}
for(const phase of view.lifecycle){
 const button=document.createElement("button");button.type="button";button.className="stagebutton";
 const heading=document.createElement("strong");heading.textContent=phase.title;
 const state=document.createElement("small");state.textContent=phase.state;button.append(heading,state);
 button.addEventListener("click",()=>{if(phase.evidence){selectNative(phase.evidence)}else{document.getElementById("detail-title").textContent=phase.title;document.getElementById("detail-summary").textContent=phase.title+" · "+phase.state+" · "+(phase.source||"report");document.getElementById("details").textContent=JSON.stringify(phase,null,2)}});
 lifecycleRoot.append(button);if(phase.key!=="readback"){const arrow=document.createElement("span");arrow.className="flowconnector";arrow.textContent="→";arrow.title="Lifecycle presentation order, not a fabricated journal parent";lifecycleRoot.append(arrow)}
}
const outcome=document.getElementById("business-outcome");
if(!data.catalog){
 lifecycleRoot.hidden=true;
 lifecycleRoot.style.display="none";
 document.querySelector('option[value="catalog"]').remove();
 outcome.setAttribute("aria-label","Repair evidence");
 const approval=repair?.approved_digest;
 const digest=repair?.proposal_digest;
 const fields=[["Approval",approval?(digest===approval?"Matching digest reported":"Digest mismatch"):"Not observed"],["Proposal digest",digest],["Proposal",repair?.proposal]];
 for(const event of repair?.events||[]){
   if(event.diff)fields.push(["Diff",event.diff]);
   if(event.result)fields.push([event.stage,event.result]);
 }
 for(const [label,value] of fields){
   if(value==null)continue;
   const detail=document.createElement("details"),title=document.createElement("summary"),body=document.createElement("pre");
   title.textContent=label;
   body.textContent=typeof value==="string"?value:JSON.stringify(value,null,2);
   detail.open=label==="Approval";
   detail.append(title,body);outcome.append(detail);
 }
}else{
const findings=data.catalog?.before?.findings||[];
const observed=[["Decision",data.catalog?.decision?.action||"Unobserved"],["Publication",data.catalog?.writeback_performed?"Observed HTTP write":data.catalog?.effect_recovered?"Recovered and verified":data.catalog?.status||"Unobserved"],["Readback",data.catalog?.verified===true?"Verified":data.catalog?.verified===false?"Not verified":"Unobserved"],["Changes",findings.map(f=>String(f.sku)+": "+String(f.field)+" "+String(f.observed)+" → "+String(f.expected)).join("; ")||"No observed discrepancies"]];
for(const [label,value] of observed){const line=document.createElement("div");line.textContent=label+" · "+value;outcome.append(line)}
}
const laneRoot=document.getElementById("lanes");
for(const [name,value,key] of lanes){if(key==="catalog"&&!data.catalog)continue;const el=document.createElement("button");el.type="button";el.className="lane";el.dataset.lane=key;const title=document.createElement("h3");title.textContent=name;const body=document.createElement("div");body.className="value";body.textContent=value;const sub=document.createElement("small");sub.textContent=nodes.filter(n=>lane(n)===key).length+" entries";el.append(title,body,sub);el.addEventListener("click",()=>{laneFilter=laneFilter===key?"all":key;stageFilter=null;document.getElementById("filter").value=laneFilter;render();renderStageFlow()});laneRoot.append(el)}
function descendants(stage){return nodes.filter(n=>ancestorStage(n)?.id===stage.id)}
function renderStageFlow(){stageFlow.replaceChildren();if(!stageNodes.length){const x=document.createElement("span");x.className="muted";x.textContent="No journal stage boundaries recorded";stageFlow.append(x);return}stageNodes.forEach((stage,i)=>{const children=descendants(stage);const end=stageNodes[i+1]?.sequence??Infinity;const finished=nodes.find(n=>n.kind==="stage_completed"&&n.observation?.name===stage.observation?.name&&n.sequence>stage.sequence&&n.sequence<end);const failed=nodes.find(n=>n.kind==="stage_failed"&&n.observation?.name===stage.observation?.name&&n.sequence>stage.sequence&&n.sequence<end);const button=document.createElement("button");button.type="button";button.className="stagebutton";if(stageFilter===stage.id)button.classList.add("selected");const head=document.createElement("strong");head.textContent=(stage.observation?.name||"Unnamed observed stage").replaceAll("_"," ")+" · attempt "+stageNodes.slice(0,i+1).filter(x=>x.observation?.name===stage.observation?.name).length;const info=document.createElement("small");info.textContent=children.length+" child event(s) · "+(failed?"FAILED":finished?"COMPLETED":"STARTED");button.append(head,info);button.addEventListener("click",()=>{stageFilter=stageFilter===stage.id?null:stage.id;laneFilter="all";document.getElementById("filter").value="all";inspect(stage);render();renderStageFlow()});stageFlow.append(button);if(i<stageNodes.length-1){const arrow=document.createElement("span");arrow.className="flowconnector";arrow.textContent="→";arrow.title="Recorded chronological stage order only; click an event parent ID for causality";stageFlow.append(arrow)}})}
const inspector=document.getElementById("detail-summary"),raw=document.getElementById("details"),toggle=document.getElementById("raw-toggle");
function inspect(n){activeId=n?.id||null;shown=n||data;document.getElementById("detail-title").textContent=n?.label||"Run overview";const dl=document.getElementById("metadata");dl.replaceChildren();inspector.replaceChildren();const observation=n?.observation||{};const pairs=n?[["Event ID",n.id],["Parent event",n.parent_id||"Root"],["Observed lane",lane(n)],["Sequence",n.sequence],["Event kind",n.kind]]:[["Run ID",data.run_id],["Result",status],["Entries",nodes.length]];for(const [k,v] of pairs){const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=k;dd.textContent=String(v??"");dl.append(dt,dd)}const values=n?Object.entries(observation).filter(([k,v])=>v===null||["string","number","boolean"].includes(typeof v)).slice(0,10):[["Reported engineering",data.engineering?.status||"UNOBSERVED"],["Reported catalog",data.reported_blocker||data.catalog?.status||(data.catalog?.verified?"VERIFIED":"UNOBSERVED")],["Catalog approval",view.lifecycle?.find(x=>x.key==="approval")?.state||"NOT_OBSERVED"],["Publication",view.lifecycle?.find(x=>x.key==="publish")?.state||"NOT_OBSERVED"],["Readback",view.lifecycle?.find(x=>x.key==="readback")?.state||"NOT_OBSERVED"],["Paired operations",view.operations?.length||0],["Entries",nodes.length],["Stages",stages.length]];for(const [key,value] of values){const el=document.createElement("div");el.textContent=key.replaceAll("_"," ")+"  ·  "+String(value);inspector.append(el)}if(!values.length)inspector.textContent="No scalar observation fields recorded; open raw evidence for details.";raw.textContent=JSON.stringify(n?.observation||data,null,2);document.querySelectorAll("tr.event").forEach(tr=>tr.classList.toggle("selected",tr.dataset.id===activeId))}
function inspectOperation(op){
 shown=op;activeId=op.start_event;
 document.getElementById("detail-title").textContent=op.tool+" · "+op.state;
 const panel=document.getElementById("detail-summary");panel.replaceChildren();
 const details=[["Operation",op.tool],["Outcome",op.state],["Duration",op.duration_ms==null?"Not recorded":op.duration_ms+" ms"],["Result",op.result??"Not recorded"],["Input event",op.start_event],["Output event",op.end_event||"Not recorded"],["Causal parent",op.parent_event||"Root"]];
 for(const [k,v] of details){const line=document.createElement("div");line.textContent=k+" · "+v;panel.append(line)}for(const [label,id] of [["Inspect start event",op.start_event],["Inspect completion event",op.end_event],["Inspect causal parent",op.parent_event]]){if(!id||!byId.has(id))continue;const button=document.createElement("button");button.type="button";button.className="btn";button.style.margin="6px 6px 4px 0";button.textContent=label;button.addEventListener("click",()=>selectNative(id));panel.append(button)}
 document.getElementById("metadata").replaceChildren();
 document.getElementById("details").textContent=JSON.stringify({input:op.input,output:op.output},null,2);
 document.querySelectorAll("tr.event").forEach(tr=>tr.classList.toggle("selected",tr.dataset.id===op.id))
}
function render(){
 if(operationsMode){
  const q=document.getElementById("search").value.toLowerCase(),f=document.getElementById("filter").value;
  const body=document.getElementById("events");body.replaceChildren();let count=0;
  for(const op of view.operations){
   const stage=byId.get(op.stage_event),l=stage?lane(stage):"system";
   if(f!=="all"&&l!==f)continue;
   if(stageFilter&&op.stage_event!==stageFilter)continue;
   if(q&&!JSON.stringify(op).toLowerCase().includes(q))continue;
   count++;const tr=document.createElement("tr");tr.className="event";tr.dataset.id=op.id;
   const cells=[count,l,op.tool,op.parent_event?op.parent_event.slice(0,8):"Root",(op.duration_ms??"—")+" ms · "+op.state+(op.result!=null?" · "+op.result:"")];
   for(const v of cells){const td=document.createElement("td");td.textContent=String(v);tr.append(td)}
   tr.tabIndex=0;tr.addEventListener("click",()=>inspectOperation(op));tr.addEventListener("keydown",e=>{if(e.key==="Enter")inspectOperation(op)});body.append(tr)
  }
  document.getElementById("count").textContent=count+" of "+view.operations.length+" paired operations · "+nodes.length+" journal events";return
 }
 const q=document.getElementById("search").value.toLowerCase(),f=document.getElementById("filter").value;const target=document.getElementById("events");target.replaceChildren();let total=0;for(const n of nodes){const l=lane(n);if(f!=="all"&&l!==f)continue;if(stageFilter&&ancestorStage(n)?.id!==stageFilter&&n.id!==stageFilter)continue;if(q&&!JSON.stringify(n).toLowerCase().includes(q))continue;total++;const tr=document.createElement("tr");tr.className="event";tr.dataset.id=n.id;const parent=byId.get(n.parent_id);const duration=n.observation?.duration_ms??n.observation?.elapsed_ms??n.observation?.latency_ms;const result=n.observation?.status??n.observation?.outcome??n.observation?.error_type??"";const fields=[n.sequence,l,String(native?n.kind:n.label).replaceAll("_"," ")+(n.observation?.name?" · "+String(n.observation.name).replaceAll("_"," "):""),n.parent_id?n.parent_id.slice(0,8):"Root",(duration!==undefined?duration+" ms":"")+(result?" · "+result:"")];fields.forEach((v,i)=>{const td=document.createElement("td");td.textContent=String(v);if(i===1)td.className="tag";if(i===4)td.className="time";if(i===3&&parent){td.title="Select recorded causal parent";td.style.cursor="pointer";td.addEventListener("click",e=>{e.stopPropagation();stageFilter=null;document.getElementById("filter").value="all";inspect(parent);render();renderStageFlow();document.querySelector('tr.event.selected')?.scrollIntoView({block:"nearest"})})}tr.append(td)});tr.tabIndex=0;tr.addEventListener("click",()=>inspect(n));tr.addEventListener("keydown",e=>{if(e.key==="Enter")inspect(n)});target.append(tr)}document.getElementById("count").textContent=total+" of "+nodes.length+" recorded events";document.querySelectorAll(".lane").forEach(el=>el.classList.toggle("active",el.dataset.lane===f));if(activeId)document.querySelectorAll("tr.event").forEach(tr=>tr.classList.toggle("selected",tr.dataset.id===activeId))}
toggle.addEventListener("click",()=>{raw.hidden=!raw.hidden;toggle.setAttribute("aria-expanded",String(!raw.hidden));toggle.textContent=raw.hidden?"Show raw evidence JSON":"Hide raw evidence JSON"});
document.getElementById("operation-mode").addEventListener("click",()=>{operationsMode=true;render();document.getElementById("operation-mode").setAttribute("aria-pressed","true");document.getElementById("event-mode").setAttribute("aria-pressed","false")});
document.getElementById("event-mode").addEventListener("click",()=>{operationsMode=false;render();document.getElementById("event-mode").setAttribute("aria-pressed","true");document.getElementById("operation-mode").setAttribute("aria-pressed","false")});
document.getElementById("search").addEventListener("input",render);document.getElementById("filter").addEventListener("change",render);document.getElementById("clear").addEventListener("click",()=>{laneFilter="all";stageFilter=null;renderStageFlow();document.getElementById("search").value="";document.getElementById("filter").value="all";render()});
document.getElementById("copy").addEventListener("click",()=>{const value=JSON.stringify(shown?.observation||shown,null,2);if(navigator.clipboard?.writeText)navigator.clipboard.writeText(value).catch(()=>{});else{const t=document.createElement("textarea");t.value=value;document.body.append(t);t.select();document.execCommand("copy");t.remove()}});
inspect(null);renderStageFlow();render();
</script></body></html>"""


def prepare(evidence: dict[str, Any], journal_path: Path) -> dict[str, Any]:
    """Project observed data only. Report fields are never independently qualified."""
    if not isinstance(evidence, dict):
        raise ValueError("run report must be an object")
    run = evidence.get("run_id")
    if not isinstance(run, str) or not run.strip():
        raise ValueError("run report lacks run_id")
    if "events" in evidence and "engineering" not in evidence:
        evidence = {
            "run_id": run,
            "state": evidence.get("status"),
            "engineering": evidence,
        }
    if journal_path.is_file():
        events = EventJournal.verified_read(journal_path, run)
        graph = native_graph(run, events)
    else:
        graph = normalize(evidence)
        if len(graph["nodes"]) == 1:
            # A derived run header alone is not an event.
            graph["nodes"] = []
    if not graph["nodes"]:
        return {
            "run_id": run,
            "state": "NOT VERIFIED",
            "execution_graph": graph,
            "reported_blocker": (evidence.get("catalog") or {}).get("status")
            if evidence.get("state") == "BLOCKED_CATALOG"
            else None,
        }
    evidence["execution_graph"] = graph
    evidence["operator_view"] = project(evidence, graph)
    return evidence


def build(report: str | Path | None, output: str | Path) -> Path:
    """Write an offline viewer or an explicit empty state when no input is supplied."""
    destination = Path(output)
    if destination.suffix.lower() != ".html" or destination.is_symlink():
        raise ValueError("output must be a regular .html path")
    if report is None:
        page = """<!doctype html><html lang="en"><meta charset="utf-8">
        <title>Agent Execution Workbench</title><h1>Not verified</h1>
        <p>No run evidence supplied. Export a report to inspect recorded events.</p></html>"""
    else:
        source = Path(report)
        journal = source.with_suffix(".events.sqlite3")
        if destination.exists() and any(
            item.exists() and destination.samefile(item) for item in (source, journal)
        ):
            raise ValueError("output would overwrite input evidence")
        data = prepare(json.loads(source.read_text(encoding="utf-8")), journal)
        payload = (
            json.dumps(data, ensure_ascii=True)
            .replace("<", r"\u003c")
            .replace(">", r"\u003e")
            .replace("&", r"\u0026")
        )
        page = PAGE.replace("__EVIDENCE__", payload)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(page, encoding="utf-8")
    return destination


def main() -> None:
    """Export a local workbench snapshot."""
    p = argparse.ArgumentParser()
    p.add_argument("--report", help="Run JSON. Omit for an empty workbench.")
    p.add_argument("--output", required=True)
    args = p.parse_args()
    result = build(args.report, args.output)
    print(json.dumps({"workbench": str(result), "input": args.report}))


if __name__ == "__main__":
    main()
