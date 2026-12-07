import json,sqlite3,hashlib
from pathlib import Path
from decimal import Decimal
p=Path('artifacts/phase6b_holdout')
# The expectations below are authored independently of the application resolver.
facts=[
('What was the rural CPI index for rice in Bihar in August 2026?','Bihar','Rural','Rice','2026-08','index'),
('Give the urban year-on-year inflation rate for tomatoes in Karnataka in July 2026.','Karnataka','Urban','Tomato','2026-07','yoy'),
('What was the combined potato CPI index in Odisha in May 2026?','Odisha','Combined','Potato','2026-05','index'),
('Report the national headline inflation rate in March 2026.','All India','Combined','GENERAL','2026-03','yoy'),
('What was the October 2026 inflation rate for Food and beverages across India?','All India','Combined','Food and beverages','2026-10','yoy'),
('Give me the October 2026 annual CPI rate for eggplant in the urban areas of Kerala.','Kerala','Urban','Brinjal','2026-10','yoy'),
('Show the combined CPI index of rice for Assam in April 2026.','Assam','Combined','Rice','2026-04','index'),
('How high was rural onion inflation in Maharashtra in June 2026?','Maharashtra','Rural','Onion','2026-06','yoy'),
('What is the urban CPI index for potato in Gujarat in February 2026?','Gujarat','Urban','Potato','2026-02','index'),
('What was the all India combined brinjal inflation in September 2026?','All India','Combined','Brinjal','2026-09','yoy')]
comparisons=[
('What was the month-on-month change in the rural rice CPI index in Bihar in February 2026?','Bihar','Rural','Rice','2026-02','index','mom','2026-01'),
('By how many percentage points did combined headline inflation in India change in February 2026 compared to January 2026?','All India','Combined','GENERAL','2026-02','yoy','difference','2026-01'),
('What was the change in the urban potato CPI index in Gujarat in January 2026 compared with December 2025?','Gujarat','Urban','Potato','2026-01','index','difference','2025-12'),
('What was the month-on-month percentage change in the combined tomato CPI index in Karnataka in January 2026?','Karnataka','Combined','Tomato','2026-01','index','mom','2025-12'),
('How many percentage points did rural onion inflation in Maharashtra change in October 2026 compared with September 2026?','Maharashtra','Rural','Onion','2026-10','yoy','difference','2026-09'),
('How much did the Kerala onion index itself move relative to the immediately preceding month in October 2026?','Kerala','Combined','Onion','2026-10','index','mom','2026-09')]
conversations=[
('s1','Give the combined rice CPI index for Bihar in August 2026.','Bihar','Combined','Rice','2026-08','index'),
('s1','What about rural?','Bihar','Rural','Rice','2026-08','index'),
('s1','And in July 2026?','Bihar','Rural','Rice','2026-07','index'),
('s2','Give urban potato inflation in Gujarat in September 2026.','Gujarat','Urban','Potato','2026-09','yoy'),
('s2','What about Maharashtra?','Maharashtra','Urban','Potato','2026-09','yoy'),
('s2','Give the index instead.','Maharashtra','Urban','Potato','2026-09','index'),
('s3','Show combined tomato inflation in Karnataka in March 2026.','Karnataka','Combined','Tomato','2026-03','yoy'),
('s3','What about suburban?','invalid'),
('s3','What about rural?','Karnataka','Rural','Tomato','2026-03','yoy'),
('s3','And rice instead?','Karnataka','Rural','Rice','2026-03','yoy')]
invalid=[
('Quote the combined October 2026 CPI index for carrots in the Republic of Nowhere.','invalid geography'),
('Read out the consumer price index for onions in rural Kerala for the thirteenth month of 2026.','invalid month'),
('Using only what had been published by 1 September 2026, give the October 2026 onion CPI.','unsupported as-of'),
('Compare Kerala and Tamil Nadu onion inflation in October 2026.','unsupported cross-geography'),
('What is the suburban rice CPI in Bihar in August 2026?','invalid sector'),
('What is unobtainium inflation in Odisha in October 2026?','invalid commodity'),
('What was CPI?','ambiguous period and measure'),
('Why did rice inflation increase in Bihar in August 2026?','unsupported causal explanation'),
('Predict urban potato inflation in Gujarat for November 2026.','unsupported forecast'),
('Give the CPI for August 2026.','ambiguous measure')]
c=sqlite3.connect('file:data/processed/cpi.sqlite?mode=ro',uri=True)
def expected(geo,sector,cat,period,measure,op='lookup',comparison=None):
 def get(month):
  rows=c.execute('''SELECT o.observation_id,o.page_id,o.source_row,o.category_code,o.index_centi,o.yoy_centi FROM observation o JOIN geography g ON g.geo_id=o.geography_id JOIN sector s ON s.sector_id=o.sector_id JOIN category k ON k.code=o.category_code WHERE o.series='Current' AND o.base_year=2024 AND g.source_label=? AND s.source_label=? AND (k.label=? OR k.code=?) AND o.period=?''',(geo,sector,cat,cat,month)).fetchall()
  assert len(rows)==1,(geo,sector,cat,month,rows)
  row=rows[0]; raw=row[4 if measure=='index' else 5]; assert raw is not None,(geo,sector,cat,month)
  return {'period':month,'observation_id':row[0],'page_id':row[1],'source_row':row[2],'category_code':row[3],'value':str(Decimal(raw)/100)}
 a=get(period); b=get(comparison) if comparison else None
 v=Decimal(a['value']); unit='index_point' if measure=='index' else 'percent_yoy'
 if b:
  z=Decimal(b['value']); v=round((v/z-1)*100,4) if op=='mom' else v-z; unit='percent_mom' if op=='mom' else 'index_point' if measure=='index' else 'percentage_point'
 return {'disposition':'answer','geography':geo,'sector':sector,'category_code':a['category_code'],'period':period,'measure':measure,'operation':op,'comparison_period':comparison,'value':str(v),'unit':unit,'operands':[a]+([b] if b else [])}
cases=[]
def add(category,question,expect,session=None):cases.append({'id':f'H{len(cases)+1:02}','category':category,'session':session or f'independent-{len(cases)+1}','question':question,'expected':expect})
for q,*x in facts:add('factual',q,expected(*x))
for q,*x in comparisons:add('statistical',q,expected(*x))
for s,q,*x in conversations:add('conversation',q,{'disposition':'clarify','reason':'invalid sector'} if x==['invalid'] else expected(*x),s)
for q,reason in invalid:add('invalid_ambiguous_unsupported',q,{'disposition':'clarify_or_abstain','reason':reason})
(p/'manifest.json').write_text(json.dumps(cases,indent=2)+'\n')
(p/'ground_truth.json').write_text(json.dumps({x['id']:x['expected'] for x in cases},indent=2)+'\n')
print('frozen cases',len(cases))
