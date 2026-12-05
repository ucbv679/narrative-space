from pathlib import Path
from itertools import combinations
import os,csv,json
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'work/matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.ticker import FuncFormatter
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir'])
rows=list(csv.DictReader((RUN/'frame_presence_visual_review.csv').open(encoding='utf-8-sig')))
meta=json.loads(Path(cfg['role_source']).read_text());font=FontProperties(fname='/System/Library/Fonts/PingFang.ttc')
roles=['A','B','C','D'];colors={k:tuple(x/255 for x in meta['roles'][k]['color_rgb']) for k in roles}
counts={k:sum(int(r[k+'_observed']) for r in rows) for k in roles}
edges=[{'role_1':a,'role_2':b,'observed_coframes_lower_bound':sum(int(r[a+'_observed'])*int(r[b+'_observed']) for r in rows)} for a,b in combinations(roles,2)]
with (RUN/'visually_observed_coframes.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(edges[0]));w.writeheader();w.writerows(edges)
with (RUN/'visually_observed_coframe_evidence.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['role_1','role_2','time_label','time_seconds','filename','additional_identity_uncertain','contact_sheet','cell_in_sheet'])
 for e in edges:
  for r in rows:
   if int(r[e['role_1']+'_observed']) and int(r[e['role_2']+'_observed']):w.writerow([e['role_1'],e['role_2'],r['time_label'],r['time_seconds'],r['filename'],r['additional_identity_uncertain'],r['evidence_contact_sheet'],r['cell_in_sheet']])
fig=plt.figure(figsize=(15,10))
fig.text(.05,.96,'The Hateful Eight | 04:30–22:00 | Character records from 525 sampled frames',fontproperties=font,fontsize=19)
fig.text(.05,.919,'Record recognisable roles using frame and shot context. Individual box positions require separate review.',fontproperties=font,fontsize=11,color='#555555')
ax=fig.add_axes([.12,.58,.78,.27])
for i,k in enumerate(roles):
 y=4-i;ts=[float(r['time_seconds']) for r in rows if r[k+'_observed']=='1']
 ax.axhline(y,color='#e6e6e6',lw=.7);ax.scatter(ts,[y]*len(ts),s=9,c=[colors[k]],zorder=3)
 ax.text(1335,y,f'at least {counts[k]} frames',fontproperties=font,fontsize=10,va='center')
unclear=[float(r['time_seconds']) for r in rows if r['additional_identity_uncertain']=='1']
ax.scatter(unclear,[0]*len(unclear),s=5,c='#888888',marker='|')
ax.set_yticks([4,3,2,1,0],['A  Military coat','B  Grey fur hat','C  Dark-fur-hat character','D  Driver','Other uncertain figures'])
for t in ax.get_yticklabels():t.set_fontproperties(font);t.set_fontsize(10)
ax.set_xticks([270,360,480,600,720,840,960,1080,1200,1320])
ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{int(x)//60:02d}:{int(x)%60:02d}'))
ax.set_xlim(250,1450);ax.set_ylim(-.45,4.5);ax.spines[['top','right','left']].set_visible(False);ax.tick_params(axis='y',length=0)
ax.set_title('Character presence timeline: each dot represents a sampled frame',fontproperties=font,fontsize=14,loc='left',pad=14)
ax.set_xlabel('Film time (mm:ss); continuous presence between samples is not inferred',fontproperties=font,fontsize=10)
net=fig.add_axes([.30,.07,.42,.40]);pos={'D':(0,1.1),'A':(0,.15),'B':(-.8,-.65),'C':(.8,-.65)}
maxval=max(e['observed_coframes_lower_bound'] for e in edges)
for e in edges:
 c=e['observed_coframes_lower_bound']
 if not c:continue
 x1,y1=pos[e['role_1']];x2,y2=pos[e['role_2']]
 net.plot([x1,x2],[y1,y2],color='#999999',lw=1+5*c/maxval,zorder=0)
 net.text((x1+x2)/2,(y1+y2)/2,f'≥{c} frames',fontproperties=font,ha='center',va='center',fontsize=11,bbox={'facecolor':'white','edgecolor':'none','pad':3})
for k,(x,y) in pos.items():
 net.scatter([x],[y],s=1450,color=[colors[k]],edgecolors='#444444',linewidths=.5,zorder=2)
 net.text(x,y,k,ha='center',va='center',fontsize=19,zorder=3)
net.set_xlim(-1.3,1.3);net.set_ylim(-1.1,1.5);net.set_aspect('equal');net.axis('off');net.set_title('Sampled co-presence: lower bounds for identifiable characters',fontproperties=font,fontsize=14,loc='left',pad=12)
fig.text(.05,.025,'Co-presence does not establish dialogue or emotional relationships. Small, occluded and uncertain figures remain unassigned. Dialogue analysis is deferred.',fontproperties=font,fontsize=10,color='#555555')
fig.savefig(RUN/'full_visual_timeline_and_coframes.png',dpi=180,facecolor='white');plt.close(fig)
print(json.dumps({'counts_lower_bound':counts,'coframes_lower_bound':edges},ensure_ascii=False,indent=2))
