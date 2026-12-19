// The supplied GLBs all face +X. Keep the sources intact; pose each copy in memory.
import * as T from './vendor/scene.js'
import { props } from './props.js'
import { buildFace } from './face.js'

const PI = Math.PI, sin = Math.sin, cos = Math.cos
const vector = (x, y, z) => new T.Vector3(x, y, z)
const clamp = t => Math.min(1, Math.max(0, t))
const smooth = t => (t=clamp(t), t*t*(3-2*t))
const pulse = (t, delay, seconds) => sin(PI * clamp((t-delay)/seconds))
const window_ = (t,a,b,fade=.2) => smooth((t-a)/fade)*(1-smooth((t-b)/fade))
const axis = vector(0,0,1)
const yaw = vector(0,1,0)
const restAngle = {brewer:.12, gull:-.13, taoist:.075, wind:.04}
const loader = new T.GLTFLoader()
const TALK = ['greeting','intro','ask','answer','fact','story','reward','encore','miss','invite','refer','goodbye','last','declined','action']

const lighting=fetch('/art/v7/lighting.json').then(r=>r.json()).catch(()=>({}))

// A per-world grade on top of lighting.json: ambient tint, a screen-space rim in the
// backdrop's light colour, and ground occlusion so feet and robes sit on the floor.
const GRADE = {
  gull:  {tint:'#fff1dd', amount:.12, sky:'#cfe6f2', rim:1.05, ao:.5, aoRange:.1},
  wind:  {tint:'#ffcfb7', amount:.26, sky:'#c9a7e6', rim:1.65, ao:.52, aoRange:.16},
  taoist:{tint:'#e6f2ef', amount:.15, sky:'#d8eef0', rim:.85, ao:.42, aoRange:.12},
  brewer:{tint:'#ffdcae', amount:.2,  sky:'#ffe2b8', rim:1.25, ao:.5, aoRange:.1},
}

function lightRig(scene, profile, key) {
  const k=profile.key || {color:'#ffefd4', intensity:2.1, dir:[-.6,.7,.48]}
  const fill=profile.fill || {color:'#d2ecff', intensity:.63}
  const rim=profile.rim || {color:'#ffcb89', intensity:1.9, dir:[.46,.44,-.72]}
  const grade=GRADE[key]||GRADE.gull
  scene.add(new T.HemisphereLight(grade.sky||profile.ambient||'#fffaf6',new T.Color(profile.tone||'#fff6ec'),1.62))
  for(const lamp of [k,fill,rim]){
    const light=new T.DirectionalLight(lamp.color,lamp.intensity*(lamp===rim?1.18:1))
    light.position.set(...(lamp.dir||[-k.dir[0],.32,.88]))
    scene.add(light)
  }
}

// One shader patch shared by every material of a figure (and its face decal), so a
// vertex bend, rim light and grade stay identical across the body and its overlays.
function shading(key, profile, bend, uniforms) {
  const grade=GRADE[key]||GRADE.gull
  const rim=profile.rim||{color:'#ffcb89',dir:[.46,.44,-.72]}
  const dir=vector(rim.dir[0],rim.dir[1]*.6,0).normalize()
  const shared={
    uRim:{value:new T.Color(rim.color).multiplyScalar(grade.rim)}, uRimDir:{value:dir},
    uTint:{value:new T.Color(grade.tint)}, uTintAmount:{value:grade.amount},
    uAO:{value:grade.ao}, uAORange:{value:grade.aoRange}, uGround:{value:0}, ...uniforms
  }
  return {shared, patch(material, cacheKey=key){
    material.customProgramCacheKey=()=>cacheKey+(bend?':bend':'')
    material.onBeforeCompile=shader=>{
      Object.assign(shader.uniforms,shared)
      shader.vertexShader=`
        uniform float uTime,uGesture,uTalk,uGround; uniform vec3 uPlay;
        varying float vGroundY;
        mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
      `+shader.vertexShader
        .replace('#include <begin_vertex>','#include <begin_vertex>\n'+(bend||''))
        .replace('#include <project_vertex>','#include <project_vertex>\n vGroundY=(modelMatrix*vec4(transformed,1.)).y-uGround;')
      shader.fragmentShader=`
        uniform vec3 uRim,uRimDir,uTint; uniform float uTintAmount,uAO,uAORange;
        varying float vGroundY;
      `+shader.fragmentShader.replace('#include <opaque_fragment>',`
        {
          vec3 n=normalize(normal), v=normalize(vViewPosition);
          float fres=pow(1.-clamp(dot(n,v),0.,1.),2.4);
          float side=clamp(dot(n.xy,uRimDir.xy)*.6+.5,0.,1.);
          outgoingLight=mix(outgoingLight,outgoingLight*uTint*1.06,uTintAmount);
          outgoingLight+=uRim*fres*side*.55;
          outgoingLight*=mix(uAO,1.,smoothstep(0.,uAORange,vGroundY));
        }
        #include <opaque_fragment>`)
    }
    material.needsUpdate=true
  }}
}

