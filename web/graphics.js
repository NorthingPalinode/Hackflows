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

export function target(key){
  const illustration={
    gull:`<g transform="rotate(-12) translate(-6 -6)"><rect x="-76" y="-34" width="150" height="34" rx="17" fill="#f0a838" stroke="#9f6417" stroke-width="5"/><path d="M-60 -18 H60" stroke="#ffd778" stroke-width="5"/></g>`,
    wind:`<path d="M-107 -93 Q-147 -28 -121 12 M-133 -105 Q-173 -36 -150 2 M83 -110 Q117 -56 95 2 M107 -124 Q149 -64 126 6" fill="none" stroke="#118662" stroke-width="8"/>`,
    taoist:`<g fill="none" stroke="#286890" stroke-width="7"><path d="M-107 -32 H-143 M-125 -50 l-18 18 18 18 M80 -32 H126 M108 -50 l18 18 -18 18"/><path d="M-14 -56 v83 M-45 -26l31 -30 31 30"/></g>`,
    brewer:`<path d="M-93 -60 l-23 -24 M-60 -85 l-16 -32 M-17 -92 v-39 M33 -85 l12 -32 M78 -64 l29 -22" stroke="#c68226" stroke-width="8" fill="none"/>`
  }
  const palm='M-70 40 C-90 0 -96 -40 -84 -56 C-74 -68 -58 -60 -54 -40 L-50 -10 L-50 -110 C-50 -128 -24 -128 -24 -110 L-24 -40 L-24 -132 C-24 -150 4 -150 4 -132 L4 -40 L4 -122 C4 -140 32 -140 32 -122 L32 -36 L32 -96 C32 -112 58 -112 58 -96 L58 10 C58 60 30 90 -10 90 C-40 90 -60 70 -70 40Z'
  const fist='M-85 6 Q-85 -20 -63 -26 L-63 -53 C-63 -78 -28 -78 -28 -54 V-61 C-28 -87 9 -87 9 -62 V-57 C9 -80 43 -78 43 -48 V-37 C43 -58 77 -58 77 -34 V11 C77 60 45 84 4 84 H-12 C-54 84 -85 49 -85 6Z'
  return `<svg viewBox="0 0 420 420" aria-hidden="true">
    <circle cx="210" cy="210" r="190" fill="none" stroke="#e9e0ce" stroke-width="21"/>
    <circle id="progressRing" cx="210" cy="210" r="190" pathLength="100" fill="none" stroke="#21a775" stroke-width="21"
      stroke-linecap="round" stroke-dasharray="100" stroke-dashoffset="100" transform="rotate(-90 210 210)"/>
    <circle cx="210" cy="210" r="160" fill="#e2f5e9"/>
    <g transform="translate(218 232)" stroke-linecap="round" stroke-linejoin="round">
      <path d="${key==='brewer'?fist:palm}" fill="#f8d2aa" stroke="#183c38" stroke-width="7"/>
      ${key==='brewer'?'<path d="M-65 -25 H-15 C8 -25 8 10 -15 10 H-37 Q-7 15 -7 45 M-28 -57 V-29 M9 -60 V-24 Q9 -8 26 -8 Q43 -8 43 -23 V-42 M43 -24 Q43 5 75 -7" stroke="#183c38" fill="none" stroke-width="7"/>':''}
      ${illustration[key]}
    </g></svg>`
}

export const portraitPath=key=>'/portraits/'+key+'.png'
export const worldPath=key=>'/art/v7/'+key+'.webp'
const emblems={
  pavilion:`<path d="M-71 32 H71 M-52 25 V-4 M52 25 V-4 M-62 -5 Q-36 -11 -28 -26 H28 Q36 -11 62 -5 Z M-25 -26 V-42 H25 V-26 M-42 -42 Q-9 -45 0 -67 Q9 -45 42 -42 Z M-14 25 V5 H14 V25 M-36 8 H-28 M28 8 H36 M-52 48 Q-40 40 -27 48 T-1 48 T25 48 T51 48"/>`,
  spiral:`${[0,1,2,3,4].map(i=>`<ellipse cx="${Math.sin(i)*4}" cy="${42-i*21}" rx="${57-i*10}" ry="10" transform="rotate(${i%2?-9:9} 0 ${42-i*21})"/>`).join('')}<path d="M0 -52 C12 -66 8 -72 -6 -76"/>`,
  peak:`<path d="M-68 33 L-24 -30 L0 8 L26 -50 L66 33Z M-50 50 H50 M-59 -39 H-24 C-6 -39 -6 -62 -22 -62 C-34 -62 -34 -48 -24 -46 M14 -25 l12 9 10 -9"/>`,
  mug:`<path d="M-50 -17 V49 Q-50 57 -41 57 H21 Q29 57 29 49 V-19 M29 -9 H43 Q66 -9 62 12 Q61 32 29 32 M-30 1 V37 M-10 1 V37 M10 1 V37 M-48 -16 C-76 -12 -64 -55 -39 -44 C-35 -72 5 -70 8 -49 C39 -62 56 -14 27 -16 H5 C3 4 -19 4 -19 -16Z"/>`
}
let serial=0
export function seal(person,date=''){
  const id='round'+(++serial)
  const label=person.stamp.ring
  return `<svg class="seal" viewBox="-160 -160 320 320" aria-label="${label}">
    <defs><path id="${id}" d="M-101 0 A101 101 0 1 1 101 0 A101 101 0 1 1 -101 0"/></defs>
    <g stroke="currentColor" fill="none" stroke-width="${date?4:8}">
      <circle r="150" stroke-width="${date?9:13}"/><circle r="135"/><circle r="80"/>
      <g stroke-width="${date?5:9}" stroke-linecap="round" stroke-linejoin="round">${emblems[person.stamp.icon]}</g>
    </g>
    <g text-anchor="middle" fill="currentColor">
      <text font-family="Noto Serif SC,serif" font-weight="900" font-size="${label.length>14?23:26}" letter-spacing="2"><textPath href="#${id}" startOffset="25%">${label}</textPath></text>
      ${date?`<text y="118" font-family="Georgia,serif" font-size="19" letter-spacing="2">${date.replaceAll('-',' · ')}</text>`:''}
      <circle cx="-113" cy="35" r="5"/><circle cx="113" cy="35" r="5"/>
    </g></svg>`
}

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
    tag.innerHTML=`<small>下 一 站</small><h1>${next.place.split(' ')[0]}<br>${next.name}</h1><p>${previous.lines['refer.'+next.key].split('。')[0]}。</p>`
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
  const labels=['出场','聊天','动作','合影','盖章']
  const dots=[0,1,2].map(i=>`<i class="${i<=round?'filled':''}"></i>`).join('')
  document.getElementById('steps').innerHTML=labels.map((label,i)=>
    `<span class="${i<index?'done':i===index?'on':''}">${label}${i===1&&index===1?'<em>'+dots+'</em>':''}</span>`).join('')
}

export function knowledge(id,person){
  const card=person.cards[id], holder=document.getElementById('card')
  if(holder.dataset.card===id)return
  holder.dataset.card=id
  const [category,number]=card.kicker.split(' · ')
  holder.innerHTML=`<img alt=""><div class="copy">
    <div class="kick"><span>${category}</span><span>${number}</span></div>
    <div class="big">${card.big}<small>${card.unit}</small></div>
    <h3>${card.title}</h3><p>${card.body}</p>
    <footer><button id="collect">✓ 收进手账</button><small>来源 · ${card.source}</small></footer></div>`
  const image=holder.querySelector('img')
  image.onerror=()=>{image.onerror=null;image.src=worldPath(person.key)}
  image.src=card.art
}
