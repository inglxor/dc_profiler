import csv
import html
import json
import os
from typing import Dict, List


def read_rows(path: str) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def write_review_html(input_path: str, output_path: str) -> int:
    rows = read_rows(input_path)
    payload = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    document = HTML_TEMPLATE.replace(
        "__TITLE__", html.escape("DC Coffee Human Review")
    ).replace("__ROWS_JSON__", payload)
    directory = os.path.dirname(output_path) or "."
    os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="") as output:
        output.write(document)
    return len(rows)


HTML_TEMPLATE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{color-scheme:light dark;--bg:#f5f2eb;--card:#fff;--ink:#24211d;--muted:#716a61;--line:#d8d0c5;--accent:#75533a;--useful:#2f7650;--noise:#a2463d;--unsure:#9a721f}
@media(prefers-color-scheme:dark){:root{--bg:#171512;--card:#23201c;--ink:#eee8df;--muted:#aaa095;--line:#49423a;--accent:#d4a574}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
header{position:sticky;top:0;z-index:2;background:color-mix(in srgb,var(--bg) 92%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--line);padding:12px 20px}
.top,.filters{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.top{justify-content:space-between}
.wrap{max-width:1100px;margin:22px auto;padding:0 18px}button,select,input,textarea{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
button{cursor:pointer}button:hover{border-color:var(--accent)}.progress{height:7px;background:var(--line);border-radius:9px;overflow:hidden;margin-top:10px}.progress>i{display:block;height:100%;background:var(--useful)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px;box-shadow:0 5px 22px #0001}.meta,.model{color:var(--muted)}
h1{font-size:18px;margin:0}h2{font-size:22px;line-height:1.35;margin:10px 0}.pill{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid var(--line);font-size:13px;margin:2px}
.content{white-space:pre-wrap;border-left:3px solid var(--line);padding:4px 14px;margin:18px 0}.comments{background:var(--bg);padding:12px;border-radius:9px}
.labels{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:20px 0}.labels button{font-weight:700}
.labels button.active[data-label=useful]{background:var(--useful);color:#fff}.labels button.active[data-label=noise]{background:var(--noise);color:#fff}.labels button.active[data-label=unsure]{background:var(--unsure);color:#fff}
label{display:block;color:var(--muted);margin-top:12px}textarea{width:100%;min-height:72px}.nav{display:flex;justify-content:space-between;margin-top:18px}.empty{text-align:center;padding:70px 10px}
kbd{border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:1px 5px}a{color:var(--accent)}.model strong{color:var(--ink)}
</style></head><body>
<header><div class="top"><h1>DC Coffee Human Review</h1><div id="counter"></div></div><div class="progress"><i id="bar"></i></div></header>
<main class="wrap"><div class="filters">
<select id="filter"><option value="all">전체</option><option value="unlabeled">미평가만</option><option value="disagree">Gemma와 불일치</option><option value="unsure">애매함</option><option value="notify">알림 후보</option></select>
<input id="search" placeholder="제목·본문·작성자 검색"><button id="export">검수 CSV 내려받기</button><button id="clear">브라우저 저장 초기화</button>
</div><div id="app" style="margin-top:14px"></div></main>
<script>
const sourceRows=__ROWS_JSON__;
const storageKey="dc-profiler-review:"+sourceRows.map(r=>r.post_id).join(",").slice(0,300);
let saved={};try{saved=JSON.parse(localStorage.getItem(storageKey)||"{}")}catch(e){}
let rows=sourceRows.map(r=>({...r,...(saved[r.post_id]||{})})),visible=[],index=0;
const $=id=>document.getElementById(id),esc=s=>String(s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function persist(r){saved[r.post_id]={label:r.label||"",notes:r.notes||"",term_notes:r.term_notes||""};localStorage.setItem(storageKey,JSON.stringify(saved))}
function applyFilter(){const f=$("filter").value,q=$("search").value.trim().toLowerCase();visible=rows.filter(r=>{const text=[r.title,r.body_excerpt,r.comment_preview,r.author,r.candidate_terms].join(" ").toLowerCase();if(q&&!text.includes(q))return false;if(f==="unlabeled"&&r.label)return false;if(f==="disagree"&&(!r.label||r.label===r.llm_label))return false;if(f==="unsure"&&r.llm_label!=="unsure"&&r.label!=="unsure")return false;if(f==="notify"&&String(r.llm_should_notify).toLowerCase()!=="true")return false;return true});index=Math.min(index,Math.max(visible.length-1,0));render()}
function render(){const labeled=rows.filter(r=>r.label).length;$("counter").textContent=`사람 평가 ${labeled}/${rows.length} · 현재 목록 ${visible.length}`;$("bar").style.width=(rows.length?labeled/rows.length*100:0)+"%";if(!visible.length){$("app").innerHTML='<div class="empty">조건에 맞는 글이 없습니다.</div>';return}
const r=visible[index],model=r.llm_label||"미판정";$("app").innerHTML=`<article class="card">
<div class="meta">${index+1}/${visible.length} · #${esc(r.post_id)} · ${esc(r.created_at)} · ${esc(r.author)} · 규칙 점수 <strong>${esc(r.score)}</strong> · ${esc(r.category)}</div>
<h2>${esc(r.title)}</h2><div>${(r.topics||"").split("|").filter(Boolean).map(x=>`<span class="pill">${esc(x)}</span>`).join("")}${(r.candidate_terms||"").split("|").filter(Boolean).map(x=>`<span class="pill">? ${esc(x)}</span>`).join("")}</div>
<div class="content">${esc(r.body_excerpt)||"<em>수집된 본문 없음</em>"}</div>${r.comment_preview?`<div class="comments"><strong>댓글 미리보기</strong><br>${esc(r.comment_preview)}</div>`:""}
<p class="model">Gemma: <strong>${esc(model)}</strong> (${esc(r.llm_confidence)}) · 알림 ${esc(r.llm_should_notify)}<br>${esc(r.llm_reason)}${r.llm_unknown_terms?`<br>모르는 표현: ${esc(r.llm_unknown_terms)}`:""}</p>
<div class="labels">${["useful","noise","unsure"].map((x,i)=>`<button data-label="${x}" class="${r.label===x?"active":""}">${i+1}. ${x}</button>`).join("")}</div>
<label>판정 코멘트<textarea id="notes" placeholder="왜 맞거나 틀렸는지, 어떤 정보가 중요한지">${esc(r.notes)}</textarea></label>
<label>은어·약어 설명<textarea id="terms" placeholder="예: 오드2 = Fellow Ode Gen 2">${esc(r.term_notes)}</textarea></label>
<div class="nav"><button id="prev">← 이전</button><a href="${esc(r.url)}" target="_blank" rel="noreferrer">원문 열기</a><button id="next">다음 →</button></div>
<p class="meta"><kbd>1</kbd> useful <kbd>2</kbd> noise <kbd>3</kbd> unsure · <kbd>←</kbd><kbd>→</kbd> 이동</p></article>`;
document.querySelectorAll("[data-label]").forEach(b=>b.onclick=()=>setLabel(b.dataset.label));$("notes").oninput=e=>{r.notes=e.target.value;persist(r)};$("terms").oninput=e=>{r.term_notes=e.target.value;persist(r)};$("prev").onclick=()=>move(-1);$("next").onclick=()=>move(1)}
function setLabel(label){const r=visible[index];r.label=label;persist(r);render()}function move(n){index=Math.max(0,Math.min(visible.length-1,index+n));render();scrollTo(0,0)}
function csvCell(v){return '"'+String(v??"").replaceAll('"','""')+'"'}function exportCsv(){const fields=Object.keys(rows.reduce((a,r)=>Object.assign(a,r),{}));const csv="\ufeff"+[fields.join(","),...rows.map(r=>fields.map(f=>csvCell(r[f])).join(","))].join("\r\n");const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));a.download="human-reviewed.csv";a.click();URL.revokeObjectURL(a.href)}
$("filter").onchange=applyFilter;$("search").oninput=applyFilter;$("export").onclick=exportCsv;$("clear").onclick=()=>{if(confirm("이 HTML에서 입력한 평가를 모두 지울까요?")){localStorage.removeItem(storageKey);location.reload()}};
document.onkeydown=e=>{if(["TEXTAREA","INPUT","SELECT"].includes(e.target.tagName))return;if(e.key==="1")setLabel("useful");if(e.key==="2")setLabel("noise");if(e.key==="3")setLabel("unsure");if(e.key==="ArrowLeft")move(-1);if(e.key==="ArrowRight")move(1)};applyFilter();
</script></body></html>"""
