"""Offline table viewer, no network dependencies."""
from pathlib import Path
import json,os,pandas as pd
R=Path(os.environ['R'])
def records(name):
 return pd.concat([pd.read_csv(R/p/(name+'.csv')) for p in ('340','203')]).to_json(orient='records',double_precision=10)
page="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Assay 선택과 활성 예측 · T014</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f6;color:#152e36;font:15px/1.6 'Malgun Gothic',sans-serif}
main{max-width:1200px;margin:auto;padding:34px 3.5%}h1{line-height:1.25;font-size:clamp(24px,4vw,38px);margin:10px 0}h2{font-size:20px;margin:26px 0 10px}
header{border-top:5px solid #007669;padding:20px 0 15px}small,footer{color:#47636b}small{letter-spacing:1px;font-weight:700}
section{background:white;border:1px solid #cedddd;border-radius:10px;overflow:auto}label{font-size:13px;font-weight:bold}select{font:inherit;background:white;border:1px solid #afc2c2;border-radius:5px;padding:7px;margin-left:5px}nav{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums;white-space:nowrap}td,th{text-align:right;padding:9px 12px;border-bottom:1px solid #e5eded}th{background:#e3ebeb;color:#29484c}td:first-child,th:first-child,td:nth-child(2),th:nth-child(2){text-align:left}
tr:hover{background:#f0f8f6}tr.hi{background:#e6f6f1;font-weight:700}.pos{color:#006b57}.neg{color:#9e441a}.bar{display:inline-block;width:96px;height:8px;background:#dde7ec;margin-right:10px;text-align:left}.bar i{display:block;background:#267b85;height:100%}p{max-width:86ch}footer{margin:22px 0}b{color:#006558}
</style><main><header><small>T014 &nbsp; / &nbsp; ChEMBL 37 · IC₅₀ &lt; 1,000 nM</small>
<h1>Assay 선택이 후보 순위를 개선했는가?</h1>
<p>같은 단백질에서 source 3개를 선택해 각 20행을 학습했다. 동일한 query에서 제안 방식과 각 기준선을 비교한다. AP는 높을수록 좋다.</p></header>
<nav><label>단백질<select id="protein"><option value="CHEMBL340">CYP3A4</option><option value="CHEMBL203">EGFR</option></select></label>
<label>Target 관측<select id="k"><option>0</option><option>32</option></select></label>
<label>평가 단위<select id="assay"></select></label><label>Seed<select id="seed"><option value="">평균</option><option>17</option><option>43</option><option>89</option></select></label></nav>
<h2 id="unit"></h2><p id="note"></p><section id="scores"></section>
<p>Δ는 제안 방식의 AP에서 해당 행의 AP를 뺀 값이다. 양수는 제안 방식이 우세하다는 뜻이다. BRICS 행만 추가 효과를 보도록 BRICS 포함 점수에서 기본 점수를 뺐다.</p>
<h2>Query 구성과 제안 방식의 seed별 AP</h2><section id="details"></section>
<footer>AP는 양성 또는 음성이 없는 query에서 계산하지 않았다. Macro AP는 유효 seed부터 평균한 후 유효 assay에 같은 가중치를 부여했다. Hits@20은 단일 클래스도 포함한다. 시간은 모델 학습과 예측의 평균이다. AssayMatch-local은 단백질별 source 데이터에서 다시 학습한 축소판이다. 공개 벤치마크와 직접 비교할 수 없다. 평가 단위별 변동과 원자료는 결과 CSV와 보고서에서 확인할 수 있다.</footer></main>
<script>
const raw=RAW_DATA,avg=AVG_DATA,macro=MACRO_DATA;
const el=id=>document.getElementById(id),val=id=>el(id).value;
const num=(x,n=4)=>x==null?'—':Number(x).toFixed(n);
const tags={activity:'제안 · 설명 + 활성',text:'설명만',shuffle:'활성 대응 셔플',molecules:'분자 구성',random:'무작위',pooled:'균등 pooled',target:'Target만',all:'전체 참고군'};
const table=(head,body)=>'<table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+body.join('')+'</tbody></table>';
const tr=(cells,hi=false)=>'<tr class="'+(hi?'hi':'')+'">'+cells.map(c=>'<td>'+c+'</td>').join('')+'</tr>';
function reset(){el('assay').innerHTML='<option value="">Macro</option>'+[...new Set(raw.filter(r=>r.protein===val('protein')).map(r=>r.assay))].sort().map(a=>'<option>'+a+'</option>').join('');render()}
function render(){
 const a=val('assay');el('seed').disabled=!a;if(!a)el('seed').value='';
 const s=val('seed'),filter=r=>r.protein===val('protein')&&r.k_target==+val('k')&&(!a||r.assay===a)&&(!s||r.seed==+s);
 const rows=(s?raw:a?avg:macro).filter(filter).sort((x,y)=>y.predictor.localeCompare(x.predictor)||(y.AP??-1)-(x.AP??-1));
 const details=raw.filter(r=>filter(r)&&r.selector==='activity'&&!r.subgraph&&r.predictor==='LR');
 el('unit').textContent=(a||'Macro')+' · k = '+val('k');
 el('note').textContent='AP 계산 가능 '+details.filter(r=>r.AP!=null).length+' / '+details.length+'개 조합. 각 행은 동일한 평가 후보를 사용한다.';
 el('scores').innerHTML=table(['모델','선택 방식','Source 행','AP','Δ AP','Hits@20','초'],rows.map(r=>{
 const ref=rows.find(t=>t.predictor===r.predictor&&t.selector==='activity'&&!t.subgraph);
 const diff=r.AP==null||ref.AP==null?null:(r.subgraph?-1:1)*(ref.AP-r.AP);
 const delta=(diff==null||ref===r)?'—':'<strong class="'+(diff>0?'pos':diff<0?'neg':'')+'">'+(diff>0?'+':'')+num(diff)+'</strong>';
 const bar=r.AP==null?'':'<span class="bar"><i style="width:'+r.AP*100+'%"></i></span>';
 return tr([r.predictor,(tags[r.selector]||r.selector)+(r.subgraph?' + BRICS':''),r.source_rows,bar+num(r.AP),delta,num(r.hits20,2),num(r.runtime_s,3)],ref===r)}));
 el('details').innerHTML=table(['Assay','Seed','Support active','Query active / 수','Active 비율','LR','LR + BRICS','Chemprop'],details.map(r=>{
 const group=raw.filter(t=>filter(t)&&t.assay===r.assay&&t.seed===r.seed&&t.selector==='activity');
 return tr([r.assay,r.seed,r.k_target?r.support_active:'숨김',r.query_active+' / '+r.query_n,num(r.active_ratio*100,2)+'%',num(r.AP),num(group.find(t=>t.subgraph).AP),num(group.find(t=>t.predictor==='Chemprop').AP)])}));
}
el('protein').onchange=reset;for(const id of ['assay','seed','k'])el(id).onchange=render;reset();
</script></html>"""
(R/'T014.html').write_text(page.replace('RAW_DATA',records('results')).replace('AVG_DATA',records('assay')).replace('MACRO_DATA',records('macro')))
