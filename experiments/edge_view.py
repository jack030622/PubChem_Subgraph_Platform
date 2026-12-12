"""Offline comparison tool with assay-macro means and paired differences."""
from edge_common import *
import pandas as pd
base=pd.read_csv(R/'scores.csv').rename(columns={'model':'key'})
base['family']='main'
aux=pd.read_csv(R/'aux_scores.csv').rename(columns={'method':'key'})
aux['family']='transfer'
x=pd.read_csv(R/'extra_scores.csv')
x['key']=x.selector
sel=x.family=='curve'
x.loc[sel,'key']=x.selector[sel]+'_'+x.b[sel].astype(str)
all_scores=pd.concat([base,aux,x]).groupby(['family','k','key','aid'])[['AP','hits20','EF1','ROC']].mean().round(7).reset_index()
meta=pd.read_csv(R/'assays.csv')
names={str(int(row.aid)):str(row['name']) for _,row in meta.iterrows() if row.role=='test'}
html="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>T015 · Assay 선택 비교</title>
<style>
body{margin:auto;max-width:1240px;font:15px/1.6 system-ui;color:#112740;background:#f4f6fa;padding:30px}
header{background:#102942;color:white;padding:24px 32px;border-radius:14px}
h1{font-size:27px;margin:4px 0}p{margin:6px 0}small{color:#a4e8d4;font-weight:700;letter-spacing:2px}
nav{display:flex;flex-wrap:wrap;gap:16px;margin:18px 0}label{font-size:13px;font-weight:bold}
select{display:block;margin:4px 0;padding:8px;border-radius:6px;border:1px solid #b2c3d3;font:inherit;color:#103254}
section{overflow:auto;background:white;border-radius:10px;max-height:64vh}
table{border-collapse:collapse;width:100%;text-align:right;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:8px 11px;border-bottom:1px solid #e0e9f2;white-space:nowrap}
th{background:#e6edf4;position:sticky;top:0;z-index:1}
td:first-child,th:first-child{position:sticky;left:0;text-align:left;background:#f1f5f9;font-weight:650}
th:first-child{z-index:2}td:nth-child(2){font-weight:bold}tr:hover{outline:2px solid #739cbe;outline-offset:-2px}
#hint{font-size:14px;color:#41586d;margin:13px 0}footer{margin-top:16px;color:#40526a;font-size:13px}
</style><header><small>T015 &nbsp; / &nbsp; PCBA &nbsp; / &nbsp; 8 ASSAYS</small><h1>어떤 assay를 고르면 예측이 좋아질까?</h1>
<p>각 열은 동일한 후보 16,384개에 대한 seed 평균입니다. Macro는 8개 assay를 같은 비중으로 평균합니다.</p></header>
<nav><label>비교군<select id="group"></select></label><label>학습 라벨 수<select id="budget"></select></label>
<label>지표<select id="metric"><option>AP</option><option>hits20</option><option>EF1</option><option>ROC</option></select></label>
<label>기준 방법<select id="ref"></select></label><label>셀 표시<select id="mode"><option>기준 대비 차이</option><option>절대값</option></select></label></nav>
<p id="hint"></p><section><table id="grid"></table></section>
<footer>초록은 개선, 주황은 하락입니다. 열 제목에 마우스를 올리면 assay 이름이 표시됩니다. 셀에는 반올림한 값이 표시됩니다.
<br>fusion은 MiniLM 순위 25%와 활성 연관 순위 75%입니다. all은 관측된 source 전체, pooled는 분자별 임의 추출, random은 assay별 임의 순서입니다.
<br>주 분석의 dev_winner는 두 조건 모두 all_lr입니다. 선택 과정에서는 학습 분자의 다른 assay 관측을 사용할 수 있습니다. 실제 결측 조합의 정답은 평가에 포함되지 않았습니다.</footer>
<script>
const data=DATA_HERE, names=NAMES_HERE, el=id=>document.getElementById(id);
const settings={
lr:['선택 방식 · Morgan + LR','fusion','assay 선택 방식만 바꿉니다. mask는 측정 여부만, positive는 양성 표시만 사용합니다.'],
curve:['분자당 source 수','all_14','끝 숫자는 허용한 개수입니다. 14는 관측된 값 전체이며 결측에 따라 달라집니다.'],
profile:['응답만 사용한 LR','fusion','분자 구조 없이 선택한 source의 활동과 관측 여부를 사용합니다.'],
augmented:['개발 평가로 고른 조합','all','selected는 4,096개에서 reliable, 32,768개에서 partial입니다. 동일한 구조 점수를 더합니다.'],
ssm:['SSM과 BRICS','neither','fusion + Morgan + LR 고정. ordinary는 일반 BRICS, directed는 SSM 패턴에 따른 BRICS, combined는 SSM과 directed의 결합입니다.'],
transfer:['학습 단계만 전이','target','seed 3개입니다. 예측할 때 다른 assay의 관측값과 관측 여부를 모두 숨깁니다.'],
main:['주 분석 전체','dev_winner','blend는 순위 앙상블, joint는 Chemprop 공동 모델, mpnn은 target 단독 D-MPNN입니다.']};
function fill(id,values,v){let a=el(id);a.replaceChildren();for(let t of values)a.add(new Option(id=='group'?settings[t][0]:t,t));if(values.includes(v))a.value=v}
function change(){let ks=[...new Set(data.filter(x=>x.family==el('group').value).map(x=>x.k))];fill('budget',ks,ks.includes(+el('budget').value)?+el('budget').value:ks.at(-1));pick()}
function rows(){return data.filter(x=>x.family==el('group').value&&x.k==el('budget').value)}
function pick(){fill('ref',[...new Set(rows().map(x=>x.key))],settings[el('group').value][1]);show()}
function show(){
 let group=el('group').value,m=el('metric').value, base=el('ref').value, delta=el('mode').selectedIndex==0;
 el('hint').textContent=settings[group][2];
 let d={};for(let r of rows()){(d[r.key]??={})[r.aid]=r[m]}
 let ids=Object.keys(names),avg=k=>ids.reduce((s,i)=>s+d[k][i],0)/ids.length;
 let grid=el('grid');grid.replaceChildren();let line=grid.insertRow();
 for(let k of ['방법','Macro','Δ Macro','개선 수',...ids]){let th=document.createElement('th');th.textContent=k;th.title=names[k]||'';line.appendChild(th)}
 function fmt(x,sign=false){return (sign&&x>0?'+':'')+x.toFixed(m=='AP'||m=='ROC'?4:2)}
 for(let k of Object.keys(d).sort((a,b)=>avg(b)-avg(a))){
 let row=grid.insertRow(),diff=avg(k)-avg(base);
 for(let x of [k,fmt(avg(k)),fmt(diff,true),ids.filter(i=>d[k][i]>d[base][i]).length+'/8'])row.insertCell().textContent=x;
 for(let i of ids){let td=row.insertCell(),x=d[k][i],v=x-d[base][i];td.textContent=fmt(delta?v:x,delta);
 td.title='방법 '+fmt(x)+' / 기준 '+fmt(d[base][i]);td.style.backgroundColor='rgba('+(v>0?'19,165,132':'248,142,63')+','+Math.min(.46,Math.sqrt(Math.abs(v)/(m=='hits20'||m=='EF1'?15:.5)))+')'}
 }}
fill('group',Object.keys(settings),'lr');el('group').onchange=change;el('budget').onchange=pick;for(let id of ['ref','metric','mode'])el(id).onchange=show;change();
</script></html>"""
(R/'Compare.html').write_text(html.replace('DATA_HERE',all_scores.to_json(orient='records')).replace('NAMES_HERE',json.dumps(names).replace('<','\\u003c')))

