"""Make a portable evidence viewer from actual MASt3R outputs."""
from pathlib import Path
import base64,json,io
import numpy as np
from PIL import Image
APP=Path(__file__).resolve().parents[1];ROOT=APP/'data/spatial_layout_trial';OUT=ROOT/'mast3r_results'
def photo(path):
    return 'data:image/jpeg;base64,'+base64.b64encode(path.read_bytes()).decode()
summary=json.loads((OUT/'summary.json').read_text())
records=[]
entries=list(summary['pairs'])
if (OUT/'continuous_summary.json').exists():
    merged=json.loads((OUT/'continuous_summary.json').read_text())
    entries.insert(0,{**merged,'kind':'merged','pair':[min(merged['source_times']),max(merged['source_times'])],'passes_internal_consistency':True})
vggt_dir = ROOT/'vggt_results'
vggt_summary = vggt_dir/'summary.json'
comparison = []
if vggt_summary.is_file():
    for record in json.loads(vggt_summary.read_text())['pairs']:
        original = next(r for r in summary['pairs'] if r['pair'] == record['pair'])
        entries.append({**record, 'kind':'vggt', 'mast3r_inliers':original['pnp_inliers']})
        a,b = (f'{t//60:02}:{t%60:02}' for t in record['pair'])
        verdict = 'Passed' if record['passes_internal_consistency'] else 'Below threshold'
        comparison.append(f"<tr><th scope='row'>{a} → {b}</th><td>{record['pnp_inliers']} / {record['static_reciprocal_matches']}</td><td>{original['pnp_inliers']} / {original['static_reciprocal_matches']}</td><td>{verdict}</td></tr>")