// Pivot at an anatomical joint, not the shared origin of the exported parts.
function pivot(source, ids, x, y, z) {
  const joint = new T.Group()
  joint.position.set(x,y,z)
  source.add(joint)
  source.updateMatrixWorld(true)
  for (const id of ids) {
    const mesh = source.getObjectByName('tripo_part_'+id)
    if (mesh) joint.attach(mesh)
  }
  return joint
}

function rigGull(source) {
  const wing = pivot(source, [4], .03,.462,.169)
  const other = pivot(source, [2,7,10], .03,.465,-.162)
  const tuft = pivot(source, [8,15], .163,.85,0)
  const tail = pivot(source, [3], -.12,.297,0)
  return ({t,ask,talking,fly,guide,present=0,send=0}) => {
    const beat = fly ? sin(t*19) : 0
    wing.rotation.x = -.034*ask*(1+sin(t*3.6))-.42*fly*(.6+.4*beat)-.2*guide-.38*present-.18*send
    wing.rotation.z = .035*ask+.34*fly*(.5+.5*beat)+.3*guide+.24*present
    other.rotation.z = .04*talking+.34*fly*(.5+.5*beat)+.12*guide+.18*present
    tail.rotation.z = .07*sin(t*3)+.2*fly
    tuft.rotation.z = .08*sin(t*4.1)+.16*talking+.25*fly
  }
}

function rigBrewer(source) {
  source.updateMatrixWorld(true)
  function joint(name,worldAxis) {
    const bone = source.getObjectByName(name)
    const local = worldAxis.clone().applyQuaternion(bone.getWorldQuaternion(new T.Quaternion()).invert())
    const rest = bone.quaternion.clone()
    return value => bone.quaternion.setFromAxisAngle(local,value).premultiply(rest)
  }
  const head = joint('Head',yaw)
  const left = joint('L_Upperarm',vector(1,0,0))
  const right = joint('R_Upperarm',vector(1,0,0))
  const elbow = joint('R_Forearm',axis)
  const otherElbow = joint('L_Forearm',axis)
  const thighL=joint('L_Thigh',axis),thighR=joint('R_Thigh',axis)
  return ({t,ask,talking,toast,guide,present,send,stride=0}) => {
    const wave = (.5+.5*sin(4.75*t))*ask*(1-guide)
    const lift = Math.max(toast,guide*(.55+.45*sin(t*3.1)))
    right(-.08-.4*wave-1.75*lift-1.05*present-.18*send-.23*stride)
    left(.08+.19*wave+.35*lift+1.05*present+.18*send-.23*stride)
    elbow(.11*ask+.9*lift+.62*present)
    otherElbow(-.62*present)
    thighL(.48*stride);thighR(-.48*stride)
    head(.09*sin(1.7*t)+talking*.024-.15*lift)
  }
}

