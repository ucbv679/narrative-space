const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const context=vm.createContext({escapeHTML:s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')});
vm.runInContext(fs.readFileSync('static/line-field.js','utf8'),context);
const data={scope_frames:20,location_scope_frames:12,include_proposals:true,
 roles:[{id:'A',name:'Marquis',color:'#123456',count:10},{id:'B',name:'John',color:'#654321',count:7}],
 locations:[{id:'place_coach',location:'coach',name:'Stagecoach',color:'#aaa',count:5},{id:'place_snow',location:'snow',name:'Snow',color:'#bbb',count:7},{id:'place_cellar',location:'cellar',name:'Cellar',count:0}],
 location_links:[{a:'A',b:'place_coach',count:3},{a:'B',b:'place_coach',count:2},{a:'A',b:'place_snow',count:7}]};
const model=context.locationBoxModel(data);
assert.equal(model.length,2);
assert.equal(model[0].characters[0].count,3); // A's coach count, not its global total.
assert.equal(model[1].characters.length,1); // John must not appear inside Snow.
assert.equal(model[1].characters[0].count,7);
const svg=context.boxedLocationSVG(data,'both',true,22);
assert.equal((svg.match(/data-character="A"/g)||[]).length,1);
assert.equal((svg.match(/data-character="B"/g)||[]).length,1);
assert(!svg.includes('data-location="cellar"'));
assert(!context.boxedLocationSVG(data,'locations',true,22).includes('data-character='));
const empty=context.boxedLocationSVG({...data,locations:[]},'both',false,22);
assert(empty.includes('No location frames'));
assert(svg.includes('data-character="A" data-locations="coach snow"'));
assert(svg.includes('data-character="B" data-locations="coach"'));
assert.equal((svg.match(/stroke-linejoin="round"/g)||[]).length,2);
const height=Number(svg.match(/viewBox="0 0 1200 (\d+)"/)[1]);
assert(height>200);
console.log('Location membership, per-place counts, single continuous paths, empty scope and SVG modes passed.');

const chronological={...data,location_timelines:{A:[{location:'coach',start_seconds:10,end_seconds:12,count:2},{location:'snow',start_seconds:20,end_seconds:22,count:2},{location:'coach',start_seconds:30,end_seconds:32,count:2}],B:[]}};
const timed=context.boxedLocationSVG(chronological,'both',true,22);
assert(timed.includes('data-locations="coach snow coach"'));
assert.equal((timed.match(/data-character="A"/g)||[]).length,1);
assert(!timed.includes('data-character="B"'));
const partial=context.boxedLocationSVG({...chronological,timeline_cutoff:25},'both',true,22);
assert(partial.includes('data-locations="coach snow"'));
const boxes=context.scatteredLocationBoxes(data,22);
assert.notEqual(boxes[0].y,boxes[1].y);
for(let seed=22;seed<27;seed++)assert(context.boxedLocationSVG(chronological,'both',true,seed).includes('coach snow coach'));
console.log('Scattered layouts, chronological returns, time cutoff and continuous paths passed.');

const withUnknown={...data,
 locations:[...data.locations,{id:'place_unknown',location:'unknown',name:'Unclassified',color:'#aaa',count:4}],
 location_links:[...data.location_links,{a:'A',b:'place_unknown',count:4}],
 location_timelines:{A:[{location:'coach',start_seconds:10,end_seconds:12,count:2},{location:'unknown',start_seconds:14,end_seconds:18,count:3},{location:'snow',start_seconds:20,end_seconds:22,count:2}],B:[]}};
const original=JSON.stringify(withUnknown);
assert(!context.locationBoxModel(withUnknown).some(p=>p.location==='unknown'));
const hidden=context.boxedLocationSVG(withUnknown,'both',true,22);
assert(!hidden.includes('data-location="unknown"'));
assert(hidden.includes('data-character="A" data-locations="coach snow"'));
assert(hidden.includes('stroke-dasharray='));
assert.equal((hidden.match(/stroke-linejoin="round"/g)||[]).length,1);
assert(!hidden.includes('NaN'));
assert.equal(JSON.stringify(withUnknown),original);
const unknownOnly={...withUnknown,locations:[withUnknown.locations.at(-1)],location_links:[withUnknown.location_links.at(-1)],location_timelines:{A:[{location:'unknown',start_seconds:14,end_seconds:18,count:3}],B:[]}};
const noKnown=context.boxedLocationSVG(unknownOnly,'both',true,22);
assert(!noKnown.includes('data-character='));assert(!noKnown.includes('data-location='));assert(noKnown.includes('No location frames'));
console.log('Hidden unclassified boxes, continuous dashed gap, unknown-only scope and input preservation passed.');

// Slider cutoff uses story progress while curve labels retain source film time.
vm.runInContext(`
  {
    const e={start_seconds:7300,end_seconds:7350,timeline_start_seconds:100,timeline_end_seconds:150};
    if(episodeSourceEnd(e,120)!==7320)throw Error('Flashback source time was replaced by story progress');
    const main={start_seconds:100,end_seconds:150,timeline_start_seconds:1300,timeline_end_seconds:1350};
    if(episodeSourceEnd(main,1320)!==120)throw Error('Main-story source time mapping failed');
  }
`,context);
