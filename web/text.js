// Chinese typesetting helpers shared by bubbles, slips, cards and the notebook.
const segmenter=typeof Intl.Segmenter==='function'?new Intl.Segmenter('zh',{granularity:'word'}):null
const closing=/^[，。！？、；：”’）》」』…—～,.!?;:)]+$/u, opening=/^[“‘（《「『(]+$/u
const particle=/^[吧啦呀呢吗哦了啊嘛哟喽][，。！？、…!?”’]*$/u

// Names and key phrases resident lines lean on. Never split, highlighted when spoken.
export const emphasis=/\d[\d.]*\s?(?:多万只|万只|多只|米多|米|多岁|岁|年)|金顶小亭子|蓝毛|老厂房|五月的风|五四运动|五四广场|海豹道士|小青岛|红色的风|十多万只|国家一级保护动物|斑海豹|穿墙术|崂山云签|琴岛|麦芽汽水|麦浪金章|栈桥飞羽|五月风笺|豆沙包|油条|八大关|奥帆中心|红嘴鸥|回澜阁|巨峰|啤酒节|蛤蜊|嘎啦|登州路|栈桥|崂山/g

// Straight quotes become paired curly quotes; Chinese text never shows typewriter quotes.
export function curly(text=''){
  let open=true, single=true
  return String(text).replace(/"/g,()=>(open=!open)?'”':'“').replace(/'/g,()=>(single=!single)?'’':'‘')
}

export function words(text,keep=emphasis){
  const split=s=>segmenter?Array.from(segmenter.segment(s),x=>x.segment):Array.from(s)
  const parts=[]
  let at=0
  for(const hit of text.matchAll(new RegExp(keep.source,'g'))){
    parts.push(...split(text.slice(at,hit.index)),hit[0])
    at=hit.index+hit[0].length
  }
  parts.push(...split(text.slice(at)))
  const out=[]
  let carry='', quote=null
  for(const part of parts){
    // A short quoted name ("琴屿飘灯") stays one unit, quotes included.
    if(quote!=null){
      quote+=part
      if(part.includes('”')){out.push(quote);quote=null}
      continue
    }
    // A space between Chinese and a number becomes a hard space on the word before,
    // so it never collapses away inside an unbreakable block.
    if(/^\s+$/.test(part)){
      if(out.length)out[out.length-1]+='\u00a0'
      continue
    }
    // Punctuation and sentence-final particles never start a line on their own.
    if((closing.test(part)||particle.test(part))&&out.length)out[out.length-1]+=part
    else if(opening.test(part)&&part.endsWith('“')){quote=carry+part;carry=''}
    else if(opening.test(part))carry+=part
    else{out.push(carry+part);carry=''}
  }
  if(quote!=null)out.push(quote)
  if(carry)out.push(carry)
  // Long quotations still break between words; only short names are held together.
  const fixed=[]
  for(const w of out){
    if(w.startsWith('“')&&Array.from(w).length>10){
      const inner=split(w.slice(1))
      fixed.push('“'+inner[0],...inner.slice(1))
    }else fixed.push(w)
  }
  // Keep numbers with their units: "30 米", "1906 年".
  for(let i=fixed.length-2;i>=0;i--){
    if(/\d\u00a0$/.test(fixed[i]))fixed.splice(i,2,fixed[i]+fixed[i+1])
  }
  return fixed
}

const escape=s=>s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c])
// HTML with each word as an unbreakable inline block; lines wrap only between words.
export function wrap(text){
  return words(curly(text)).map(w=>`<span class="w">${escape(w)}</span>`).join('')
}
export function setWrapped(el,text){
  el.innerHTML=wrap(text)
  el.setAttribute('aria-label',curly(text))
}
