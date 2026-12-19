// Eye and brow expressions as surface decals. The GLBs have painted, static faces;
// a small canvas texture is projected onto the face and redrawn only when the mood changes.
// Coordinates are portrait pixels: the 1056 px front view of the rest pose (see actor.js view()).
import * as T from './vendor/scene.js'

const PX=1.352/1056
const world=(px,py)=>new T.Vector2(-.676+px*PX,1.176-py*PX)
const caster=new T.Raycaster()

// eyes: [cx,cy,rx,ry] of the visible eye opening. brows: [cx,cy,half-length,thickness,tilt].
export const FACES={
  gull:{part:'tripo_part_0',rect:[412,262,610,410],eyes:[[471,351,26,30],[539,351,26,30]],
    brows:[[467,291,30,8,.16],[546,291,30,8,-.16]],parts:true,ink:'#1d1714'},
  wind:{rect:[380,342,700,600],eyes:[[450,496,60,76],[592,482,54,74]],skin:[521,505],ink:'#1b1210'},
  taoist:{rect:[405,300,640,392],eyes:[[462,352,32,13],[572,351,32,13]],sleepy:true,ink:'#1c1a1b'},
  brewer:{rect:[410,500,668,640],eyes:[[475,561,43,49],[601,561,43,49]],ink:'#2b1608'}
}

function texel(hit){
  const map=hit?.object.material?.map, uv=hit?.uv
  if(!map?.image||!uv)return null
  const img=map.image, c=document.createElement('canvas')
  c.width=c.height=1
  const g=c.getContext('2d',{willReadFrequently:true})
  const u=uv.x-Math.floor(uv.x), v=uv.y-Math.floor(uv.y)
  g.drawImage(img,Math.floor(u*img.width),Math.floor((map.flipY?1-v:v)*img.height),1,1,0,0,1,1)
  const [r,gg,b]=g.getImageData(0,0,1,1).data
  return `rgb(${r},${gg},${b})`
}

function skinned(mesh){
  if(!mesh.isSkinnedMesh)return mesh
  // DecalGeometry reads bind-pose vertices. Pose them once so the projection lands on the visible face.
  const geo=mesh.geometry.clone(), p=geo.attributes.position, v=new T.Vector3()
  for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i);mesh.applyBoneTransform(i,v);p.setXYZ(i,v.x,v.y,v.z)}
  const copy=new T.Mesh(geo,mesh.material)
  copy.matrixWorld.copy(mesh.matrixWorld)
  return copy
}