// The seal and the spiral each arrive as one continuous mesh. Give the vertices
// smooth, position-based joint weights. All deformation runs on the GPU.
const BEND = {
  taoist: `
    float neck = smoothstep(.49,.63,position.y);
    float nod = (.028*sin(uTime*2.1)+uTalk*.041 + .13*uGesture)*neck;
    float tilt = (.056*sin(uTime*1.6)-.17*uGesture)*neck;
    transformed.xy = vec2(.0,.58)+rot(nod)*(transformed.xy-vec2(.0,.58));
    transformed.yz = vec2(.58,.0)+rot(tilt)*(transformed.yz-vec2(.58,.0));
    float sleeve = smoothstep(.18,.33,position.z)*(1.-smoothstep(.49,.58,position.y));
    transformed.yz = vec2(.41,.19)+rot(-sleeve*(.043*sin(uTime*3.)+.38*uGesture))*(transformed.yz-vec2(.41,.19));
    float tail = smoothstep(.24,.38,-position.z)*(1.-smoothstep(.49,.56,position.y));
    transformed.y += tail*.033*sin(3.7*uTime);
    transformed.x += .145*sleeve*uGesture;
    transformed.z -= .067*sleeve*uGesture;
  `,
  wind: `
// Deform the hollow model in its local coordinates, before the spiral twist.
#ifdef TONGUE
  float reach=uPlay.z;
  vec3 hinge=vec3(.254,.274,-.081);
  transformed=hinge+reach*(position-hinge);
  float tip=clamp((.282-position.y)/.126,0.,1.);
  transformed.x+=reach*.037*tip*tip;
  transformed.y+=reach*tip*(.014*sin(uTime*10.)+.09*position.z);
  transformed.z+=reach*tip*.012*sin(uTime*7.);
#else
  bool leftEye=position.z>0.;
  float lid=leftEye?uPlay.x:uPlay.y;
  float dx=(position.z-(leftEye?.087:-.092))/.086;
  float cy=leftEye?.428:.44;
  float dy=position.y-cy;
  float mask=smoothstep(.187,.225,position.x)*(1.-smoothstep(.091,.123,abs(dy)))*(1.-smoothstep(.94,1.19,abs(dx)));
  mask*=smoothstep(.303,.33,position.y);
  float arch=cy-.004-.042*dx*dx;
  transformed.y=mix(position.y,arch+.095*dy,lid*mask);
  transformed.x-=.009*mask*lid;
  #ifdef USE_COLOR
    float ink=(1.-smoothstep(.059,.079,abs(dy)))*smoothstep(.215,.24,position.x);
    float eyebrow=smoothstep(.539,.558,position.y);
    vec3 shut=mix(vec3(.71,.04,.015),vec3(.023,.009,.005),ink);
    vColor.rgb=mix(vColor.rgb,shut,smoothstep(.56,.91,lid)*mask*(1.-eyebrow));
  #endif
#endif

    float h=clamp((position.y-.5)*2.,-1.,1.);
    float twist=h*(.19*sin(2.6*uTime)+.59*uGesture);
    transformed.xz=rot(twist)*transformed.xz;
    transformed.z+=h*h*(.039*sin(uTime*2.9+position.y)+.064*uGesture);
    transformed.y+=h*(.018*sin(uTime*3.5)+.051*uGesture+uTalk*.012);
  `
}

function rigSculpture(key, uniforms) {
  return ({t,ask,show,talking,guide,push,present=0,send=0})=>{
    uniforms.uTime.value=t
    uniforms.uGesture.value=key==='taoist'
      ? .5*guide*(.5+.5*sin(3.4*t))+push
      : .32*ask*(.5+.5*sin(3*t))+.45*guide*sin(4.4*t)+pulse(show,.08,1.1)-.42*pulse(show,1.18,.76)+.72*pulse(show,2.5,1.1)+present*(.16*sin(t*3.2)+.35*send)
    uniforms.uTalk.value=talking
  }
}

