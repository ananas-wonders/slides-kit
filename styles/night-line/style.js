/* Night Line: outline figures standing on one lit rope.
   Highlight is the answer; sky blue is everything else drawn. */
{
const stage=document.getElementById('stage');
const defs=`<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>`+
 `<pattern id="nl-hatch" style="visibility:visible" width="18" height="18" patternUnits="userSpaceOnUse" `+
 `patternTransform="rotate(45)"><rect width="18" height="18" fill="var(--hi)" `+
 `fill-opacity=".2"/><line x1="0" y1="0" x2="0" y2="18" stroke="var(--hi)" `+
 `stroke-width="7"/></pattern><marker id="nl-mark" viewBox="0 0 16 16" refX="8" `+
 `refY="8" markerWidth="16" markerHeight="16" markerUnits="userSpaceOnUse" `+
 `orient="auto"><path d="M8 1L15 8L8 15L1 8Z" fill="var(--hi)" `+
 `stroke="var(--bg)" stroke-width="2"/></marker></defs></svg>`;
if(stage)stage.insertAdjacentHTML('beforeend',defs);
/* a lit head over an arc; it sits on the rope */
const ghost=(x,y,h,c,o='')=>
 `<g transform="translate(${x} ${y-3}) scale(${h/100})" ${o}><g ${c?`style="--sky:${c}"`:''}>`+
 `<path d="M-31 0V-6A31 34 0 0 1 31 -6V0Z" fill="var(--panel)"/>`+
 `<path d="M-31 0V-6A31 34 0 0 1 31 -6V0Z" fill="var(--sky)" fill-opacity=".2"/>`+
 `<circle cy="-76" r="18" fill="var(--sky)"/>`+
 `<path class="ln" style="stroke-width:4.4" d="M-31 0V-6A31 34 0 0 1 31 -6V0"/></g></g>`;
const rope=(d,t=2.4,w=7)=>
 `<g filter="url(#glow)"><path class="gd dr" pathLength="1" `+
 `style="transition-duration:${t}s;stroke-width:${w}" d="${d}"/></g>`;
const row=(y,xs)=>xs.map(x=>ghost(x,y,132)).join('');
const isHi=(c,r)=>c==='var(--hi)'||!!(r&&r.hi);
const coverRope='M1990 960H1200a105 105 0 0 1 0 -210H1660a105 105 0 0 0 0 -210'+
 'H1240a105 105 0 0 1 0 -210H1990';
const sectionRope='M1300 -20V300a90 90 0 0 0 90 90H1620a90 90 0 0 1 90 90V760'+
 'a90 90 0 0 0 90 90H1990';
const knob='<svg width="48" height="48" viewBox="0 0 48 48"><path '+
 'd="M17 13L6 24L17 35M31 13L42 24L31 35" fill="none" stroke="var(--onhi)" '+
 'stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const bar=(x,y,w,h,c,dir,dl,r)=>{
 const hl=isHi(c,r);
 return `<rect class="g${dir}" style="--d:${dl}s" x="${x}" y="${y}" width="${w}" `+
  `height="${h}" rx="14" fill="${hl?'url(#nl-hatch)':c}" `+
  `fill-opacity="${hl?'1':'.22'}" stroke="${c}" stroke-width="${hl?'6':'5'}"/>`};
const desk=(x,y,z)=>`<path class="ln" d="M${x} ${y}V${y-z*.85}a${z*.15} ${z*.15} `+
 `0 0 1 ${z*.15} ${-z*.15}H${x+z*.7}a${z*.15} ${z*.15} 0 0 1 ${z*.15} ${z*.15}V${y}z"/>`;
const cover=()=>`<svg width="1920" height="1080">${rope(coverRope)}`+
 `${row(330,[1330,1450,1570,1690,1810])}${row(540,[1290,1410,1530,1650])}`+
 `${row(750,[1240,1360,1480,1600])}${row(960,[1240,1360,1480,1600,1720,1840])}</svg>`;
const section=(s,D)=>{
 const n=(s.k+1).toLocaleString((D||{}).locale||'en-US',{useGrouping:false});
 return `<svg width="1920" height="1080">${rope(sectionRope,2)}`+
  `<g transform="translate(1710 620)"><circle r="96" fill="var(--panel)" `+
  `stroke="var(--hi)" stroke-width="7"/><text y="34" text-anchor="middle" `+
  `font-family="Outfit,Cairo,sans-serif" font-weight="600" font-size="100" `+
  `fill="var(--hit)">${n}</text></g></svg>`};
const mark=()=>`<svg width="900" height="30">${rope('M8 18C180 2 520 30 700 12',1.4)}</svg>`;
/* The number is the hero: fill the free width, shrink until the slide fits. */
const fitNumber=big=>{
 const b=big.querySelector('b');
 if(!b)return false;
 const box=big.parentElement;
 const k=(stage.getBoundingClientRect().width/1920)||1;
 const cs=getComputedStyle(box);
 const availW=box.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);
 const availH=box.clientHeight-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom);
 if(availW<=0||availH<=0)return false;
 const set=n=>big.style.setProperty('--num-fs',n.toFixed(1)+'px');
 big.style.setProperty('--num-fs','100px');
 const w100=b.getBoundingClientRect().width/k;
 if(!w100||!isFinite(w100))return false;
 let size=Math.min(availW/w100*100*.995,2000);
 set(size);
 const gap=parseFloat(cs.rowGap)||0;
 const say=box.querySelector(':scope > .say');
 const total=()=>{
  const sh=say&&say.getBoundingClientRect().height>0?say.getBoundingClientRect().height/k:0;
  return big.getBoundingClientRect().height/k+(sh?gap+sh:0);
 };
 let guard=0;
 while(total()>availH+.5&&size>40&&guard++<200){
  size*=.985;
  set(size);
 }
 const bw=b.getBoundingClientRect().width/k;
 big.style.setProperty('--halo-w',Math.min(availW,bw+140).toFixed(0)+'px');
 return true;
};
KIT.style={name:'night-line',pace:1100,motion:{gap:130,ms:900,far:18},glow:true,stroke:1.6,person:ghost,
 chart:{size:31,stroke:7,dot:15,axis:3},knob,bar,desk,cover,section,mark,
 fit:el=>!!(el.matches&&el.matches('.one .big')&&fitNumber(el))};
}
