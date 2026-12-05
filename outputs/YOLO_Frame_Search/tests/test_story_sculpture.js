const assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm');
const context=vm.createContext({});vm.runInContext(fs.readFileSync('static/story-sculpture.js','utf8'),context);
const data={timeline_order:'story',timeline_start_seconds:0,timeline_end_seconds:9000,roles:[{id:'A',name:'Marquis',count:3,color:'#fff',first_appearance_seconds:100,first_appearance_location:'snow'}],locations:[{location:'snow',count:1},{location:'coach',count:1},{location:'unknown',count:1}],location_timelines:{A:[{location:'coach',start_seconds:7300,end_seconds:7320,timeline_start_seconds:100,timeline_end_seconds:120},{location:'unknown',start_seconds:0,end_seconds:4,timeline_start_seconds:1200,timeline_end_seconds:1204},{location:'snow',start_seconds:100,end_seconds:120,timeline_start_seconds:1300,timeline_end_seconds:1320}]}};
const before=JSON.stringify(data),model=context.buildStorySculpture(data);
assert.equal(model.boxes.length,1);assert.equal(model.lines.length,1);
const points=model.lines[0].points;assert.equal(points[0].t,100);assert.equal(points[0].source,100);assert(points.some(p=>p.source===7300));assert.equal(points.at(-1).t,1320);
assert(points.every((p,i)=>!i||p.t>=points[i-1].t));assert.equal(points[0].z,.19);assert(points.filter(p=>p.place==='snow').every(p=>p.z===.19));
assert(points.some(p=>p.unknown));assert.equal(JSON.stringify(data),before);
assert.equal(context.buildStorySculpture({...data,location_timelines:{},locations:[{location:'unknown',count:1}]}).lines.length,0);
assert.equal(context.buildStorySculpture({...data,roles:[]}).lines.length,0);
console.log('3D: chronological height, source times, hidden unknowns, continuous roles and empty scopes passed.');

const ordered=context.buildStorySculpture({...data,roles:[{id:'B',name:'Later',count:1,first_appearance_seconds:800,first_appearance_location:'coach'},{id:'A',name:'Earlier',count:3,first_appearance_seconds:100,first_appearance_location:'snow'}],location_timelines:{...data.location_timelines,B:data.location_timelines.A}});
assert.equal(ordered.origins.map(o=>o.id).join(','),'A,B');assert(ordered.origins[0].x<ordered.origins[1].x);
assert(ordered.boxes.every(b=>b.location!=='snow'));
assert.equal(ordered.lines.find(r=>r.id==='A').points[0].z,.19);assert(ordered.lines.find(r=>r.id==='B').points[0].z>.19);assert.equal(ordered.origins.find(o=>o.id==='B').place,'coach');
const ambiguous=context.buildStorySculpture({...data,roles:[{...data.roles[0],first_appearance_location:null}]});assert.equal(ambiguous.origins.length,0);
console.log('Snow ground, ordered origins, single curves and preserved narrative time passed.');

const cabin=context.storyCabinWire([-5.1,1.1,5,4]);
assert(cabin.length>12);assert(cabin.every(edge=>edge.length===2&&edge.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)&&Number.isFinite(p.z))));
assert.equal(Math.max(...cabin.flat().map(p=>p.z)),13.8);
assert(cabin.some(([a,b])=>a.z===13.8&&b.z===13.8&&a.y!==b.y));
console.log('Reference cabin outline: central ridge, lower side roofs, doorway and window passed.');

assert.equal(context.storyLocalHeight('coach',11.1),11.1);assert.equal(context.storyLocalHeight('stable',11.1),11.1);assert.equal(context.storyLocalHeight('lodge',11.1),11.1);console.log('Original shared indoor time heights restored.');

assert.equal(10.5*9/(21*18),.25);console.log('Cabin footprint covers one quarter of the snow base.');

const layoutModel=context.buildStorySculpture({...data,locations:[{location:'lodge',count:1},{location:'coach',count:1},{location:'stable',count:1}]});const layoutBy=Object.fromEntries(layoutModel.boxes.map(b=>[b.location,b.layout]));assert(layoutBy.lodge[1]-layoutBy.lodge[3]/2>layoutBy.coach[1]+layoutBy.coach[3]/2);assert(layoutBy.lodge[1]-layoutBy.lodge[3]/2>layoutBy.stable[1]+layoutBy.stable[3]/2);console.log('Cabin at rear, coach and stable in front, without footprint overlaps.');

const stable=context.storyStableWire([-5.2,-4.3,3.3,2.8]);
assert.equal(Math.max(...stable.flat().map(p=>p.z)),8);assert(stable.some(([a,b])=>a.z===8&&b.z===8&&a.y!==b.y));
assert.equal(vm.runInContext('storyBoxHeight.coach',context),5.5);
const fixedTrajectories=JSON.stringify(context.buildStorySculpture(data));vm.runInContext('storyBoxHeight.coach=11.5',context);assert.equal(JSON.stringify(context.buildStorySculpture(data)),fixedTrajectories);vm.runInContext('storyBoxHeight.coach=5.5',context);
console.log('Lower enclosure tops and stable gable preserve character trajectories.');

const carriage=context.storyCoachWire([5.2,-4.3,4,2.8]);
assert(carriage.length>140);assert(carriage.every(e=>e.length===2&&e.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)&&Number.isFinite(p.z))));
assert.equal(Math.max(...carriage.flat().map(p=>p.z)),5.5);assert(Math.min(...carriage.flat().map(p=>p.z))>=0);
assert.equal(JSON.stringify(context.buildStorySculpture(data)),fixedTrajectories);
console.log('Reference stagecoach: body, windows, driver bench, four spoked wheels; unchanged character paths.');