// Expression targets per beat. Room sets a mood for answers; the rest follows the phase.
function moodTarget(key,phase,mood,e){
  let smile=0,wow=0
  if(['encore','goodbye','refer','last','pose','greeting'].includes(phase))smile=1
  if(phase==='answer'||phase==='declined'){smile=mood==='happy'?1:0;wow=mood==='oops'?.75:mood==='wow'?1:0}
  if(phase==='reward'){
    if(key==='gull'){wow=e<1.7?1:0;smile=e>=1.7?1:0}
    else if(key==='wind'){wow=e<.5?1:0;smile=e>=.5?1:0}
    else if(key==='taoist'){wow=e>1.2?1:0}
    else {smile=e>.9?1:0;wow=e<=.9?.8:0}
  }
  if(phase==='miss'){wow=e<1?.7:0;smile=e>=1.4?1:0}
  if(phase==='fact')smile=mood==='happy'?.0:0
  if(phase==='action')wow=.25
  return {smile,wow}
}

// The figure is one world unit high. Camera frustum leaves room to bow, jump and spin.
async function createFigure(key) {
  const {scene:source} = await loader.loadAsync('/models/'+key+'.glb')
  const bounds = new T.Box3().setFromObject(source,true)
  const height = bounds.max.y-bounds.min.y
  const profile=(await lighting)[key]||{}
  const uniforms={uPlay:{value:vector(0,0,0)},uTime:{value:0},uGesture:{value:0},uTalk:{value:0}}
  const look=shading(key,profile,BEND[key],uniforms)
  source.traverse(mesh=>{if(mesh.isMesh)look.patch(mesh.material)})
  const rig = ({gull:rigGull,brewer:rigBrewer}[key] || (()=>rigSculpture(key,uniforms)))(source,key)
  const root = new T.Group(), facing = new T.Group()
  facing.add(source)
  facing.rotation.y = -PI/2
  facing.scale.setScalar(1/height)
  facing.position.y=-bounds.min.y/height
  root.add(facing)
  const scene = new T.Scene()
  scene.add(root)
  lightRig(scene,profile,key)
  if(key==='wind'){
    const geometry=new T.SphereGeometry(1,28,20)
    geometry.scale(.022,.051,.044)
    geometry.translate(.28,.231,-.084)
    const pink=new T.MeshStandardMaterial({color:0xff4c70,roughness:.38})
    look.patch(pink,'tongue')
    const compile=pink.onBeforeCompile
    pink.onBeforeCompile=shader=>{
      compile(shader)
      shader.vertexShader='#define TONGUE\n'+shader.vertexShader
    }
    source.add(new T.Mesh(geometry,pink))
  }
  const plain=shading(key,profile,null,uniforms)
  const animateProps = props(scene,key,source,plain)
  let face=null, mood='neutral', expr={smile:0,wow:0,blink:0}, nextBlink=2.6, lastT=0
  function pose(t,phase,elapsed,still=false) {
    const e=elapsed
    const show = (phase==='reward'||phase==='miss') && !still ? e : -1
    const posed=phase==='pose'
    const gifting=phase.startsWith('gift')
    const present=gifting?1:0
    const send=phase==='gift-send'?(still?1:smooth(e/1.35)):phase==='gift-received'?1:0
    const leaving=phase==='return'&&!still ? smooth(e/1.38):0
    const listening=phase==='listen'&&!still
    const waving=phase==='goodbye' || phase==='invite'
    if(posed)t=1.23
    const talking = !still && TALK.includes(phase) ? (.5+.5*sin(18.6*t+sin(3*t)))*(.6+.4*sin(4.7*t))*(phase==='action'?.5:1) : 0
    const guide = !still && phase==='action' ? smooth(e/.5) : 0
    const ask = posed ? 1.3 : (!still && waving) ? smooth(e/.3) : 0
    if (still) t=0
    const entrance = !still && phase==='opening' ? 1-smooth((e-1.01)/1.14) : 0
    const arrive=still?1:smooth((e-1.01)/1.14)
    const stride=key==='brewer'&&entrance>0?sin(e*17)*entrance:0
    const happy = !still && phase==='answer' && mood==='happy' ? pulse(e,.05,.55) : 0
    const oops = !still && phase==='answer' && mood==='oops' ? pulse(e,.05,.9) : 0
    // Reward choreography, 3–4 s per resident. DOM layers (flight path, wall, skyline) live in show.js.
    let hop=0,spin=0,rise=0,lean=0,bank=0,scale=1,fly=0,toast=0,push=0
    if(show>=0){
      if(key==='gull'){
        fly=window_(show,.15,3.05,.15)
        bank=.35*sin(show*2.1)*fly
        hop=pulse(show,3.05,.45)
      }else if(key==='wind'){
        spin=2*PI*smooth((show-.12)/1.25)+(phase==='miss'?0:2*PI*smooth((show-1.6)/1.5))
        rise=.1*pulse(show,.1,2.9)
        hop=pulse(show,3.0,.4)*.5
      }else if(key==='taoist'){
        // Hidden behind the cloud wall, then bursts through and catches lunch.
        const burst=pulse(show,1.25,.55)
        scale=1+.12*burst
        lean=-.14*burst+.06*pulse(show,1.9,.9)
        push=.9*pulse(show,1.05,.6)+.35*window_(show,1.9,4,.3)
        hop=.4*pulse(show,1.25,.45)
      }else{
        toast=smooth(show/.55)*(1-smooth((show-3.2)/.5))
        hop=.6*pulse(show,1.0,.35)+.4*pulse(show,2.2,.4)
        lean=.05*pulse(show,.95,.3)
      }
    }
    const missWobble = phase==='miss' ? .08*sin(e*7)*(1-smooth(e/1.6)) : 0
    const bow = pulse(show,key==='wind'?3.2:3.3,.6)*(key==='gull'?0:1)+(phase==='encore'&&!still?pulse(e,.2,.8):0)
    const sway = key==='wind'?.095:.025
    const guideSway = key==='wind' ? .14*sin(e*4.6)*guide : 0
    const tilt = listening ? .11+.045*sin(1.1*t) : posed?-.06:0
    const hover = key==='wind' ? .066+.025*sin(t*2.7)+rise : 0
    const jump = .105*hop+.085*happy
    root.rotation.set(
      .013*talking+.06*bow+.18*entrance-.068*hop+(listening?.14:0)+.05*leaving+lean+.06*guide*(key==='gull'?1:0)-.05*oops,
      restAngle[key]+.065*sin(t*1.47)-.54*entrance+(posed?-.32:0)+PI*smooth(leaving*1.9)+spin+(key==='wind'?0:.23*hop),
      sway*sin(2.2*t)+.017*talking+tilt+bank+guideSway+missWobble+.08*oops*sin(e*5)+(.12*happy)*(key==='gull'?-1:1)
    )
    const step=.038*Math.abs(sin(PI*5*(entrance+leaving)))
    root.position.set((key==='wind'?.06:.014)*sin(t*1.9)+.04*hop+.15*leaving+.05*guideSway,
        hover+jump+.038*entrance+step+.11*leaving,0)
    if(key==='wind'&&phase==='opening'){
      root.position.x+=.58*entrance
      root.position.y+=.12*entrance+.04*pulse(e,1.85,.55)
      root.rotation.z-=.35*entrance-.08*sin(e*9)*Math.exp(-4*Math.max(0,e-2.15))*smooth((e-2.15)/.15)
      root.rotation.y+=PI*2*arrive
    }
    if(key==='brewer'&&phase==='opening'){
      root.position.z-=.7*entrance
      root.position.y+=.035*Math.abs(stride)
      root.rotation.z+=.035*stride
    }
    if(gifting){
      root.rotation.y=restAngle[key]+.035*sin(t*1.5)
      root.rotation.x+=.09*send
      root.rotation.z+=key==='wind'?.06*sin(e*2.6)*(phase==='gift'?1-send:0):0
    }
    const bounce = (.011*sin(t*3.6)+.009*talking-.042*bow+.05*happy-.03*pulse(e,0,.12)*happy)*(key==='wind'?.3:1)
    root.scale.set(1-bounce*.35,1+bounce,1-bounce*.35).multiplyScalar((1-entrance*.2-.56*leaving)*scale)
    rig({t,show,ask:ask+(key==='gull'?.65*present:0),talking,still,fly,guide,toast,push:push+(key==='taoist'?.35*present+.3*send:0),present,send,stride})
    if(key==='wind'){
      const blink=still?0:pulse(t%3.8,2.7,.21)
      const wink=gifting&&!still?pulse(e,1.05,.32):0
      const tongue=phase==='gift'&&!still?window_(e,1.2,1.65,.14):0
      uniforms.uPlay.value.set(Math.max(blink,wink),blink,tongue)
    }
    animateProps(phase,e,still)
    // Eyes: periodic blinks plus a smoothed mood.
    if(face){
      const target=still?{smile:posed||gifting?1:0,wow:0}:gifting?{smile:1,wow:0}:moodTarget(key,phase,mood,e)
      const dt=Math.min(.1,Math.max(0,t-lastT));lastT=t
      const k=still||posed?1:Math.min(1,dt*9)
      expr.smile+=(target.smile-expr.smile)*k
      expr.wow+=(target.wow-expr.wow)*k
      if(!still&&t>nextBlink){expr.blinkAt=t;nextBlink=t+2.4+((t*7.31)%1)*2.6}
      expr.blink=still||expr.blinkAt==null?0:pulse(t-expr.blinkAt,0,.2)
      if(listening&&!still)expr.blink=Math.max(expr.blink,.18)
      face.draw(expr.blink,expr.smile,expr.wow)
    }
    look.shared.uGround.value=plain.shared.uGround.value=root.position.y-.02
    return hover+jump
  }
  // Fit the face decal on the exact rest pose the portrait pixels were measured on.
  pose(0,'rest',0,true)
  scene.updateMatrixWorld(true)
  try{
    if(key!=='wind')face=buildFace(key,source,view(),{
      patch:m=>look.patch(m,key+':face'),
      anchor:target=>target.isSkinnedMesh?source.getObjectByName('Head'):null
    })
  }catch(error){console.warn('face',error?.message);face=null}
  return {scene,pose,shadow:profile.shadow,setMood(m){mood=m||'neutral'}}
}

