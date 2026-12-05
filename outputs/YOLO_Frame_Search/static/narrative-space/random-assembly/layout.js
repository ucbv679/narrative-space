// The module bases meet edge-to-edge, or a base rests on an original vertex.
export const trayDepth = .2;
const epsilon = 1e-6;

function generator(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mix = Math.imul(state ^ (state >>> 15), state | 1);
    mix ^= mix + Math.imul(mix ^ (mix >>> 7), mix | 61);
    return ((mix ^ (mix >>> 14)) >>> 0) / 4294967296;
  };
}

export function turnXY(x, y, turn) {
  return [[x,y],[-y,x],[-x,-y],[y,-x]][turn];
}

function meshShape(module, turn) {
  const [ax,ay] = turnXY(...module.apex.slice(0,2),turn);
  return {module, turn, width:turn%2 ? module.depth : module.width,
    depth:turn%2 ? module.width : module.depth, apex:[ax,ay,module.apex[2]]};
}

function place(shape, x, y, z, contact=null, axis=null) {
  const {width,depth,apex} = shape;
  return {...shape,x,y,z,contact,axis,
    bounds:[x-width/2,x+width/2,y-depth/2,y+depth/2,z-trayDepth,z+apex[2]]};
}

function intersects(a,b) {
  return Math.min(a[1],b[1])-Math.max(a[0],b[0]) > epsilon &&
    Math.min(a[3],b[3])-Math.max(a[2],b[2]) > epsilon &&
    Math.min(a[5],b[5])-Math.max(a[4],b[4]) > epsilon;
}

export function buildAssembly(library, {seed,count,coreId}) {
  if (!library.length) throw new Error('No modules are available.');
  const random = generator(seed);
  const ranked = library.slice().sort((a,b)=>b.width*b.depth-a.width*a.depth);
  // Draw the automatically selected first module from the largest footprints.
  const automatic = ranked[Math.floor(random()*Math.max(1,Math.ceil(ranked.length/6)))];
  const core = library.find(m=>m.id===coreId) || automatic;
  const candidates = library.filter(module=>module.id!==core.id);
  for (let i=candidates.length-1; i>0; i--) {
    const j = Math.floor(random()*(i+1));
    [candidates[i],candidates[j]] = [candidates[j],candidates[i]];
  }
  const modules = [core,...candidates.slice(0,Math.max(1,Math.min(library.length,count))-1)];
  const arrangement = [place(meshShape(core,Math.floor(random()*4)),0,0,trayDepth)];
  for (const [index,module] of modules.slice(1).entries()) {
    const shape = meshShape(module,Math.floor(random()*4));
    const choice = random();
    const prefer = choice<.32 ? 'Z' : choice<.66 ? 'X' : 'Y';
    const targetZ = random()<.54 ? trayDepth : 3+random()*10;
    const targetX = (random()-.5) * (15+Math.sqrt(index)*4);
    const targetY = (random()-.5) * (15+Math.sqrt(index)*4);
    let best, bestScore=Infinity;
    function consider(other,axis,x,y,z) {
      const attempt = place(shape,x,y,z,other.module.id,axis);
      const score = (x-targetX)**2+(y-targetY)**2+1.45*(z-targetZ)**2+
        (axis===prefer ? 0 : 100);
      if (score>=bestScore || arrangement.some(existing=>intersects(attempt.bounds,existing.bounds))) return;
      best=attempt;
      bestScore=score;
    }
    for (const other of arrangement) {
      const {x,y,z,width,depth,apex} = other;
      for (const sign of [-1,1]) {
        for (const offset of [-.36,0,.36]) {
          consider(other,'X',x+sign*(width+shape.width)/2,y+offset*(depth+shape.depth),z);
          consider(other,'Y',x+offset*(width+shape.width),y+sign*(depth+shape.depth)/2,z);
        }
      }
      for (const offset of [-.28,0,.28]) {
        consider(other,'Z',x+apex[0]+offset*shape.width,y+apex[1],z+apex[2]+trayDepth);
        if (offset) consider(other,'Z',x+apex[0],y+apex[1]+offset*shape.depth,z+apex[2]+trayDepth);
      }
    }
    // The exposed extreme face always leaves space for one more base.
    if (!best) {
      const edge = arrangement.reduce((a,b)=>a.bounds[1]>b.bounds[1] ? a : b);
      best=place(shape,edge.bounds[1]+shape.width/2,edge.y,edge.z,edge.module.id,'X');
    }
    arrangement.push(best);
  }
  return arrangement;
}