for r in entries:
    name='continuous_merged' if r.get('kind')=='merged' else '_'.join(map(str,r['pair']));result_dir=vggt_dir if r.get('kind')=='vggt' else OUT;z=np.load(result_dir/f'{name}.npz')
    pts=z['points'];colors=z['colors'];step=max(1,len(pts)//16000);pts=pts[::step];colors=colors[::step]
    keep=np.isfinite(pts).all(1);pts=pts[keep];colors=colors[keep]
    if len(pts):
        lo,hi=np.quantile(pts,[.01,.99],axis=0);keep=((pts>=lo)&(pts<=hi)).all(1);pts=pts[keep];colors=colors[keep]
    records.append({**r,'point_count':r['points'],'points':np.round(pts,4).tolist(),'colors':colors.tolist(),'match_image':photo(OUT/'continuous_sources.jpg' if r.get('kind')=='merged' else result_dir/f'{name}_matches.jpg'),'images':[photo(ROOT/f'view_{t:06d}.jpg') for t in r['pair']]})
dets=json.loads((ROOT/'detections.json').read_text())
objects=[{**r,'image':photo(ROOT/f"detected_{int(r['time_seconds']):06d}.jpg")} for r in dets if r['time_seconds'] in [2430,2490,3240,3300,3630]]
data=json.dumps({'pairs':records,'objects':objects}).replace('</','<\\/')
html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cabin spatial study</title>
<link rel="stylesheet" href="/style.css?v=monochrome-2">
<style>:root {
  color-scheme: dark;
  font-family: system-ui, sans-serif;
  font-size: 14px;
  font-synthesis: none;
  background: #111;
  color: #f0efeb;
  --ground: #111;
  --surface: #171717;
  --field: #1b1b1b;
  --raised: #252525;
  --line: #3c3c3b;
  --line-strong: #666;
  --ink: #f0efeb;
  --ink-secondary: #d5d4d0;
  --muted: #aaa9a6;
  --green: #252525;
  --lime: #ededeb;
  --mono: ui-monospace, SFMono-Regular, Consolas, monospace;
  --grid: linear-gradient(90deg, #fff1 1px, transparent 1px),
          linear-gradient(#fff1 1px, transparent 1px);
}*{box-sizing:border-box}body{margin:0;background:var(--field);color:var(--ink);font:15px/1.6 system-ui,sans-serif}main{max-width:1340px;margin:auto;padding:35px}header{display:flex;justify-content:space-between;gap:30px}h1{font-size:32px;margin:5px 0}h2{font-size:20px}p{max-width:900px;color:var(--ink-secondary)}small,.eyebrow{letter-spacing:.12em;font-size:11px;text-transform:uppercase}.panel{background:var(--surface);border:1px solid var(--line);border-radius:0;padding:24px;margin:22px 0}.controls{display:flex;gap:16px;align-items:center;flex-wrap:wrap}select,button{font:inherit;color:inherit;background:var(--surface);border:1px solid var(--line);border-radius:0;padding:9px 14px}canvas{width:100%;height:470px;background:var(--surface);display:block;border-radius:0;touch-action:none;cursor:grab}.stats{display:flex;gap:28px;flex-wrap:wrap;margin:20px 0}.stats b{font-size:26px;display:block}.stats span{font-size:12px;color:var(--ink-secondary)}#verdict{padding:12px 16px;border-radius:0;background:var(--field);margin:15px 0}.pair{width:100%;border-radius:0}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}.grid img{width:100%;border-radius:0}.muted{color:var(--muted);font-size:13px}.pill{padding:7px 12px;background:var(--raised);border-radius:0;align-self:start;white-space:nowrap}a{color:var(--ink-secondary)}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line)}.table-scroll{overflow-x:auto}@media(max-width:720px){main{padding:16px}.grid{grid-template-columns:1fr}canvas{height:340px}header{display:block}}</style>
<body class="study-page reconstruction-page"><main><nav aria-label="Workspace"><a href="/">← Frame Index</a><a href="/narrative-space">Narrative space</a></nav><header><div><div class="eyebrow">The Hateful Eight · Spatial evidence pilot</div><h1>Reconstructing the cabin</h1><p>Model predictions from overlapping film views. Inspect the geometry beside its source images before using it for architectural interpretation.</p></div><a class="landmarks-entry" href="/cabin-anchors">Cabin landmarks ↗</a></header>
__COMPARISON__<section class="panel"><div class="controls"><label>Reconstruction <select id="pair"></select></label><button id="reset">Reset view</button><button id="front">Source-facing view</button><a href="/spatial-study.ply" download="Cabin_Continuous_MASt3R.ply">Download merged PLY</a></div><div id="verdict"></div><div class="stats" id="stats"></div><canvas id="canvas"></canvas><div class="muted">Drag to orbit · Scroll to zoom · Camera axes, not architectural north. Point colors come from the film. No measured scale or verified floor plane.</div></section>
<section class="panel"><h2 id="evidence-title">Cross-view correspondence check</h2><p id="evidence-help">Green links are static-background descriptor matches that pass a camera reprojection test. This tests internal consistency; it does not prove the room's dimensions.</p><img id="matches" class="pair" alt="Source images and verified image correspondences"></section>
<section class="panel"><h2>What this result can support</h2><p id="recommendation"></p><p><strong>Not yet established:</strong> the floor orientation, real dimensions, hidden walls, a complete room outline, or world-space character trajectories. Each image pair has its own coordinate system.</p></section>
<section class="panel"><h2>Object proposals · Grounding DINO</h2><p>Unreviewed proposals for doors, windows, furniture and a fireplace. Some boxes are incomplete or incorrect. Labels have not been written back to the film database.</p><div class="grid" id="objects"></div></section>
<footer class="muted">Models: <a href="https://github.com/facebookresearch/vggt">Meta VGGT</a> · <a href="https://github.com/naver/mast3r">NAVER MASt3R</a> · <a href="https://github.com/IDEA-Research/GroundingDINO">IDEA Grounding DINO</a>. Raw PLY files and camera estimates are saved beside this report.</footer></main>
<script id="payload" type="application/json">__DATA__</script><script>
const data=JSON.parse(document.getElementById('payload').textContent),select=document.querySelector('#pair'),canvas=document.querySelector('canvas'),ctx=canvas.getContext('2d');let index=0,yaw=.25,pitch=-.1,zoom=1,second=true,center,extent;
const time=t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${String(t%60).padStart(2,'0')}`;
data.pairs.forEach((p,i)=>{const o=document.createElement('option');o.value=i;o.textContent=p.kind==='merged'?`Continuous views · ${p.source_times.map(time).join(' / ')}`: (p.kind==='vggt'?'VGGT · ':'MASt3R · ')+p.pair.map(time).join(' → ');select.append(o)});
function load(){index=Number(select.value);let p=data.pairs[index],xs=p.points.map(a=>a[0]),ys=p.points.map(a=>a[1]),zs=p.points.map(a=>a[2]);const bounds=[xs,ys,zs].map(a=>[Math.min(...a),Math.max(...a)]);center=bounds.map(a=>(a[0]+a[1])/2);extent=Math.max(...bounds.map(a=>a[1]-a[0]));document.querySelector('#verdict').textContent=p.passes_internal_consistency?'Passed the pilot image-consistency threshold. Architectural accuracy remains unverified.':'Insufficient cross-view consistency. Do not merge this pair into a floor plan.';document.querySelector('#stats').innerHTML=`<div><b>${p.pnp_inliers} / ${p.static_reciprocal_matches}</b><span>Camera-test inliers / static matches</span></div><div><b>${(p.image_coverage*100).toFixed(1)}%</b><span>Inlier image coverage</span></div><div><b>${p.median_inlier_error_px==null?'—':p.median_inlier_error_px.toFixed(2)+' px'}</b><span>Median inlier reprojection error</span></div><div><b>${p.point_count.toLocaleString()}</b><span>Raw retained model points</span></div>`;document.querySelector('#matches').src=p.match_image;document.querySelector('#recommendation').textContent=p.passes_internal_consistency?'Use this pair as a provisional local patch. Next, identify the same fixed architectural features in wider views and verify a shared floor plane before drawing a top-down plan.':'Keep these as separate view patches. Test closer viewpoints or frames with more shared static architecture before trying to combine them.';if(p.kind==='merged'){document.querySelector('#verdict').textContent='Connected local patch · Image consistency and shared-frame 3D alignment checked. Room dimensions remain unverified.';document.querySelector('#stats').innerHTML=`<div><b>${p.source_times.length}</b><span>Connected source frames</span></div><div><b>${p.point_count.toLocaleString()}</b><span>Retained points after voxel merging</span></div><div><b>${(Math.max(...p.steps.filter(s=>s.accepted).map(s=>s.held_out_median_relative_error),0)*100).toFixed(2)}%</b><span>Worst median 3D error / scene diagonal</span></div>`;document.querySelector('#recommendation').textContent='Three connected views of the same local area are combined in the reference camera coordinates. This adds observations and helps fill visible gaps; point count is not a measurement of new floor area. The reverse views remain disconnected.';document.querySelector('#evidence-title').textContent='Connected source views';document.querySelector('#evidence-help').textContent='Only patches with consistent background matches and a shared-frame 3D alignment check were merged. No hidden walls or missing architecture were generated.';}else if(p.kind==='vggt'){
  document.querySelector('#evidence-title').textContent='VGGT reprojection on common background points';
  document.querySelector('#evidence-help').textContent='Green lines indicate matches within 3 pixels. VGGT predicts its cameras directly. The MASt3R count used a camera fitted to these correspondences, so the counts measure agreement under different camera estimation methods.';
  document.querySelector('#recommendation').textContent=`VGGT matches within 3 px: ${p.pnp_inliers} of ${p.static_reciprocal_matches}. MASt3R fitted-camera inliers on the same pair: ${p.mast3r_inliers}. Use the film frames to inspect where the matches occur.`;
  document.querySelector('#verdict').textContent=p.passes_internal_consistency?'VGGT passed the pilot reprojection threshold.':'VGGT has insufficient background agreement to join this pair confidently.';
  document.querySelector('#stats span').textContent='Common matches within 3 px / matches checked';
}else{document.querySelector('#evidence-title').textContent='Cross-view correspondence check';document.querySelector('#evidence-help').textContent='Green links are static-background descriptor matches that pass a camera reprojection test. This tests internal consistency; it does not prove room dimensions.';}draw()}
function project(a){let x=a[0]-center[0],y=a[1]-center[1],z=a[2]-center[2];const x1=x*Math.cos(yaw)+z*Math.sin(yaw),z1=-x*Math.sin(yaw)+z*Math.cos(yaw),y1=y*Math.cos(pitch)-z1*Math.sin(pitch),z2=y*Math.sin(pitch)+z1*Math.cos(pitch);return [x1,y1,z2]}
function draw(){let rect=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio,2);canvas.width=rect.width*dpr;canvas.height=rect.height*dpr;ctx.fillStyle='#14221f';ctx.fillRect(0,0,canvas.width,canvas.height);let p=data.pairs[index];if(!p)return;if(!p.points.length){ctx.fillStyle='#d6e9dc';ctx.font=`${16*dpr}px system-ui`;ctx.fillText('No points passed the confidence filter for this pair.',24*dpr,60*dpr);return;}let projected=p.points.map((a,i)=>[...project(a),i]);const px=projected.map(a=>a[0]),py=projected.map(a=>a[1]),xmin=Math.min(...px),xmax=Math.max(...px),ymin=Math.min(...py),ymax=Math.max(...py),fit=Math.min(canvas.width*.82/Math.max(.001,xmax-xmin),canvas.height*.78/Math.max(.001,ymax-ymin))*zoom;projected=projected.map(a=>[(a[0]-(xmin+xmax)/2)*fit+canvas.width/2,(a[1]-(ymin+ymax)/2)*fit+canvas.height/2,a[2],a[3]]).sort((a,b)=>b[2]-a[2]);for(const [x,y,z,i] of projected){const c=p.colors[i];ctx.fillStyle=`rgb(${c[0]},${c[1]},${c[2]})`;ctx.fillRect(x,y,2*dpr,2*dpr)}ctx.font=`${12*dpr}px system-ui`;ctx.fillStyle='#d6e9dc';ctx.fillText('MODEL-ESTIMATED GEOMETRY · SCALE UNVERIFIED',18*dpr,28*dpr)}
select.onchange=()=>{yaw=.25;pitch=-.1;zoom=1;load()};document.querySelector('#reset').onclick=()=>{yaw=.25;pitch=-.1;zoom=1;draw()};document.querySelector('#front').onclick=()=>{yaw=0;pitch=0;zoom=1;draw()};let drag=null;canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};canvas.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.008;pitch=Math.max(-1.5,Math.min(1.5,pitch+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];draw()};canvas.onpointerup=()=>drag=null;canvas.onpointercancel=()=>drag=null;canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.2,Math.min(5,zoom*Math.exp(-e.deltaY*.001)));draw()};window.onresize=draw;
data.objects.forEach(p=>{const card=document.createElement('article'),h=document.createElement('h3'),im=document.createElement('img'),note=document.createElement('p');h.textContent=time(p.time_seconds);im.src=p.image;im.alt='Automatic object proposals at '+time(p.time_seconds);note.className='muted';note.textContent=p.detections.length+' proposals · not human reviewed';card.append(h,im,note);document.querySelector('#objects').append(card)});load();
</script></html>'''.replace('__DATA__',data)
if comparison:
    comparison_html = (
        '<section class="panel"><h2>VGGT and MASt3R on the same scenes</h2>'
        '<div class="table-scroll"><table><thead><tr><th>Film times</th><th>VGGT within 3 px</th>'
        '<th>MASt3R camera fit</th><th>VGGT check</th></tr></thead><tbody>'
        + ''.join(comparison)
        + '</tbody></table></div><p class="muted">The checks use the same background correspondences. '
        'VGGT estimates cameras directly, while the MASt3R trial fits a camera to those matches.</p></section>'
    )
else:
    comparison_html = ''
html = html.replace('__COMPARISON__', comparison_html)
(OUT/'MASt3R_Cabin_Study.html').write_text(html)
script=html.rsplit('<script>',1)[1].split('</script>',1)[0]
(OUT/'spatial-study.js').write_text(script)
(OUT/'web_report.html').write_text(html.replace('<script>'+script+'</script>','<script src="/spatial-study.js" defer></script>'))
print(OUT/'MASt3R_Cabin_Study.html')
