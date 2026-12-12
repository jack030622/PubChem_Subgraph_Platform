"""Build compact Korean protocol and measured outcome tables."""
from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,os,re,sys
R=Path(os.environ['R'])
def fmt(x):
 if pd.isna(x):return '—'
 if isinstance(x,float):return f'{x:.4f}'
 return str(x)
def table(df):
 lines=['| '+' | '.join(df.columns)+' |','|'+'---|'*len(df.columns)]
 lines.extend('| '+' | '.join(fmt(x) for x in row)+' |' for row in df.itertuples(index=False,name=None))
 return '\n'.join(lines)
def protein_report(p):
 d=R/p
 m=pd.read_csv(d/'roles.csv');a=pd.read_csv(d/'audit.csv');z=pd.read_csv(d/'observations.csv')
 r=pd.read_csv(d/'results.csv');v=pd.read_csv(d/'macro.csv');b=pd.read_csv(d/'deltas.csv')
 t=r.query("selector=='activity' and predictor=='LR' and not subgraph and k_target==32").sort_values(['assay','seed'])
 name={'340':'CYP3A4','203':'EGFR'}[p]
 s=m[m.role=='source'];dv=m[m.role=='dev']
 art=json.loads((d/'manifest.json').read_text())
 weights=json.loads((d/'weights.json').read_text())
 times=[float(re.search(r'COMPLETE ([\d.]+)',(R/f'trak{p}-{seed}.log').read_text()).group(1)) for seed in (17,43,89)]
 lines=[f'## {name} · CHEMBL{p}',f'ChEMBL 37 API에서 {len(a):,}행을 받았다. 정제 후 {len(z):,}개 관측과 {z.mol.nunique():,}개 표준 구조가 남았다. 20행 이상인 assay는 {(m.n>=20).sum()}개였다. 이 중 source {len(s)}개에 {int(s.n.sum()):,}행이 있어 각 20개씩 {20*len(s)}행을 추출했다. 일반 비교는 그중 60행, 전체 참고군은 {len(s)*20}행을 사용했다.',
 '원자료의 배타적 판정은 '+', '.join(f'{k} {v:,}행' for k,v in a.reason.value_counts().items())+f'이다. 기준을 통과한 행 중 {int(z.n.sum()-len(z))}개 중복을 합쳤다. 충돌은 {a[a.reason=="conflict"].groupby(["a","mol"]).ngroups}개 분자–assay 쌍에서 발생했다.',
 'Assay별 배정은 '+', '.join(f'{k} {v:,}개' for k,v in m.role.value_counts().items())+'이다.',
 '### 분할과 라벨 수',
 table(m[m.role.isin(['test','dev'])][['a','doc','role','raw','n']].astype({'n':int}).rename(columns=dict(a='Assay',doc='문헌',role='역할',raw='원본',n='정제 후'))),
 table(t[['assay','seed','support_active','query_n','query_active','active_ratio']].rename(columns=dict(assay='Assay',seed='Seed',support_active='예약 active / 32',query_n='Query 수',query_active='Query active',active_ratio='Active 비율'))),
 f'평가 가능한 assay–seed 조합은 {t.AP.notna().sum()}/9개였다. 예약한 32개에 active가 없는 경우는 {(t.support_active==0).sum()}개였다. k=0에서는 예약한 관측을 사용하지 않았다. 평가 조합별 source와 query의 동일 분자 수는 최대 {r.overlap_mol.max()}개였고, 공통 Murcko scaffold 수는 최대 {r.shared_scaffolds.max()}개였다.',
 f'development에서 선택한 activity 가중치는 k=0에서 {weights["0"]}, k=32에서 {weights["32"]}였다. 가중치당 이진 클래스가 모두 있는 development 조합은 {pd.read_csv(d/"dev.csv").ap.notna().sum()//6}/6개였다.',
 '### Macro AP와 상위 20개 hit 수',
 'AP는 seed 평균을 먼저 낸 뒤 유효 assay끼리 같은 가중치로 평균했다. Hit 수는 active가 0인 query도 포함한다. 초 단위 시간은 모델 학습과 예측의 평균이다.']
 v['방법']=v.selector+np.where(v.subgraph,' + BRICS','')
 lines.append(table(v[['k_target','predictor','방법','source_rows','AP','hits20','runtime_s','valid']].rename(columns=dict(k_target='k',predictor='모델',source_rows='Source 행',AP='Macro AP',hits20='Hits@20',runtime_s='시간(초)',valid='유효 assay'))))
 lines.extend(['### Assay별 AP 차이','activity-X는 제안 방식에서 X를 뺀 값이다. BRICS-activity는 같은 학습 표본에 공유 BRICS 관계를 추가한 효과다. 음수는 성능 하락이며 —는 평가 불가다.'])
 wide=b.pivot(index=['k_target','predictor','comparison'],columns='assay',values='delta')
 wide['Macro Δ']=wide.mean(axis=1);lines.append(table(wide.reset_index().rename(columns=dict(k_target='k',predictor='모델',comparison='비교'))))
 lines+=[f'최종 Chemprop 학습·예측 누적 {r[r.predictor=="Chemprop"].runtime_s.sum():.1f}초. 저자 방식의 source 전용 체크포인트 학습·TRAK·투영은 seed 순서대로 '+', '.join(f'{x:.1f}초' for x in times)+'가 걸렸다. 이 값은 병렬 실행의 경과 시간과 다르다.',
 'Split ID '+art['split_id'],'Raw SHA-256 목록의 SHA-256 '+art['input_artifact_ids'][0],'완료 manifest SHA-256 '+hashlib.sha256((d/'manifest.json').read_bytes()).hexdigest()]
 return '\n\n'.join(lines)
for p in sys.argv[1:]:
 (R/f'{p}.md').write_text(protein_report(p)+'\n')
