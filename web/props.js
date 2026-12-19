// Stage props share the character's lights, grade, projection and depth buffer.
import * as T from './vendor/scene.js'
const clamp=x=>Math.max(0,Math.min(1,x))
const smooth=x=>(x=clamp(x),x*x*(3-2*x))
const {sin,cos,PI}=Math
let shade=()=>{}
function material(color,rough=.46,extra={}){
  const m=new T.MeshStandardMaterial({color,roughness:rough,metalness:.02,...extra})
  shade(m)
  return m
}
function add(parent,geo,color,x=0,y=0,z=0,rough=.46,extra){
  const part=new T.Mesh(geo,color.isMaterial?color:material(color,rough,extra))
  part.position.set(x,y,z)
  parent.add(part)
  return part
}
function oval(parent,radii,color,...position){
  const part=add(parent,new T.SphereGeometry(1,30,22),color,...position)
  part.scale.set(...radii)
  return part
}

// Lunch for the sage: falls from above the cloud wall and settles into his arms, in frame.
function fish(root){
  const body=new T.Group(),tail=new T.Group()
  root.add(body);body.add(tail)
  tail.position.x=.12
  for(const side of [-1,1]){
    const flap=oval(tail,[.076,.029,.019],0xff6423,.029,.037*side,0,.36)
    flap.rotation.z=side*.72
  }
  oval(body,[.15,.089,.082],0xff9327,0,0,0,.3)
  oval(body,[.118,.045,.066],0xffdb85,-.005,-.047,0,.3)
  oval(body,[.06,.028,.014],0xff6324,.022,.079,0,.46).rotation.z=.13
  for(let i=0;i<5;i++){
    const scale=add(body,new T.TorusGeometry(.03,.004,8,20,PI),0xffc06a,.02+i*.028-.06,.01,.07,.5)
    scale.rotation.set(0,0,PI/2)
  }
  for(const d of [1,-1]){
    const fin=oval(body,[.052,.024,.012],0xff6a21,.041,-.006,d*.075)
    fin.rotation.z=-.49
    oval(body,[.035,.038,.018],0xfffcde,-.071,.017,d*.065,.24)
    oval(body,[.018,.021,.01],0x211712,-.082,.016,d*.081,.18)
    oval(body,[.006,.006,.004],0xffffff,-.086,.025,d*.091)
  }
  const mouth=add(body,new T.TorusGeometry(.013,.005,12,28),0xdf450f,-.137,-.01,.023)
  mouth.rotation.y=-1.22
  return (phase,elapsed,still)=>{
    const holding=phase==='encore'
    body.visible=still?phase==='reward':(phase==='reward'&&elapsed>1.75)||holding
    if(!body.visible)return
    const p=holding||still?1:clamp((elapsed-1.75)/.95)
    const land=smooth(p)
    // From just under the top of frame, a spinning arc down into the sleeves at chest height.
    body.position.set(.2-.17*land+.04*sin(PI*p),1.02-.6*land+.08*sin(PI*p),.62)
    body.rotation.set(.2*sin(elapsed*2),-.5+.3*sin(3*p),-.3+PI*2*(1-land)+.1*sin(elapsed*4))
    tail.rotation.y=sin(elapsed*(p<1?28:9))*(p<1?.6:.35)
    body.scale.setScalar(.85*smooth(p*5))
  }
}

// A fritter piece in the gull's beak from the snatch until it lands and gulps.
function fritter(root,source) {
  const beak=source.getObjectByName('tripo_part_9')
  const piece=new T.Group()
  root.add(piece)
  const dough=material(0xe28a22,.72)
  const pale=material(0xf6b548,.68)
  for(const side of [-1,1]){
    const stick=add(piece,new T.CapsuleGeometry(.032,.22,10,24),side===1?dough:pale,side*.028,0,0)
    const attr=stick.geometry.attributes.position
    for(let i=0;i<attr.count;i++){
      const x=attr.getX(i), y=attr.getY(i), z=attr.getZ(i)
      const bump=.07*sin(y*90+x*140)+.05*sin(z*120+y*170)
      attr.setXYZ(i,x*(1+bump),y,z*(1+bump))
    }
    stick.geometry.computeVertexNormals()
    for(let i=1;i<=14;i++)oval(stick,[.003,.0045,.002],0xfff0c0,.024*sin(i*57),.1*cos(i*2.08),.028)
  }
  const at=new T.Vector3(), tip=new T.Vector3()
  if(beak){beak.geometry.computeBoundingBox();beak.geometry.boundingBox.getCenter(tip)}
  return (phase,elapsed,still)=>{
    piece.visible=!!beak&&!still&&phase==='reward'&&elapsed>1.62&&elapsed<3.35
    if(!piece.visible)return
    beak.localToWorld(at.copy(tip))
    piece.position.copy(at).add(new T.Vector3(0,-.015,.06))
    piece.rotation.set(.2,.1,PI/2+.25*sin(elapsed*9))
    piece.scale.setScalar(smooth((elapsed-1.62)/.12)*(1-smooth((elapsed-3.1)/.25)))
  }
}

