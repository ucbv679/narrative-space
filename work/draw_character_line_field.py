from pathlib import Path
from datetime import datetime
import os,json,csv,math
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'work/matplotlib'))
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch
from matplotlib.font_manager import FontProperties
SOURCE=ROOT/'outputs/\u516b\u6076\u4eba_525\u5e27\u89d2\u8272\u5019\u9009_20261102_201937'
rows=list(csv.DictReader((SOURCE/'frame_presence_visual_review.csv').open(encoding='utf-8-sig')))
roles=['A','B','C','D']
counts={k:sum(int(r[k+'_observed']) for r in rows) for k in roles}
pairs=list(csv.DictReader((SOURCE/'visually_observed_coframes.csv').open(encoding='utf-8-sig')))
RUN=ROOT/'outputs'/('\u516b\u6076\u4eba_\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
RUN.mkdir(parents=True)
font=FontProperties(fname='/System/Library/Fonts/PingFang.ttc')
SEED=22
rng=np.random.default_rng(SEED)
smallest,largest=min(counts.values()),max(counts.values())
# Position, rotation and the random seed control composition, not time, emotion or real spatial distance.
layout={'A':((-3.9,-4.1),60.0),'B':((-5.3,.0),-3.0),'C':((-4.8,3.7),-48.0),'D':((2.6,-3.0),28.0)}
curves={};parameters=[]
for k in roles:
 frequency=counts[k]
 normalised=(frequency-smallest)/max(largest-smallest,1)
 length=3.2+8.0*frequency/largest
 width=.85+4.65*normalised
 wobble=.08+.90*normalised
 t=np.linspace(0,1,800)
 phase=rng.uniform(-.8,.8)
 x=t
 y=(.09+.10*normalised)*np.sin(t*math.pi*2.0+phase)*np.sin(math.pi*t)
 y+=wobble*.035*np.sin(t*math.pi*5.2+phase)*np.sin(math.pi*t)**2
 points=np.column_stack([x,y])
 # Scale each curve to the target arc length mapped from its appearance count.
 arc=np.linalg.norm(np.diff(points,axis=0),axis=1).sum()
 points*=length/arc
 (tx,ty),degrees=layout[k];angle=math.radians(degrees)
 rotation=np.array([[math.cos(angle),-math.sin(angle)],[math.sin(angle),math.cos(angle)]])
 points=points@rotation.T+np.array([tx,ty])
 curves[k]=points
 parameters.append({'role':k,'observed_frames_lower_bound':frequency,'normalised_frequency':round(normalised,6),'target_arc_length_composition_units':round(length,5),'line_width_points':round(width,5),'wobble_parameter':round(wobble,5),'layout_rotation_degrees':degrees,'random_seed':SEED})
fig,ax=plt.subplots(figsize=(12,10))
fig.patch.set_facecolor('white');ax.set_facecolor('white');ax.set_aspect('equal');ax.axis('off')
# Thin curved links encode shared sample frames. Do not link pairs without recorded co-presence.
link_data=[]
max_pair=max(int(p['observed_coframes_lower_bound']) for p in pairs)
positions={('A','B'):(.55,.42),('A','C'):(.46,.56),('A','D'):(.28,.35),('B','C'):(.57,.43)}
for p in pairs:
 a,b=p['role_1'],p['role_2'];weight=int(p['observed_coframes_lower_bound'])
 if weight==0:continue
 ta,tb=positions[(a,b)];pa=curves[a][round(ta*799)];pb=curves[b][round(tb*799)]
 delta=pb-pa;normal=np.array([-delta[1],delta[0]])/max(np.linalg.norm(delta),1e-6)
 bend=(.48 if a=='A' else -.55)
 c1=pa+delta*.25+normal*bend;c2=pa+delta*.75+normal*bend
 path=MPath([pa,c1,c2,pb],[MPath.MOVETO,MPath.CURVE4,MPath.CURVE4,MPath.CURVE4])
 lw=.35+1.10*weight/max_pair
 ax.add_patch(PathPatch(path,fill=False,lw=lw,edgecolor='#767676',alpha=.75,zorder=1))
 link_data.append({'role_1':a,'role_2':b,'observed_coframes_lower_bound':weight,'link_width_points':round(lw,5)})
for p in parameters:
 k=p['role'];xy=curves[k]
 ax.plot(xy[:,0],xy[:,1],color='#151515',linewidth=p['line_width_points'],solid_capstyle='round',solid_joinstyle='round',zorder=3)
 end=xy[-1];direction=(xy[-1]-xy[-15]);direction/=max(np.linalg.norm(direction),1e-8)
 label=end+direction*.32
 ax.text(label[0],label[1],k,fontproperties=font,fontsize=17,ha='left' if direction[0]>=0 else 'right',va='center',color='#151515')
 ax.text(label[0],label[1]-.35,f'≥ {counts[k]} frames',fontproperties=font,fontsize=9,ha='left' if direction[0]>=0 else 'right',va='top',color='#555555')
all_points=np.vstack(list(curves.values()));mn=all_points.min(axis=0);mx=all_points.max(axis=0)
ax.set_xlim(mn[0]-1.1,mx[0]+1.6);ax.set_ylim(mn[1]-1.0,mx[1]+1.2)
fig.subplots_adjust(left=.045,right=.955,top=.85,bottom=.17)
fig.text(.07,.945,'Character Line Field',fontproperties=font,fontsize=25,color='#151515')
fig.text(.071,.907,'The Hateful Eight | 04:30–22:00 | 525-frame visual review | Study 01',fontproperties=font,fontsize=10,color='#666666')
fig.text(.071,.105,'Main curves: appearance count → length, width and curvature     Thin links: co-presence count → width',fontproperties=font,fontsize=10,color='#555555')
fig.text(.071,.068,'A Military coat     B Grey fur hat     C Dark-fur-hat character     D Driver',fontproperties=font,fontsize=9,color='#666666')
fig.text(.071,.038,'Counts are sampled lower bounds. Curve position and bending are compositional, not measures of time, emotion or spatial relationships.',fontproperties=font,fontsize=8,color='#777777')
fig.savefig(RUN/'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.png',dpi=220,facecolor='white')
# Convert text to paths for consistent display in other software; retain vector curves and links.
matplotlib.rcParams['svg.fonttype']='path'
fig.savefig(RUN/'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.svg',facecolor='white')
plt.close(fig)
for name,data in [('\u89d2\u8272\u7ebf\u6761\u53c2\u6570.csv',parameters),('\u540c\u6846\u8fde\u7ebf\u53c2\u6570.csv',link_data)]:
 with (RUN/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
metadata={'run_dir':str(RUN),'source_data':str(SOURCE/'frame_presence_visual_review.csv'),'source_coframes':str(SOURCE/'visually_observed_coframes.csv'),'frame_count':len(rows),'role_counts_lower_bound':counts,'style':'A2-inspired black-and-white data-driven line field','random_seed':SEED,'parameters':parameters,'links':link_data,'note':'Layout, rotation and random curvature are aesthetic choices, not inferred emotion, chronology or spatial relations.'}
(RUN/'\u7ed8\u56fe\u6570\u636e\u4e0e\u89c4\u5219.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2))
(ROOT/'work/character_line_field_result.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2))
print(json.dumps({'run_dir':str(RUN),'role_counts':counts,'curves':4,'coframe_links':len(link_data)},ensure_ascii=False,indent=2))