function rendererFor(canvas) {
  const gl = canvas.getContext('webgl2',{alpha:true,antialias:true,premultipliedAlpha:true})
  if (!gl) throw new Error('WebGL2 unavailable')
  const renderer = new T.WebGLRenderer({context:gl, canvas, antialias:true, alpha:true})
  renderer.setClearColor(0,0)
  return renderer
}

function view() {
  const camera = new T.OrthographicCamera(-.676,.676,1.176,-.176,.05,30)
  camera.position.set(0,0,5)
  camera.updateMatrixWorld(true)
  return camera
}

export async function portrait(key) {
  const canvas=document.createElement('canvas')
  const renderer=rendererFor(canvas), figure=await createFigure(key)
  renderer.setSize(1056,1056,false)
  figure.pose(0,'rest',0,true)
  renderer.render(figure.scene,view())
  const url=canvas.toDataURL('image/png')
  renderer.dispose()
  renderer.forceContextLoss()
  return url
}

// Development probe: render one figure at a fixed phase/time with a given mood.
export async function still(key,phase='rest',elapsed=0,mood='neutral',size=1056){
  const canvas=document.createElement('canvas')
  const renderer=rendererFor(canvas), figure=await createFigure(key)
  renderer.setSize(size,size,false)
  figure.setMood(mood)
  if(phase==='rest')figure.pose(0,'rest',0,true)
  else for(let t=0;t<=elapsed+1e-6;t+=.05)figure.pose(3+t,phase,t)
  renderer.render(figure.scene,view())
  const url=canvas.toDataURL('image/png')
  renderer.dispose();renderer.forceContextLoss()
  return url
}

