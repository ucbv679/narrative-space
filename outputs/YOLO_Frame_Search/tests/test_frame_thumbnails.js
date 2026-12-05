const assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm'),ctx=vm.createContext({});
vm.runInContext(fs.readFileSync('static/story-sculpture.js','utf8'),ctx);vm.runInContext(fs.readFileSync('static/frame-thumbnails.js','utf8'),ctx);
const groups=[{id:1,timeline_seconds:10,timeline_start:0,timeline_end:20},{id:2,timeline_seconds:30,timeline_start:28,timeline_end:32}];
assert.equal(ctx.nearestFrameGroup(groups,19).id,1);assert.equal(ctx.nearestFrameGroup(groups,29).id,2);assert.equal(ctx.nearestFrameGroup([],5),null);
const model={start:0,end:100,lines:[{id:'A',points:[{x:0,y:0,z:1,t:0},{x:10,y:4,z:5,t:100}]}]};
const node={roles:['A'],placements:{A:'coach'},places:['coach'],timeline_seconds:50};
const before=JSON.stringify(node),p=ctx.frameThumbnailPoint(node,model);assert.equal(p.x,5);assert.equal(p.y,2);assert.equal(p.z,3);assert.equal(JSON.stringify(node),before);
const snow=ctx.frameThumbnailPoint({...node,roles:[],places:['snow']},model);assert.equal(snow.z,.19);
assert.equal(ctx.frameThumbnailPoint({...node,roles:[],places:['unknown']},model),null);
console.log('Frame thumbnails: timeline lookup, curve interpolation, snow fallback, unknown handling and source preservation passed.');

const many=Array.from({length:4378},(_,id)=>({id,timeline_start:id,timeline_seconds:id}));
assert.equal(ctx.selectFrameThumbnailCandidates(many,5000,'256',many[4000]).length,256);
assert.equal(ctx.selectFrameThumbnailCandidates(many,5000,'all',many[4000]).length,4378);
assert.equal(ctx.selectFrameThumbnailCandidates(many,100,'all',many[100]).length,101);
const project=p=>({x:p.x*20,y:-p.z*20,depth:p.y});
const cardNode={id:7,timeline_seconds:50,point:{x:3,y:2,z:5,tangent:{x:1,y:0,z:1}}};
const card=ctx.frameCardLayout(cardNode,project,256,1,false),anchor=project(cardNode.point);
assert(Math.hypot(card.cx-anchor.x,card.cy-anchor.y)<card.w*.2);
assert(card.angle!==0&&Math.abs(card.angle)<.5);
const closeNode={...cardNode,id:8,point:{...cardNode.point,z:5.01}},nextCard=ctx.frameCardLayout(closeNode,project,256,1,false);
assert(Math.abs(nextCard.cy-card.cy)<card.h); // Nearby times overlap naturally; no grid snapping.
const larger=ctx.frameCardLayout(cardNode,project,256,2,false);assert.equal(larger.w,card.w*2);
assert.equal(JSON.stringify(card),JSON.stringify(ctx.frameCardLayout(cardNode,project,256,1,false)));
console.log('Adjustable density, All without culling, cutoff and curve-following cards passed.');

ctx.rotatedCard=card;vm.runInContext('frameThumbs.hits=[rotatedCard]',ctx);
const event={currentTarget:{getBoundingClientRect:()=>({left:0,top:0})},clientX:card.cx+10*Math.cos(card.angle),clientY:card.cy+10*Math.sin(card.angle)};
assert.equal(ctx.hitFrameThumbnail(event).node.id,cardNode.id);
assert.equal(ctx.hitFrameThumbnail({...event,clientX:card.cx+1000}),undefined);
console.log('Rotated card click targets passed.');


const sceneNodes=Array.from({length:138},(_,id)=>({id:id+1,scene_background:true,timeline_start:id,timeline_seconds:id}));
const independent=ctx.selectSceneBackgrounds(sceneNodes,200,'8',null);assert.equal(independent.length,8);
assert(independent.some((n,i)=>i>0&&n.timeline_seconds<independent[i-1].timeline_seconds));
assert.equal(ctx.selectSceneBackgrounds(sceneNodes,200,'all',null).length,138);
for(const yaw of [-.65,-.2,.3]){
 const projection=p=>{const x=p.x*Math.cos(yaw)-p.y*Math.sin(yaw),y=p.x*Math.sin(yaw)+p.y*Math.cos(yaw);return {x:468+x*16.4,y:291-y*Math.sin(.64)*16.4-(p.z-4.8)*Math.cos(.64)*16.4,depth:-y};};
 for(const count of [4,8,16,32,138]){
  const panels=ctx.layoutSceneBackdrops(sceneNodes.slice(0,count),projection,936,560,1,null);assert.equal(panels.length,count);
  for(let i=0;i<panels.length;i++){
   const panel=panels[i],[a,b]=panel.edge;assert(panel.w>0&&panel.h>0);
   assert(Math.abs(Math.cos(panel.angle)*(b.y-a.y)-Math.sin(panel.angle)*(b.x-a.x))<1e-8);
   for(let j=i+1;j<panels.length;j++)assert(!ctx.backdropPanelsOverlap(panel,panels[j],0),'Backdrop images overlap');
  }
 }
}
console.log('Independent background quantities, bottom-edge alignment and non-overlapping panels passed.');
