import { wrap, curly } from './text.js'

export const icon={
 pin:`<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M12 22s7-6.5 7-12a7 7 0 1 0-14 0c0 5.5 7 12 7 12z"/><circle cx="12" cy="10" r="2.6"/></svg>`,
 train:`<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 11h14M8 21l2-4M16 21l-2-4"/><circle cx="9" cy="14" r=".8" fill="#fff"/><circle cx="15" cy="14" r=".8" fill="#fff"/></svg>`,
 cal:`<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>`,
 tip:`<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/></svg>`,
 walk:`<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M4 19c4 0 4-6 8-6s4 6 8 6"/><circle cx="4" cy="19" r="1.6"/><circle cx="20" cy="19" r="1.6"/></svg>`,
 mic:`<svg width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>`
}

export function handDots(){return `<svg width="70" height="70" viewBox="0 0 70 70"><rect width="70" height="70" rx="14" fill="#1d3a36"/>
 ${[[35,58],[24,48],[18,36],[14,24],[30,40],[30,24],[30,12],[38,40],[40,24],[41,13],[46,42],[50,28],[52,18],[52,48],[58,38]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="3.2" fill="#5be0a4"/>`).join('')}
 <path d="M35 58 L24 48 L18 36 L14 24 M35 58 L30 40 L30 24 L30 12 M35 58 L38 40 L40 24 L41 13 M35 58 L46 42 L50 28 L52 18 M35 58 L52 48 L58 38" stroke="#5be0a4" stroke-width="1.6" fill="none" opacity=".7"/></svg>`}

const palm='M-70 40 C-90 0 -96 -40 -84 -56 C-74 -68 -58 -60 -54 -40 L-50 -10 L-50 -110 C-50 -128 -24 -128 -24 -110 L-24 -40 L-24 -132 C-24 -150 4 -150 4 -132 L4 -40 L4 -122 C4 -140 32 -140 32 -122 L32 -36 L32 -96 C32 -112 58 -112 58 -96 L58 10 C58 60 30 90 -10 90 C-40 90 -60 70 -70 40Z'
const fist='M-85 6 Q-85 -20 -63 -26 L-63 -53 C-63 -78 -28 -78 -28 -54 V-61 C-28 -87 9 -87 9 -62 V-57 C9 -80 43 -78 43 -48 V-37 C43 -58 77 -58 77 -34 V11 C77 60 45 84 4 84 H-12 C-54 84 -85 49 -85 6Z'
// One compact ring per resident; the drawing says the motion, the ring says how long to hold.
export function target(key){
  const hand=(d,extra='',t='')=>`<g transform="${t}" stroke-linecap="round" stroke-linejoin="round"><path d="${d}" fill="#f8d2aa" stroke="#183c38" stroke-width="7"/>${extra}</g>`
  const fistLines='<path d="M-65 -25 H-15 C8 -25 8 10 -15 10 H-37 Q-7 15 -7 45 M-28 -57 V-29 M9 -60 V-24 Q9 -8 26 -8 Q43 -8 43 -23 V-42 M43 -24 Q43 5 75 -7" stroke="#183c38" fill="none" stroke-width="7"/>'
  const art={
    ok:hand('M-78 16 C-112 -12 -97 -58 -58 -64 Q-34 -68 -12 -45 L-29 -124 C-32 -146 -4 -150 1 -129 L19 -56 L23 -129 C25 -150 54 -145 52 -124 L48 -49 L70 -100 C79 -120 104 -108 96 -86 L74 -14 Q75 75 12 90 Q-36 99 -78 16Z',
      '<circle cx="-53" cy="-21" r="24" fill="#e2f5e9" stroke="#183c38" stroke-width="7"/><path d="M-78 16 Q-28 2 -8 40" stroke="#183c38" stroke-width="7" fill="none"/>','translate(210 235) scale(1.08)'),
    gull:`${hand(palm,`<g transform="rotate(-12) translate(-6 -6)"><rect x="-76" y="-34" width="150" height="34" rx="17" fill="#f0a838" stroke="#9f6417" stroke-width="5"/><path d="M-60 -18 H60" stroke="#ffd778" stroke-width="5" stroke-dasharray="10 9"/></g>`,'translate(218 240) scale(.92)')}
      <path d="M318 92 q22 -12 40 4 q-18 4 -24 18z" fill="#fffdf6" stroke="#183c38" stroke-width="5" stroke-linejoin="round"/>
      <path d="M300 128 q-30 26 -58 34" stroke="#21a775" stroke-width="6" fill="none" stroke-dasharray="4 12" stroke-linecap="round"/>`,
    wind:`${hand(palm,'','translate(212 238) scale(.9)')}
      <g fill="none" stroke="#21a775" stroke-width="9" stroke-linecap="round"><path d="M96 150 Q72 205 98 258"/><path d="M324 150 Q348 205 322 258"/></g>
      <g fill="#21a775"><path d="M84 146 l26 -6 -6 26z"/><path d="M336 146 l-26 -6 6 26z"/></g>`,
    // Pushing toward the screen: two fading echoes behind a near palm, with depth rings.
    taoist:`<g fill="none" stroke="#21a775" stroke-width="5" opacity=".55"><circle cx="210" cy="214" r="150" stroke-dasharray="10 14"/><circle cx="210" cy="214" r="118" stroke-dasharray="6 14"/></g>
      ${hand(palm,'','translate(210 208) scale(.42)').replace('fill="#f8d2aa"','fill="#f8d2aa" opacity=".35"')}
      ${hand(palm,'','translate(210 212) scale(.62)').replace('fill="#f8d2aa"','fill="#f8d2aa" opacity=".6"')}
      ${hand(palm,'','translate(214 232) scale(.95)')}
      <g stroke="#21a775" stroke-width="8" stroke-linecap="round"><path d="M96 96 L128 128 M324 96 L292 128 M96 336 L128 304 M324 336 L292 304"/></g>`,
    brewer:`${hand(fist,fistLines,'translate(214 246) scale(.9)')}
      <path d="M118 120 l-20 -22 M150 96 l-10 -28 M190 88 v-32 M232 92 l10 -28 M268 116 l22 -20" stroke="#c68226" stroke-width="8" fill="none" stroke-linecap="round"/>`
  }
  return `<svg viewBox="0 0 420 420" aria-hidden="true">
    <circle cx="210" cy="210" r="190" fill="none" stroke="#e9e0ce" stroke-width="21"/>
    <circle id="${key==='ok'?'giftProgress':'progressRing'}" cx="210" cy="210" r="190" pathLength="100" fill="none" stroke="#21a775" stroke-width="21"
      stroke-linecap="round" stroke-dasharray="100" stroke-dashoffset="100" transform="rotate(-90 210 210)"/>
    <circle cx="210" cy="210" r="164" fill="#e2f5e9"/>
    ${art[key]||art.gull}</svg>`
}

export const portraitPath=key=>'/portraits/'+key+'.png'+(key==='wind'?'?v=hollow-1':'')
export const worldPath=key=>'/art/v7/'+key+'.webp'
const emblems={
  pavilion:`<path d="M-71 32 H71 M-52 25 V-4 M52 25 V-4 M-62 -5 Q-36 -11 -28 -26 H28 Q36 -11 62 -5 Z M-25 -26 V-42 H25 V-26 M-42 -42 Q-9 -45 0 -67 Q9 -45 42 -42 Z M-14 25 V5 H14 V25 M-36 8 H-28 M28 8 H36 M-52 48 Q-40 40 -27 48 T-1 48 T25 48 T51 48"/>`,
  // The sculpture is a twisting ribbon rising from a plinth, not a coil.
  spiral:`<path d="M-44 50 H44"/><path d="M-30 42 C-58 26 -30 8 6 16 C46 25 50 -2 14 -6 C-28 -10 -46 -30 -10 -38 C24 -46 30 -62 4 -70 C-8 -74 -12 -80 -2 -86"/>
    <path d="M-12 42 C-30 32 -14 24 10 28 M22 4 C2 2 -16 -6 -6 -20 M14 -44 C4 -48 -2 -56 6 -62" stroke-width="3.5"/>`,
  peak:`<path d="M-68 33 L-24 -30 L0 8 L26 -50 L66 33Z M-50 50 H50 M-59 -39 H-24 C-6 -39 -6 -62 -22 -62 C-34 -62 -34 -48 -24 -46 M14 -25 l12 9 10 -9"/>`,
  mug:`<path d="M-44 -6 V50 Q-44 58 -35 58 H17 Q25 58 25 50 V-6 Z M25 6 H38 Q56 6 54 22 Q52 38 25 38 M-30 10 V42 M-10 10 V42 M8 10 V42 M-46 -8 C-62 -14 -54 -40 -36 -34 C-32 -56 -2 -56 2 -40 C22 -52 40 -26 24 -10"/>`
}
let serial=0
export function seal(person,date=''){
  const id='seal'+(++serial)
  const label=curly(person.stamp.ring)
  const n=Array.from(label).length
  // The name rides the upper arc, the date the lower arc; neither touches a ring line.
  const top=`M-98 34 A104 104 0 1 1 98 34`, bottom=`M-110 40 A117 117 0 0 0 110 40`
  const arc=Math.round(104*Math.PI*218/180)
  return `<svg class="seal" viewBox="-160 -160 320 320" aria-label="${label}">
    <defs><path id="${id}" d="${top}"/><path id="${id}d" d="${bottom}"/></defs>
    <g stroke="currentColor" fill="none" stroke-width="${date?4:8}">
      <circle r="150" stroke-width="${date?9:13}"/><circle r="137"/><circle r="78"/>
      <g stroke-width="${date?5:9}" stroke-linecap="round" stroke-linejoin="round">${emblems[person.stamp.icon]||emblems.pavilion}</g>
    </g>
    <g text-anchor="middle" fill="currentColor">
      <text font-family="Noto Serif SC,serif" font-weight="900" font-size="${n>12?22:n>9?25:27}" ${n>8?`textLength="${Math.min(arc-24,n*31)}" lengthAdjust="spacing"`:'letter-spacing="3"'}><textPath href="#${id}" startOffset="50%">${label}</textPath></text>
      ${date?`<text font-family="Georgia,serif" font-size="20" letter-spacing="1.5"><textPath href="#${id}d" startOffset="50%">${date.replaceAll('-',' · ')}</textPath></text>`:''}
      <circle cx="-124" cy="40" r="5"/><circle cx="124" cy="40" r="5"/>
    </g></svg>`
}

// Short lines break at their commas first, then between words.
const clauses=text=>curly(text).split(/(?<=[，；])/).map(c=>`<span class="clause">${wrap(c)}</span>`).join('')
export function facade({script,ring},group){
  const panes=document.getElementById('windows')
  panes.innerHTML=ring.map(k=>{
    const met=!!group.stamps[k], next=group.next===k
    return `<div class="pane ${met?'met':next?'next':''}" data-window="${k}">
      <div class="glass"><img alt="" src="${portraitPath(k)}"></div>
      ${met?seal(script[k]):next?`<b>${script[k].name}在等你</b>`:''}</div>`
  }).join('')
  const tag=document.getElementById('tagline')
  if(group.next){
    const previous=script[group.met.at(-1)], next=script[group.next]
    tag.innerHTML=`<small>下 一 站</small><h1>${next.place.split(' ')[0]}<br>${next.name}</h1><p>${clauses(previous.lines['refer.'+next.key].split('。')[0]+'。')}</p>`
  }else{
    tag.innerHTML='<small>一扇门 · 四个青岛</small><h1>门后住着<br>四位青岛住客</h1><p>敲开门，和一位住客聊聊<br>它住的那片青岛</p>'
  }
}

export function album({script,ring},group,now){
  document.getElementById('album').innerHTML='<b>青岛手账</b>'+ring.map(k=>
    `<span data-slot="${k}" class="slot ${group.stamps[k]?'met':k===now?'now':''}">${group.stamps[k]?seal(script[k]):
      k===now?`<img src="${portraitPath(k)}" alt="${script[k].name}">`:''}</span>`).join('')
}

export function steps(index,round){
  const labels=['出场','聊天','动作','合影','赠礼','盖章','告别']
  const dots=[0,1,2].map(i=>`<i class="${i<=round?'filled':''}"></i>`).join('')
  document.getElementById('steps').innerHTML=labels.map((label,i)=>
    `<span class="${i<index?'done':i===index?'on':''}">${label}${i===1&&index===1?'<em>'+dots+'</em>':''}</span>`).join('')
}

// A card whose painting is not ready gets a designed plate, never a cropped scene.
const PLATE={gull:['#1d5d78','#7cc3d6','#fff4d6'],wind:['#3a1f5e','#c4507a','#ffe1b8'],taoist:['#1f4a4a','#8fbfb4','#f4f1e4'],brewer:['#1b2140','#5a2f52','#ffd27a']}
export function plate(id,key,card){
  const [deep,mid,light]=PLATE[key]||PLATE.gull
  let seed=[...id].reduce((a,c)=>a*31+c.charCodeAt(0),7)%2147483647||7
  const rand=()=>(seed=(seed*16807)%2147483647)/2147483647
  let motif=''
  if(key==='brewer'){
    // A summer-night fair: two strings of bulbs over a crowd, no glasses, no logos.
    const string=(y0,sag,n,phase)=>{
      const pts=[...Array(n).keys()].map(i=>{const t=(i+.5)/n,x=t*1000,y=y0+sag*4*t*(1-t);return [x,y]})
      const bulbs=pts.map(([x,y],i)=>{const c=['#ffd27a','#ff9f6b','#fff1c4','#ffb347'][(i+phase)%4]
        return `<circle cx="${x}" cy="${y+12}" r="22" fill="${c}" opacity=".22"/><circle cx="${x}" cy="${y+12}" r="8" fill="${c}"/>`}).join('')
      return `<path d="M-10 ${y0} Q500 ${y0+sag*2} 1010 ${y0}" stroke="#0e1124" stroke-width="3" fill="none"/>${bulbs}`
    }
    const heads=[...Array(26).keys()].map(i=>{const x=i*40+rand()*18-10,h=60+rand()*44,r=18+rand()*6
      return `<circle cx="${x}" cy="${500-h}" r="${r}"/><rect x="${x-r*1.5}" y="${500-h+r*.6}" width="${r*3}" height="${h}" rx="${r}"/>`}).join('')
    const sparks=[...Array(40).keys()].map(()=>`<circle cx="${rand()*1000}" cy="${rand()*230}" r="${1+rand()*2.2}" fill="#fff3c8" opacity="${.3+rand()*.6}"/>`).join('')
    motif=`${sparks}${string(40,70,11,0)}${string(120,60,9,2)}<g fill="#0c0f22">${heads}</g>
      <rect y="470" width="1000" height="30" fill="#0c0f22"/>`
  }else{
    const rings=[...Array(5).keys()].map(i=>`<circle cx="820" cy="120" r="${60+i*70}" fill="none" stroke="${light}" stroke-opacity="${.16-i*.025}" stroke-width="2"/>`).join('')
    motif=`${rings}<text x="60" y="420" font-family="Noto Serif SC,serif" font-weight="900" font-size="230" fill="none" stroke="${light}" stroke-opacity=".5" stroke-width="3">${card?.big||''}</text>`
  }
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 500" preserveAspectRatio="xMidYMid slice">
    <defs><linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${deep}"/><stop offset="1" stop-color="${mid}"/></linearGradient>
    <radialGradient id="h" cx=".5" cy="1" r=".7"><stop offset="0" stop-color="${light}" stop-opacity=".45"/><stop offset="1" stop-color="${light}" stop-opacity="0"/></radialGradient></defs>
    <rect width="1000" height="500" fill="url(#g)"/><rect width="1000" height="500" fill="url(#h)"/>${motif}</svg>`
  return 'data:image/svg+xml,'+encodeURIComponent(svg)
}

export function knowledge(id,person,override=null){
  const card=override||(person.topicCards&&person.topicCards[id])||person.cards[id], holder=document.getElementById('card')
  if(holder.dataset.card===id)return
  holder.dataset.card=id
  const [category,number]=card.kicker.split(' · ')
  const topicNumber=card.topicNo ? `NO. ${String(card.topicNo).padStart(2,'0')} / 54` : number||''
  holder.innerHTML=`<div class="art"><img alt=""></div><div class="copy">
    <div class="kick"><span>${category}</span><span class="topicNo">${topicNumber}</span></div>
    <div class="big">${card.big}<small>${card.unit}</small></div>
    <h3>${wrap(card.title)}</h3><p>${wrap(card.body)}</p>
    <footer><button id="collect">✓ 收进手账</button><small>来源 · ${curly(card.source)}</small></footer></div>`
  const image=holder.querySelector('img')
  // A card whose painting is not ready yet borrows the resident's world, softly framed.
  image.onerror=()=>{image.onerror=null;holder.classList.add('plate');image.src=plate(id,person.key,card)}
  holder.classList.remove('borrowed','plate')
  image.src=card.art
}