function label(){
  const c=document.createElement('canvas')
  c.width=1024;c.height=192
  const g=c.getContext('2d')
  g.fillStyle='#fff5dc';g.fillRect(0,0,1024,192)
  g.fillStyle='#c4352a';g.fillRect(0,0,1024,22);g.fillRect(0,170,1024,22)
  g.fillStyle='#1d6b45';g.fillRect(0,26,1024,6);g.fillRect(0,160,1024,6)
  // The label wraps the whole bottle; the front quarter faces the camera.
  for(const x of [256,768]){
    g.fillStyle='#b72f24';g.font='900 84px "Noto Serif SC",SimSun,serif';g.textAlign='center';g.textBaseline='middle'
    g.fillText('麦芽汽水',x,100)
    g.strokeStyle='#d99a2a';g.lineWidth=5
    for(const s of [-1,1]){
      g.beginPath();g.moveTo(x+s*215,128);g.quadraticCurveTo(x+s*230,78,x+s*218,48);g.stroke()
      for(let i=0;i<4;i++){g.beginPath();g.ellipse(x+s*(222-i*2),118-i*20,6,11,s*.5,0,7);g.fillStyle='#e3a634';g.fill()}
    }
  }
  const t=new T.CanvasTexture(c)
  t.colorSpace=T.SRGBColorSpace
  t.anisotropy=8
  return t
}

// A green glass malt-soda bottle: lathe glass, amber soda, wrapped label, crimped cap.
function bottle(){
  const group=new T.Group()
  const outline=[[0,0],[.043,0],[.048,.008],[.049,.13],[.046,.152],[.03,.185],[.019,.205],[.0175,.245],[.021,.25],[.021,.258],[.016,.262],[0,.262]]
  const glass=new T.MeshStandardMaterial({color:0x2f9a5c,roughness:.08,metalness:0,transparent:true,opacity:.58,
    emissive:0x0c3a22,emissiveIntensity:.35,depthWrite:false})
  shade(glass)
  const lathe=new T.LatheGeometry(outline.map(([r,y])=>new T.Vector2(r,y)),40)
  const shell=new T.Mesh(lathe,glass);shell.renderOrder=3;group.add(shell)
  const soda=new T.LatheGeometry([[0,.006],[.042,.006],[.044,.13],[.04,.15],[.026,.18],[0,.18]].map(([r,y])=>new T.Vector2(r,y)),32)
  group.add(new T.Mesh(soda,material(0xb8651d,.3,{emissive:0x3a1404,emissiveIntensity:.4})))
  const band=new T.Mesh(new T.CylinderGeometry(.0505,.0505,.072,48,1,true),new T.MeshStandardMaterial({map:label(),roughness:.55}))
  shade(band.material)
  band.position.y=.078;band.rotation.y=-PI/2;group.add(band)
  const cap=add(group,new T.CylinderGeometry(.0225,.0225,.014,24),0xd6a531,0,.267,0,.28,{metalness:.55})
  for(let i=0;i<12;i++){
    const crimp=add(cap,new T.BoxGeometry(.006,.016,.006),0xb8861d,.023*cos(i/12*2*PI),0,.023*sin(i/12*2*PI),.3,{metalness:.5})
    crimp.rotation.y=-i/12*2*PI
  }
  const shine=add(group,new T.PlaneGeometry(.008,.1),0xffffff,-.03,.1,.044,.1,{transparent:true,opacity:.45,emissive:0xffffff,emissiveIntensity:.6})
  shine.renderOrder=4
  return group
}

function foam(parent){
  const puffs=[]
  for(let i=0;i<14;i++){
    const p=oval(parent,[1,1,1],0xfffaf0,0,0,0,.9)
    p.userData={a:i*2.4,r:.008+(i%4)*.004,drip:i%3===0}
    puffs.push(p)
  }
  return (amount,t)=>{
    for(const p of puffs){
      const {a,r,drip}=p.userData
      const grow=clamp(amount*1.6-a*.03)
      p.visible=grow>0
      if(!p.visible)continue
      const s=r*(1+.9*grow)
      const fall=drip?clamp(amount*1.4-.3)*.12:0
      p.position.set(.014*cos(a)*(1+grow),.27+.02*grow+.012*sin(a*3)-fall,.014*sin(a)*(1+grow))
      p.scale.setScalar(s*(1+.08*sin(t*9+a)))
    }
  }
}