// The figure must be posed at rest and its world matrices current.
export function buildFace(key,source,camera,{patch,anchor}={}){
  const spec=FACES[key]
  if(!spec)return null
  const meshes=[]
  source.traverse(o=>{if(o.isMesh)meshes.push(o)})
  const target=spec.part?source.getObjectByName(spec.part):meshes.sort((a,b)=>b.geometry.attributes.position.count-a.geometry.attributes.position.count)[0]
  if(!target)return null
  const ray=(px,py,objects=[target])=>{
    const p=world(px,py)
    caster.set(new T.Vector3(p.x,p.y,5),new T.Vector3(0,0,-1))
    return caster.intersectObjects(objects,false)[0]
  }
  const [x0,y0,x1,y1]=spec.rect
  const center=ray((x0+x1)/2,(y0+y1)/2)||ray(spec.eyes[0][0],spec.eyes[0][1])
  if(!center)return null
  const mid=world((x0+x1)/2,(y0+y1)/2)
  const size=new T.Vector3((x1-x0)*PX,(y1-y0)*PX,.36)
  const at=new T.Vector3(mid.x,mid.y,center.point.z)
  let geometry
  try{geometry=new T.DecalGeometry(skinned(target),at,new T.Euler(0,0,0),size)}catch{return null}
  if(!geometry.attributes.position?.count)return null
  // Skin samples just outside each eye, so lids blend into gradients such as the brewer's amber face.
  const sample=(px,py)=>texel(ray(px,py))
  const flat=spec.skin&&sample(...spec.skin)
  const eyes=spec.eyes.map(([cx,cy,rx,ry])=>({cx,cy,rx,ry,
    top:flat||sample(cx,cy-ry*1.45)||'#f3eee6',low:flat||sample(cx,cy+ry*1.5)||sample(cx,cy-ry*1.45)||'#f3eee6',
    side:sample(cx+rx*1.5*(cx<(x0+x1)/2?-1:1),cy)}))
  const brows=(spec.brows||[]).map(([cx,cy,len,thick,tilt])=>({cx,cy,len,thick,tilt,
    skin:sample(cx,cy-thick*2.6)||sample(cx,cy+thick*2.8)||'#f4f1ea'}))
  const W=512,H=Math.round(512*(y1-y0)/(x1-x0))
  const canvas=document.createElement('canvas')
  canvas.width=W;canvas.height=H
  const g=canvas.getContext('2d')
  const texture=new T.CanvasTexture(canvas)
  texture.colorSpace=T.SRGBColorSpace
  texture.anisotropy=4
  const material=new T.MeshStandardMaterial({map:texture,transparent:true,depthWrite:false,roughness:.62,metalness:0,
    polygonOffset:true,polygonOffsetFactor:-3,polygonOffsetUnits:-3})
  patch?.(material)
  const parent=anchor?.(target)||target
  parent.updateMatrixWorld(true)
  geometry.applyMatrix4(parent.matrixWorld.clone().invert())
  const decal=new T.Mesh(geometry,material)
  decal.renderOrder=2
  parent.add(decal)
  const sx=W/(x1-x0), sy=H/(y1-y0)
  const X=px=>(px-x0)*sx, Y=py=>(py-y0)*sy
  const eyeParts=spec.parts?['tripo_part_11','tripo_part_12'].map(n=>source.getObjectByName(n)).filter(Boolean):[]
  const eyeRest=eyeParts.map(part=>{
    part.geometry.computeBoundingBox()
    const center=part.geometry.boundingBox.getCenter(new T.Vector3())
    return {part,position:part.position.clone(),scale:part.scale.clone(),
      offset:new T.Vector3(0,center.y*part.scale.y,0).applyQuaternion(part.quaternion)}
  })
  let drawn=''

  function lid(e,amount){
    // Skin-coloured upper lid sliding down over the painted eye, with a lash line on its edge.
    const cx=X(e.cx),cy=Y(e.cy),rx=e.rx*sx,ry=e.ry*sy
    g.save()
    g.beginPath();g.ellipse(cx,cy,rx*1.2,ry*1.22,0,0,Math.PI*2);g.clip()
    const edge=cy-ry*1.25+ry*2.5*amount
    const fill=g.createLinearGradient(0,cy-ry*1.3,0,cy+ry*1.3)
    fill.addColorStop(0,e.top);fill.addColorStop(1,e.low)
    g.fillStyle=fill
    g.beginPath();g.moveTo(cx-rx*1.4,cy-ry*1.5);g.lineTo(cx+rx*1.4,cy-ry*1.5)
    g.lineTo(cx+rx*1.4,edge-ry*.18);g.quadraticCurveTo(cx,edge+ry*.42,cx-rx*1.4,edge-ry*.18);g.fill()
    g.restore()
    if(amount>.25){
      g.strokeStyle=spec.ink;g.lineCap='round';g.lineWidth=Math.max(3,ry*.16)
      const y=Math.min(edge,cy+ry*.9), w=rx*Math.sqrt(Math.max(.15,1-((y-cy)/(ry*1.05))**2))
      g.beginPath();g.moveTo(cx-w*.98,y-ry*.06);g.quadraticCurveTo(cx,y+ry*.26,cx+w*.98,y-ry*.06);g.stroke()
    }
  }
  function cover(e,scale=1.24){
    const cx=X(e.cx),cy=Y(e.cy),rx=e.rx*sx,ry=e.ry*sy
    const fill=g.createLinearGradient(0,cy-ry*1.3,0,cy+ry*1.3)
    fill.addColorStop(0,e.top);fill.addColorStop(1,e.low)
    g.save();g.filter='blur(2.2px)';g.fillStyle=fill
    g.beginPath()
    if(spec.parts)g.roundRect(cx-rx*1.9,cy-ry*1.6,rx*3.8,ry*3.2,rx*.42)
    else g.ellipse(cx,cy,rx*scale,ry*scale,0,0,Math.PI*2)
    g.fill();g.restore()
  }
  function smileArc(e,amount){
    const cx=X(e.cx),cy=Y(e.cy),rx=e.rx*sx,ry=Math.max(e.ry,e.rx*.75)*sy
    g.strokeStyle=spec.ink;g.lineCap='round';g.lineWidth=Math.max(5,rx*.24)
    g.beginPath();g.moveTo(cx-rx*.82,cy+ry*.22);g.quadraticCurveTo(cx,cy-ry*(.25+.75*amount),cx+rx*.82,cy+ry*.22);g.stroke()
  }
  function sparkle(e,amount){
    const cx=X(e.cx),cy=Y(e.cy),rx=e.rx*sx,ry=e.ry*sy
    const x=cx-rx*.18, y=cy-ry*.34, r=Math.min(rx,ry)*.42*amount
    g.fillStyle='#fffef6'
    g.beginPath();g.moveTo(x,y-r);g.quadraticCurveTo(x,y,x+r*.66,y);g.quadraticCurveTo(x,y,x,y+r)
    g.quadraticCurveTo(x,y,x-r*.66,y);g.quadraticCurveTo(x,y,x,y-r);g.fill()
    g.beginPath();g.arc(cx+rx*.3,cy+ry*.28,r*.22,0,Math.PI*2);g.fill()
  }
  function roundEyes(e,amount){
    // The sage's sleepy slits pop open in surprise.
    cover(e,1.5)
    const cx=X(e.cx),cy=Y(e.cy),r=e.rx*sx*.52*(.7+.3*amount)
    g.fillStyle=spec.ink
    g.beginPath();g.ellipse(cx,cy-r*.08,r*.78,r,0,0,Math.PI*2);g.fill()
    g.fillStyle='#fffef8'
    g.beginPath();g.arc(cx-r*.26,cy-r*.42,r*.3,0,Math.PI*2);g.fill()
    g.beginPath();g.arc(cx+r*.28,cy+r*.3,r*.12,0,Math.PI*2);g.fill()
  }
  function brow(b,lift,arch){
    const cx=X(b.cx),cy=Y(b.cy),len=b.len*sx,th=b.thick*sy
    g.save();g.filter='blur(2px)';g.fillStyle=b.skin
    g.beginPath();g.ellipse(cx,cy,len*1.25,th*2.6,b.tilt,0,Math.PI*2);g.fill();g.restore()
    // A friendly arch replaces the painted worried brow; inner ends no longer pinch upward.
    const y=cy-lift*th*2.2, dir=Math.sign(b.tilt)||1
    g.strokeStyle=spec.ink;g.lineCap='round';g.lineWidth=th*1.05
    g.beginPath()
    g.moveTo(cx-len*.92,y+th*(.55+dir*.25))
    g.quadraticCurveTo(cx,y-th*(1.3+arch*1.2),cx+len*.92,y+th*(.55-dir*.25))
    g.stroke()
  }

  function draw(blink,smile,wow){
    const q=[blink,smile,wow].map(v=>Math.round(v*20)).join()
    if(q===drawn)return
    drawn=q
    g.clearRect(0,0,W,H)
    const closed=Math.max(blink,smile)
    for(const {part,position,scale,offset} of eyeRest){
      // Exported eye geometry shares the body's origin. Close about each eye's own centre.
      const height=Math.max(.04,1-closed*.98)
      part.scale.copy(scale);part.scale.y*=height
      part.position.copy(position).addScaledVector(offset,1-height)
      part.visible=closed<.98&&smile<=.5
    }
    for(const b of brows)brow(b,wow*.9+smile*.25,smile*.4+wow*.2)
    for(const e of spec.eyes.map((_,i)=>eyes[i])){
      if(smile>.5){
        cover(e)
        smileArc(e,(smile-.5)*2)
      }else if(spec.sleepy&&wow>.3&&blink<.5){
        roundEyes(e,wow)
      }else if(spec.parts){
        if(closed>.9){cover(e,1.36);smileArc(e,0)}
        else{
          if(blink>.02){
            g.save();g.globalAlpha=Math.min(1,blink*6);cover(e);g.restore()
          }
          if(wow>.2&&blink<.3)sparkle(e,wow)
        }
      }else{
        if(blink>.02)lid(e,blink)
        if(wow>.2&&blink<.3)sparkle(e,wow)
      }
    }
    if(globalThis.__faceDebug){
      g.lineWidth=2;g.strokeStyle='#00ffff'
      for(const e of eyes){g.beginPath();g.ellipse(X(e.cx),Y(e.cy),e.rx*sx,e.ry*sy,0,0,Math.PI*2);g.stroke()
        for(const [c,dy] of [[e.top,-1.45],[e.low,1.5]]){g.fillStyle=c;g.strokeStyle='#ff00ff';g.beginPath();g.arc(X(e.cx),Y(e.cy+e.ry*dy),7,0,7);g.fill();g.stroke()}
        g.strokeStyle='#00ffff'}
      g.strokeRect(1,1,W-2,H-2)
    }
    texture.needsUpdate=true
  }
  draw(0,0,0)
  return {draw,decal,dispose(){geometry.dispose();material.dispose();texture.dispose()}}
}
