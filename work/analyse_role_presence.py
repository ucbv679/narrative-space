from pathlib import Path
from datetime import datetime
from itertools import combinations
import os,json,csv
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'work/matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.ticker import FuncFormatter

SOURCE=ROOT/'outputs/\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_20261102_201108'
MATRIX_PATH=SOURCE/'role_presence_matrix.csv'
meta=json.loads((SOURCE/'role_map.json').read_text())
rows=list(csv.DictReader(MATRIX_PATH.open(encoding='utf-8-sig')))
roles=['A','B','C','D']
counts={k:sum(int(r[k]) for r in rows) for k in roles}
edges=[{'role_1':a,'role_2':b,'sampled_coframes':sum(int(r[a])*int(r[b]) for r in rows)} for a,b in combinations(roles,2)]
RUN=ROOT/'outputs'/('\u516b\u6076\u4eba_\u89d2\u8272\u65f6\u95f4\u7ebf\u4e0e\u540c\u6846_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
RUN.mkdir(parents=True)
font=FontProperties(fname='/System/Library/Fonts/PingFang.ttc')
plt.rcParams['axes.unicode_minus']=False
colors={k:tuple(x/255 for x in meta['roles'][k]['color_rgb']) for k in roles}
short={'A':'Black hat and military coat','B':'Grey fur hat and heavy fur coat','C':'Dark fur hat and coat','D':'Driver in a green coat'}

def text(ax,*args,**kw):return ax.text(*args,fontproperties=font,**kw)

def timeline(ax):
    ys={k:4-i for i,k in enumerate(roles)}
    for k,y in ys.items():
        ax.axhline(y,color='#e5e5e5',lw=.8,zorder=0)
        ts=[float(r['time_seconds']) for r in rows if int(r[k])]
        ax.scatter(ts,[y]*len(ts),s=85,color=colors[k],edgecolors='#333333',linewidths=.4,zorder=3)
        text(ax,1338,y,f'{counts[k]} frames',va='center',fontsize=11)
    # Show frames with unconfirmed regions separately from the named roles.
    unknown=[r for r in rows if int(r['unconfirmed_regions'])]
    ax.scatter([float(r['time_seconds']) for r in unknown],[0]*len(unknown),marker='D',facecolors='none',edgecolors='#777777',s=50)
    for r in unknown:
        if int(r['unconfirmed_regions'])>1:text(ax,float(r['time_seconds']),-.32,'×'+r['unconfirmed_regions'],ha='center',fontsize=9,color='#666666')
    # Ticks along the bottom mark every sampled frame, including empty frames.
    ax.plot([float(r['time_seconds']) for r in rows],[-.65]*len(rows),'|',color='#999999',markersize=7)
    ax.set_yticks([4,3,2,1,0],[f'{k}  {short[k]}' for k in roles]+['Unconfirmed regions'])
    for t in ax.get_yticklabels():t.set_fontproperties(font);t.set_fontsize(11)
    ticks=[270,360,480,600,720,840,960,1080,1200,1320]
    ax.set_xticks(ticks)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{int(x)//60:02d}:{int(x)%60:02d}'))
    ax.set_xlim(250,1400);ax.set_ylim(-.9,4.6)
    ax.set_xlabel('Film time (mm:ss). Bottom ticks show sampled times.',fontproperties=font,fontsize=10)
    ax.set_title('Sampled character presence',fontproperties=font,fontsize=16,loc='left',pad=16)
    ax.spines[['top','right','left']].set_visible(False)
    ax.tick_params(axis='y',length=0)
    text(ax,.0,1.025,'Each dot marks the character on one sampled frame.',transform=ax.transAxes,fontsize=10,color='#555555')

def network(ax):
    coords={'A':(0,.15),'B':(-.8,-.7),'C':(.8,-.7),'D':(0,1.15)}
    largest=max(e['sampled_coframes'] for e in edges)
    for e in edges:
        count=e['sampled_coframes']
        if not count:continue
        a,b=e['role_1'],e['role_2'];x1,y1=coords[a];x2,y2=coords[b]
        ax.plot([x1,x2],[y1,y2],color='#9a9a9a',lw=1+5*count/max(largest,1),zorder=0)
        text(ax,(x1+x2)/2,(y1+y2)/2,f'{count} frames',ha='center',va='center',fontsize=12,bbox={'facecolor':'white','edgecolor':'none','pad':3})
    for k,(x,y) in coords.items():
        ax.scatter([x],[y],s=1550,color=colors[k],edgecolors='#333333',linewidths=.6,zorder=2)
        text(ax,x,y,k,ha='center',va='center',fontsize=20,zorder=3)
        text(ax,x,y-.19,f'Appears in {counts[k]} frames',ha='center',va='top',fontsize=10)
    ax.set_xlim(-1.25,1.25);ax.set_ylim(-1.15,1.55);ax.set_aspect('equal');ax.axis('off')
    ax.set_title('Character co-presence counts',fontproperties=font,fontsize=16,loc='left',pad=16)
    text(ax,0,-1.05,'Thicker lines indicate more shared sampled frames. Unlinked pairs were never observed together in the sample.',ha='center',fontsize=9,color='#555555')

fig,ax=plt.subplots(figsize=(13,4.8));timeline(ax)
fig.subplots_adjust(left=.20,right=.96,top=.80,bottom=.19)
fig.savefig(RUN/'role_timeline.png',dpi=180,facecolor='white');plt.close(fig)
fig,ax=plt.subplots(figsize=(7,7));network(ax)
fig.subplots_adjust(top=.88,bottom=.08)
fig.savefig(RUN/'coframe_network.png',dpi=180,facecolor='white');plt.close(fig)
fig=plt.figure(figsize=(14,10))
ax1=fig.add_axes([.19,.56,.77,.30]);timeline(ax1)
ax2=fig.add_axes([.28,.07,.48,.39]);network(ax2)
fig.text(.06,.96,'The Hateful Eight | 04:30–22:00 | 24 manually annotated samples',fontproperties=font,fontsize=19)
fig.text(.06,.92,'Colours follow the character annotations. Sharing a frame indicates visual co-presence only.',fontproperties=font,fontsize=11,color='#555555')
fig.savefig(RUN/'role_analysis_overview.png',dpi=180,facecolor='white');plt.close(fig)
with (RUN/'coframe_counts.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(edges[0]));w.writeheader();w.writerows(edges)
with (RUN/'coframe_evidence.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['role_1','role_2','time_seconds','time_label','source_filename'])
 for e in edges:
  for r in rows:
   if int(r[e['role_1']]) and int(r[e['role_2']]):w.writerow([e['role_1'],e['role_2'],r['time_seconds'],r['time_label'],r['filename']])
(RUN/'role_presence_matrix.csv').write_bytes(MATRIX_PATH.read_bytes())
summary={'run_dir':str(RUN),'sample_count':len(rows),'sample_frames_by_role':counts,'coframes':edges,'source_matrix':str(MATRIX_PATH),'interpretation':'Counts are sampled co-presence, not speaking turns, continuous screen time, or narrative relationships.'}
(RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
(ROOT/'work/role_analysis_result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