export function stage(canvas, host) {
  let speed=1
  const camera = view(), cache=new Map()
  let renderer, figure, activeKey, serial=0, frame, born, phase, changed, previous=0, mood='neutral'
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const warm = async key => {
    if(!renderer) renderer=rendererFor(canvas)
    if(!cache.has(key)) cache.set(key, createFigure(key).catch(e=>{cache.delete(key);throw e}))
    return cache.get(key)
  }
  function lost(){
    // A lost context renders nothing while the canvas stays "3d". Fall back to the portrait.
    try{return !!renderer?.getContext?.().isContextLost?.()}catch{return true}
  }
  function resize(){
    if (!renderer) return
    // Resizing the drawing buffer clears it. Allocate for the biggest pose
    // once per viewport, so transitions between the world and notebook stay visible.
    const pixels=Math.round(Math.min(1480, Math.max(480, Math.min(innerHeight*.9,innerWidth*.57)*devicePixelRatio)))
    if(canvas.width!==pixels){
      renderer.setSize(pixels,pixels,false)
      if(figure&&!lost()){figure.pose(0,'rest',0,true);renderer.render(figure.scene,camera)}
    }
  }
  function loop(now) {
    frame=requestAnimationFrame(loop)
    if (['pose','countdown','postcard','finale'].includes(phase))return
    if (!figure || document.hidden || now-previous<(reduced.matches?250:16)) return
    if (lost()) return fallback()
    previous=now
    try {
      const elapsed=(now-changed)/1000
      figure.setMood(mood)
      const height=figure.pose((now-born)/1000,phase,elapsed*speed,reduced.matches)
      host.style.setProperty('--altitude', Math.round(height*100)/100)
      renderer.render(figure.scene,camera)
      if(host.dataset.render!=='3d')host.dataset.render='3d'
    } catch { fallback() }
  }
  function fallback() {
    cancelAnimationFrame(frame)
    host.dataset.render='portrait'
    figure=null
  }
  function cue(name) {
    phase=name
    changed=performance.now()
    if (name==='opening'||!born) born=changed
  }
  function hide(){
    ++serial
    fallback()
    activeKey=null
  }
  async function show(key,rate=1) {
    const current=++serial
    activeKey=key
    fallback()
    speed=rate
    cue('opening')
    try {
      const model=await warm(key)
      if(current!==serial) return
      if(lost()) return fallback()
      figure=model
      const shade=model.shadow
      if(shade){
        host.style.setProperty('--shade-opacity',shade.opacity)
        host.style.setProperty('--shade-blur',shade.blur+'px')
        host.style.setProperty('--cast-x',shade.offset[0]+'px')
        host.style.setProperty('--cast-y',shade.offset[1]+'px')
      }
      resize()
      frame=requestAnimationFrame(loop)
    } catch { if(current===serial) fallback() }
  }
  canvas.addEventListener('webglcontextlost', e=>{e.preventDefault();fallback()})
  canvas.addEventListener('webglcontextrestored',()=>{
    // Programs and textures are gone with the old context. Rebuild figures from scratch.
    cache.clear()
    if(activeKey)show(activeKey,speed)
  })
  window.addEventListener('resize',resize)
  function photo(){
    if(!figure||!renderer||lost())return null
    try{
      figure.setMood('happy')
      figure.pose(1.23,'pose',0,reduced.matches)
      renderer.render(figure.scene,camera)
      return canvas
    }catch{return null}
  }
  return {show,hide,cue,warm,photo,mood(name){mood=name||'neutral'}}
}
