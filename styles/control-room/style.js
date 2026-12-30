/* Control Room: panels on one grid. Teal is data, the brand colour is the loud signal, dark is the voice. */
{
const TE='var(--te)', DK='var(--dk)', LINE='var(--line)', PANEL='var(--panel)';
const HI='var(--hi)', HIT='var(--hit)', LIT='var(--hi-lit)', ONHI='var(--onhi)';
const chip=(x,y,h,c,o='')=>
 `<g transform="translate(${x} ${y}) scale(${h/100})" ${o}>`+
 `<path d="M-32 0V-34a24 24 0 0 1 24 -24H8a24 24 0 0 1 24 24V0z" fill="${c||TE}"/>`+
 `<circle cy="-80" r="19" fill="${c||TE}"/></g>`;
/* switches, sockets, console, lamps, keypad and grille: a control room wall, never a chart */
const sw=(x,y,w,h,on,brand)=>{
 const track=brand?HI:on?TE:LINE, knob=brand?ONHI:on?PANEL:DK;
 const kx=x+((on||brand)?w-h*.3:h*.3);
 return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${h/2}" fill="${track}"/>`+
  `<circle cx="${kx}" cy="${y+h/2}" r="${h*.36}" fill="${knob}"/>`;
};
const panel=(x,y,w,h)=>
 `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6" fill="${PANEL}"/>`;
const wall=()=>{
 let o='';
 [[0,0,458,320],[478,0,458,320],[0,340,936,320],[0,680,298,320],
  [319,680,298,320],[638,680,298,320]].forEach(r=>o+=panel(r[0],r[1],r[2],r[3]));
 /* switch bank */
 for(let r=0;r<3;r++)for(let c=0;c<3;c++)
  o+=sw(61+c*120,76+r*64,96,40,(r+c)%2===0,(r===1&&c===1));
 /* patch bay */
 [[557,100,557,220,TE],[857,100,857,220,HI]].forEach(([x1,y1,x2,y2,col])=>{
  const dx=x1<700?-36:36;
  const d=`M${x1} ${y1}C${x1+dx} ${y1+50} ${x2+dx} ${y2-50} ${x2} ${y2}`;
  if(col===HI) o+=`<path d="${d}" fill="none" stroke="${HIT}" stroke-width="14" `+
   'stroke-linecap="round"/>';
  o+=`<path d="${d}" fill="none" stroke="${col}" stroke-width="8" stroke-linecap="round"/>`;
 });
 [100,220].forEach(y=>[557,657,757,857].forEach(x=>o+=
  `<circle cx="${x}" cy="${y}" r="24" fill="${LINE}"/>`+
  `<circle cx="${x}" cy="${y}" r="11" fill="${DK}"/>`));
 /* operators at a console */
 o+=chip(336,500,140,TE)+chip(468,500,140,TE)+chip(600,500,140,HI);
 o+=`<rect x="96" y="500" width="744" height="16" rx="8" fill="${TE}"/>`+
  `<rect x="112" y="516" width="712" height="100" rx="8" fill="${DK}"/>`;
 for(let i=0;i<8;i++)
  o+=`<rect x="${186+i*74}" y="548" width="46" height="28" rx="5" `+
   `fill="${i===5?LIT:TE}"/>`;
 /* lamps */
 [765,840,915].forEach((y,r)=>[74,149,224].forEach((x,c)=>{
  const brand=r===1&&c===1;
  o+=`<circle cx="${x}" cy="${y}" r="24" fill="${brand?HI:TE}"`+
   (brand?` stroke="${HIT}" stroke-width="6"`:'')+'/>';
 }));
 /* keypad */
 for(let r=0;r<4;r++)for(let c=0;c<3;c++){
  const brand=r===3&&c===2;
  o+=`<rect x="${370+c*70}" y="${731+r*58}" width="56" height="44" rx="6" `+
   `fill="${brand?HI:TE}"`+(brand?` stroke="${HIT}" stroke-width="4"`:'')+'/>';
 }
 /* vent grille */
 for(let r=0;r<5;r++)for(let c=0;c<4;c++)
  o+=`<rect x="${686+c*54}" y="${765+r*34}" width="40" height="14" rx="7" fill="${TE}"/>`;
 return `<svg width="936" height="1000">${o}</svg>`;
};
/* a highlighted bar is hatched and drawn in the text-safe brand colour */
const bar=(x,y,w,h,c,dir,dl)=>{
 const cls=dir==='x'?'gx':'gy';
 const at=`class="${cls}" style="--d:${dl}s" x="${x}" y="${y}" width="${w}" height="${h}"`;
 if(c!==HI) return `<rect ${at} fill="${c}"/>`;
 return '<defs><pattern id="cr-hi" style="visibility:visible" width="16" height="16" '+
  'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'+
  `<rect width="16" height="16" fill="${HIT}"/>`+
  `<rect width="5" height="16" fill="${PANEL}"/></pattern></defs>`+
  `<rect ${at} fill="url(#cr-hi)"/>`;
};
const section=s=>{
 const k=s.k||0; let o='';
 [0,270,540].forEach(y=>o+=
  `<rect x="0" y="${y}" width="546" height="230" rx="8" fill="${TE}" fill-opacity=".38"/>`);
 for(let r=0;r<2;r++)for(let c=0;c<3;c++)
  o+=sw(63+c*150,44+r*96,120,46,(r+c+k)%2===0,(r===0&&c===k%3));
 for(let r=0;r<2;r++)for(let c=0;c<4;c++)o+=
  `<rect x="${93+c*96}" y="${309+r*88}" width="72" height="64" rx="8" `+
  `fill="${r===1&&c===(k+2)%4?LIT:LINE}"/>`;
 for(let r=0;r<5;r++)for(let c=0;c<4;c++)o+=
  `<rect x="${106+c*90}" y="${584+r*32}" width="64" height="14" rx="7" `+
  `fill="${LINE}" fill-opacity=".85"/>`;
 return `<svg width="546" height="770">${o}</svg>`;
};
KIT.style={
 name:'control-room', pace:480,motion:{gap:45,ms:360,far:16}, stroke:1.8, person:chip, bar,
 chart:{size:30,stroke:7,dot:14,width:.74,axis:3},
 desk:(x,y,z)=>
  `<rect x="${x}" y="${y-z*.74}" width="${z*.84}" height="${z*.74}" rx="4" fill="${DK}"/>`+
  `<rect x="${x+z*.12}" y="${y-z*.62}" width="${z*.6}" height="${z*.2}" fill="${LIT}"/>`,
 cover:()=>wall(),
 section:s=>section(s),
 each(el){
  if(!el.classList.contains('t-quiz')) return;
  const opts=[...el.querySelectorAll('.opts li .t')].map(n=>n.textContent.trim());
  const simple=opts.length===3&&opts.every(t=>t.length<=16);
  const list=el.querySelector('.opts');
  if(list) list.classList.toggle('simple3',simple);
 }};
}
