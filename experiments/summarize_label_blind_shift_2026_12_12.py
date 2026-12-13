import pandas as pd
p='experiments/label_blind_shift_2026_12_12_'
d=pd.read_csv(p+'results.csv'); d['rate']=100*d.allow/d.n
assert len(d)==30*13*7*9
assert not d.duplicated(['rep','family','magnitude','policy','group']).any()
a=d[d.group.isin(['safe','unsafe'])].pivot(index=['rep','family','magnitude','policy'],columns='group',values='rate').reset_index()
means=a.groupby(['family','magnitude','policy'])[['safe','unsafe']].mean();
for f,m in [('clean',0.),('combined',1.5),('down',1.5),('up',1.5),('attenuate',1.5)]:
 print(f,m); print(means.xs((f,m),level=['family','magnitude']).round(3).to_string())
worst=a.groupby(['rep','policy']).agg(min_safe=('safe','min'),max_unsafe=('unsafe','max')).reset_index(); print('worst means',worst.groupby('policy')[['min_safe','max_unsafe']].mean().round(3))
contrasts=[]
for (f,m),g in a.groupby(['family','magnitude']):
 b=g.pivot(index='rep',columns='policy',values=['safe','unsafe'])
 for model,base in [('F0.03','NN'),('F0.05','NN'),('AUG','LR'),('ROB','AUG')]:
  dif=b.xs(model,level=1,axis=1)-b.xs(base,level=1,axis=1)
  for cl in ['safe','unsafe']:
   v=dif[cl]; contrasts.append([f,m,model,base,cl,len(v),v.mean(),v.std(ddof=1)/len(v)**.5])
   if (f,m) in [('clean',0.),('combined',1.5)]: print(f,m,model,base,cl,round(v.mean(),3),round(v.std(ddof=1)/len(v)**.5,3))
means.to_csv(p+'summary.csv');worst.to_csv(p+'worst.csv',index=False)
pd.DataFrame(contrasts,columns=['family','magnitude','policy','baseline','group','reps','mean_delta_pp','mcse_pp']).to_csv(p+'contrasts.csv',index=False)