function toast(root,source){
  const hand=source.getObjectByName('R_Hand')
  const mine=bottle(), theirs=bottle()
  root.add(mine);root.add(theirs)
  const froth=[foam(mine),foam(theirs)]
  const at=new T.Vector3()
  return (phase,elapsed,still)=>{
    const t=still?1.6:elapsed
    const active=!!hand&&(phase==='reward'||phase==='miss'||phase==='action')
    mine.visible=active&&(phase!=='reward'||t<3.9)
    theirs.visible=active&&phase==='reward'&&t>.25&&t<3.6
    if(!mine.visible)return
    hand.getWorldPosition(at)
    mine.position.copy(at).add(new T.Vector3(-.04,-.075,.075))
    const clink=phase==='reward'?smooth((t-.45)/.5):0
    const hit=phase==='reward'?Math.exp(-(((t-1)*7)**2)):0
    mine.rotation.set(.05,.4,-.08+.4*clink+.12*hit*sin(t*40))
    mine.scale.setScalar(phase==='action'?1.1:1.2*smooth(t/.3))
    froth[0](phase==='reward'?clamp((t-1)/1.2):0,t)
    if(theirs.visible){
      // The visitor's bottle swings in from the right and meets ours at the shoulder.
      const meet=mine.position.clone().add(new T.Vector3(-.15,.03,.03))
      const from=new T.Vector3(-.8,.12,.45)
      theirs.position.lerpVectors(from,meet,smooth((t-.25)/.75))
      theirs.position.y+=.05*sin(PI*clamp((t-.25)/.75))
      theirs.rotation.set(.05,-.4,-.5*clink-.12*hit*sin(t*40))
      theirs.scale.setScalar(1.2*smooth((t-.25)/.25)*(1-smooth((t-3.3)/.3)))
      froth[1](clamp((t-1.05)/1.2),t)
    }
  }
}

export function props(scene,key,source,look){
  shade=look?m=>look.patch(m,key+':prop'):()=>{}
  const action=key==='gull'?fritter(scene,source):key==='taoist'?fish(scene):key==='brewer'?toast(scene,source):null
  const present=gift(scene,key)
  return (phase,t,still)=>{
    action?.(phase,t,still)
    present(phase,t,still)
  }
}

// Closed keepsake parcel. Its motion is visual only; room.js owns the single claim request.
function gift(scene,key){
  const parcel=new T.Group(), magic=new T.Group()
  scene.add(parcel,magic)
  const color={brewer:0x216f4b,gull:0x267591,taoist:0x50786c,wind:0xc64536}[key]
  add(parcel,new T.BoxGeometry(.27,.22,.21),0xffe6b7,0,0,0,.7)
  add(parcel,new T.BoxGeometry(.287,.035,.227),color,0,.116,0,.55)
  add(parcel,new T.BoxGeometry(.036,.255,.23),0xe7b656,0,.012,0,.35)
  add(parcel,new T.BoxGeometry(.29,.255,.029),0xe7b656,0,.012,0,.35)
  for(const side of [-1,1]){
    const bow=add(parcel,new T.TorusGeometry(.038,.009,8,24),0xe7b656,side*.034,.157,0,.32)
    bow.rotation.set(PI/2,side*.35,side*.4)
    bow.scale.set(1.3,.7,1)
  }
  const seal=add(parcel,new T.CylinderGeometry(.027,.027,.006,24),color,0,.012,.122)
  seal.rotation.x=PI/2
  const wisps=[]
  for(let i=0;i<12;i++){
    const cloud=key==='taoist'
    const part=oval(magic,cloud?[.075,.04,.035]:[.016,.006,.009],cloud?0xeaf7ee:i%2?0xffd084:0xffeee0)
    part.userData.restScale=part.scale.clone()
    wisps.push(part)
  }
  return (phase,t,still)=>{
    const active=['gift','gift-send','gift-received','gift-error'].includes(phase)
    parcel.visible=active;magic.visible=active
    if(!active)return
    const sending=phase==='gift-send',received=phase==='gift-received'
    const p=still||phase!=='gift'?1:smooth(t/1.65)
    const send=sending?(still?1:smooth(t/1.35)):received?1:0
    const wind=key==='wind',sage=key==='taoist',gull=key==='gull'
    // Ready pose holds indefinitely. Confirmation starts one outward arc; receipt points down.
    const x=wind?.32+.18*(1-p)*cos(p*PI*2):gull?-.17:-.035
    const y=wind?.28+.31*(1-p)*sin(p*PI):gull?.39:sage?.39:.25
    parcel.position.set(x,y+(sage?.48*(1-p):.10*(1-p))-.17*send,.39+.25*send)
    parcel.position.x+=send*.09
    parcel.position.y+=still?0:.009*sin(t*2.6)*(1-send)
    parcel.rotation.set(-.08-.13*send,wind?(1-p)*PI*2:-.12,(wind?.5:sage?-.24:.13)*(1-p))
    parcel.scale.setScalar((.7+.3*p)*(1+.18*send)*(key==='brewer'?.85:1))
    if(received)parcel.scale.multiplyScalar(1-(still?1:smooth(t/.75)))
    for(let i=0;i<wisps.length;i++){
      const a=i*2.399+(still?0:t*(sage?.4:1.5)),r=.2+.14*(1-p)
      const part=wisps[i]
      part.position.set(parcel.position.x+r*cos(a),parcel.position.y+.07*sin(a*1.7),.32+.13*sin(a))
      part.rotation.z=a
      const fade=received?0:phase==='gift-error'?.3:1
      part.scale.copy(part.userData.restScale).multiplyScalar(fade*(sage?1-p*.7:.6+.4*sin(i+t)))
    }
  }
}
