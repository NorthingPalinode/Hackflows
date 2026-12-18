// The supplied GLBs all face +X. Keep the sources intact; pose each copy in memory.
import * as T from './vendor/scene.js'
import { props } from './props.js'

const PI = Math.PI, sin = Math.sin
const vector = (x, y, z) => new T.Vector3(x, y, z)
const clamp = t => Math.min(1, Math.max(0, t))
const smooth = t => (t=clamp(t), t*t*(3-2*t))
const pulse = (t, delay, seconds) => sin(PI * clamp((t-delay)/seconds))
const axis = vector(0,0,1)
const yaw = vector(0,1,0)
const restAngle = {brewer:.12, gull:-.13, taoist:.075, wind:.04}
const loader = new T.GLTFLoader()

// Three-point lighting shared by the live stage and the transparent ticket portraits.
function lightRig(scene, key) {
  const lamp = (color, amount, x, y, z) => {
    const light = new T.DirectionalLight(color, amount)
    light.position.set(x,y,z)
    scene.add(light)
    return light
  }
  const dusk = key==='wind'
  scene.add(new T.HemisphereLight(dusk?0xffefff:0xfffbf6,0xffe8da,1.46))
  lamp(dusk?0xffdbbd:0xfff0d5,2.03,-3,4,4.4)
  lamp(0xd7efff,.5,4,1,3)
  lamp(key==='gull'?0xfffdf7:0xffbd73,2.15,1.3,2,-2)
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
  const eyes = pivot(source, [11,12], .175,.724,0)
  const tuft = pivot(source, [8,15], .163,.85,0)
  const tail = pivot(source, [3], -.12,.297,0)
  return ({t,ask,show,talking,still}) => {
    const flap = pulse(show,.03,.68)+.43*pulse(show,.81,.74)
    wing.rotation.x = -.034*ask*(1+sin(t*3.6))-.3*flap
    wing.rotation.z = .035*ask+.24*flap
    other.rotation.z = .04*talking+.3*flap
    tail.rotation.z = .07*sin(t*3)+.22*flap
    tuft.rotation.z = .08*sin(t*4.1)+.16*talking
    eyes.scale.y = still ? 1 : 1-.84*pulse(t%4.1,2.9,.18)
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
  return ({t,ask,show,talking}) => {
    const toast = smooth(show/.55)*(1-smooth((show-1.4)/.6))
    const wave = (.5+.5*sin(4.75*t))*ask
    right(-.08-.4*wave-.97*toast)
    left(.08+.19*wave+.57*toast)
    elbow(.11*ask+.45*toast)
    head(.09*sin(1.7*t)+talking*.024-.15*toast)
  }
}

// The seal and the spiral each arrive as one continuous mesh. Give the vertices
// smooth, position-based joint weights. All deformation runs on the GPU.
function rigSculpture(source, key) {
  const time = { value:0 }, gesture={ value:0 }, speech={ value:0 }
  source.traverse(mesh=>{
    if (!mesh.isMesh) return
    const material=mesh.material
    material.customProgramCacheKey=()=>key
    material.onBeforeCompile=shader=>{
      Object.assign(shader.uniforms,{uTime:time, uGesture:gesture,uTalk:speech})
      const bend = key==='taoist' ? `
        float neck = smoothstep(.49,.63,position.y);
        float nod = (.028*sin(uTime*2.1)+uTalk*.041 + .13*uGesture)*neck;
        float tilt = (.056*sin(uTime*1.6)-.17*uGesture)*neck;
        transformed.xy = vec2(.0,.58)+rot(nod)*(transformed.xy-vec2(.0,.58));
        transformed.yz = vec2(.58,.0)+rot(tilt)*(transformed.yz-vec2(.58,.0));
        float sleeve = smoothstep(.18,.33,position.z)*(1.-smoothstep(.49,.58,position.y));
        transformed.yz = vec2(.41,.19)+rot(-sleeve*(.043*sin(uTime*3.)+.38*uGesture))*(transformed.yz-vec2(.41,.19));
        float tail = smoothstep(.24,.38,-position.z)*(1.-smoothstep(.49,.56,position.y));
        transformed.y += tail*.033*sin(3.7*uTime);
      ` : `
        float h=clamp((position.y-.5)*2.,-1.,1.);
        float twist=h*(.19*sin(2.6*uTime)+.59*uGesture);
        transformed.xz=rot(twist)*transformed.xz;
        transformed.z+=h*h*(.039*sin(uTime*2.9+position.y)+.064*uGesture);
        transformed.y+=h*(.018*sin(uTime*3.5)+.051*uGesture+uTalk*.012);
      `
      shader.vertexShader = `
        uniform float uTime,uGesture,uTalk;
        mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
      ` + shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n'+bend)
    }
  })
  return ({t,ask,show,talking})=>{
    time.value=t
    gesture.value=.32*ask*(.5+.5*sin(3*t))+pulse(show,.08,1.1)-.42*pulse(show,1.18,.76)+.72*pulse(show,2.5,1.1)
    speech.value=talking
  }
}

// The figure is one world unit high. Camera frustum leaves room to bow, jump and spin.
async function createFigure(key) {
  const {scene:source} = await loader.loadAsync('/models/'+key+'.glb')
  const bounds = new T.Box3().setFromObject(source,true)
  const height = bounds.max.y-bounds.min.y
  const rig = ({gull:rigGull,brewer:rigBrewer}[key] || rigSculpture)(source,key)
  const root = new T.Group(), facing = new T.Group()
  facing.add(source)
  facing.rotation.y = -PI/2
  facing.scale.setScalar(1/height)
  facing.position.y=-bounds.min.y/height
  root.add(facing)
  const scene = new T.Scene()
  scene.add(root)
  lightRig(scene,key)
  const animateProps = props(scene,key)
  function pose(t,phase,elapsed,still=false) {
    const show = phase==='reward' && !still ? elapsed : -1
    const posed=phase==='pose'
    const leaving=phase==='return'&&!still ? smooth(elapsed/2.5):0
    const listening=phase==='listen'
    const waving=phase==='goodbye' || phase==='invite'
    if(posed)t=1.23
    const talking = !still && ['intro','answer','reward','encore','invite','goodbye'].includes(phase)
      ? (.5+.5*sin(18.6*t+sin(3*t)))*(.6+.4*sin(4.7*t)) : 0
    const ask = posed ? 1.3 : (!still && (phase==='action'||waving)) ? smooth(elapsed/.3) : 0
    if (still) t=0
    const entrance = !still && phase==='opening' ? 1-smooth((elapsed-.28)/1.13) : 0
    const hop = pulse(show,.1,.77)
    const bow = pulse(show,1,.74)
    const lean = key==='wind'?.095:.025
    const tilt=listening ? .075+.035*sin(1.1*t) : posed?-.06:0
    const hover = key==='wind' ? .047+.036*sin(t*2.7) : 0
    root.rotation.set(
      .022*talking+.06*bow+.18*entrance-.068*hop+(listening?.09:0)+.05*leaving,
      restAngle[key]+.09*sin(t*1.47)-.54*entrance+(posed?-.32:-.19*ask*Math.cos(2.4*t))+PI*smooth(leaving*1.9)+
        (key==='wind'?2*PI*smooth((show-.14)/1.17):.23*hop-.16*bow),
      lean*sin(2.2*t)+.025*talking+tilt+(.19*hop-.068*bow)*(key==='gull'?-1:1)
    )
    const step=.038*Math.abs(sin(PI*5*(entrance+leaving)))
    root.position.set((key==='wind'?.06:.014)*sin(t*1.9)+.06*hop+.15*leaving,
        hover+.105*hop+.038*entrance+step+.11*leaving,0)
    const bounce = (.011*sin(t*3.6)+.009*talking-.042*bow)*(key==='wind'?.3:1)
    root.scale.set(1-bounce*.35,1+bounce,1-bounce*.35).multiplyScalar(1-entrance*.2-.56*leaving)
    rig({t,show,ask,talking,still})
    animateProps(phase,elapsed,still)
    return hover+.105*hop
  }
  return {scene,pose}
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

export function stage(canvas, host) {
  const camera = view(), cache=new Map()
  let renderer, figure, activeKey, serial=0, frame, born, phase, changed, previous=0
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const warm = key => {
    if(!renderer) renderer=rendererFor(canvas)
    if(!cache.has(key)) cache.set(key, createFigure(key).catch(e=>{cache.delete(key);throw e}))
    return cache.get(key)
  }
  function resize(){
    if (!renderer) return
    // Resizing the drawing buffer clears it. Allocate for the biggest pose
    // once per viewport, so transitions to and from the ticket stay visible.
    const pixels=Math.round(Math.min(1400, Math.max(480, Math.min(innerHeight*.84,innerWidth)*devicePixelRatio)))
    if(canvas.width!==pixels){
      renderer.setSize(pixels,pixels,false)
      if(figure)renderer.render(figure.scene,camera)
    }
  }
  function loop(now) {
    frame=requestAnimationFrame(loop)
    if (phase==='pose'||phase==='countdown'||phase==='postcard')return
    if (!figure || document.hidden || now-previous<(reduced.matches?250:16)) return
    previous=now
    try {
      const height=figure.pose((now-born)/1000,phase,(now-changed)/1000,reduced.matches)
      host.style.setProperty('--altitude', Math.round(height*100)/100)
      renderer.render(figure.scene,camera)
      host.dataset.render='3d'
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
    if (name==='intro') born=changed
  }
  function hide(){
    ++serial
    fallback()
    activeKey=null
  }
  async function show(key) {
    const current=++serial
    activeKey=key
    fallback()
    cue('intro')
    try {
      const model=await warm(key)
      if(current!==serial) return
      figure=model
      resize()
      frame=requestAnimationFrame(loop)
    } catch { if(current===serial) fallback() }
  }
  canvas.addEventListener('webglcontextlost', e=>{e.preventDefault();fallback()})
  canvas.addEventListener('webglcontextrestored',()=>{if(activeKey)show(activeKey)})
  window.addEventListener('resize',resize)
  function photo(){
    if(!figure||!renderer)return null
    try{
      figure.pose(1.23,'pose',0,reduced.matches)
      renderer.render(figure.scene,camera)
      return canvas
    }catch{return null}
  }
  return {show,hide,cue,warm,photo}
}
