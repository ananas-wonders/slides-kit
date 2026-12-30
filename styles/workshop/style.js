/* Workshop: game pieces on a table. Big shapes, one shadow, a bounce when things arrive.
   Every colour comes from a CSS variable so a brand colour and RTL reach the drawings too. */
{
const PC=[
  ['var(--bl)','var(--bl2)'],
  ['var(--co)','var(--co2)'],
  ['var(--ink)','var(--ink2)'],
  ['var(--bg)','var(--bg2)'],
  ['var(--wh)','var(--wh2)']
];let q=0;
/* coral is kept for the piece that matters, so pieces without a colour are only brand or dark.
   The brand pawn gets an ink edge so a pale brand still reads on the yellow table. */
const pawn=(x,y,h,c,o='',k)=>{
  const idx=c?null:(k??[0,2][q++%2]);
  const [a,b]=c?[c,`color-mix(in srgb,${c} 82%,black)`]:PC[idx];
  const edge=k!=null&&idx===0?' stroke="var(--bl2)" stroke-width="7" stroke-linejoin="round"':'';
  return`<g transform="translate(${x} ${y}) scale(${h/300})" ${o}>`+
    `<path fill="${a}"${edge} d="M-36 -188C-36 -120 -58 -84 -92 -52C-104 -40 -104 0 -92 0H92C104 0 104 -40 92 -52C58 -84 36 -120 36 -188Z"/>`+
    `<rect x="-62" y="-206" width="124" height="26" rx="13" fill="${b}"/>`+
    `<circle cy="-246" r="54" fill="${a}"${edge}/>`+
    `<path fill="${b}" d="M-92 0C-104 0 -104 -40 -92 -52L-86 -57C-70 -36 70 -36 86 -57L92 -52C104 -40 104 0 92 0Z"/></g>`;
};
const line=(n,h,y,ks)=>Array.from({length:n},(_,i)=>pawn(130+i*236,y+(i%2?26:0),h,null,'',ks[i%ks.length])).join('');
KIT.style={name:'workshop',pace:700,motion:{gap:90,ms:620,far:60,ease:'cubic-bezier(.3,1.7,.5,1)',turn:'up'},stroke:2.4,person:pawn,
 chart:{size:34,stroke:10,dot:14,axis:6},
 knob:'<svg width="44" height="44" viewBox="0 0 44 44"><path d="M15 11L4 22L15 33M29 11L40 22L29 33" fill="none" stroke="currentColor" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
 bar:(x,y,w,h,c,dir,dl)=>{
   const hi=c&&c.indexOf('--hi')>=0;
   const edge=hi?' stroke="var(--ink)" stroke-width="8" stroke-dasharray="20 14" stroke-linejoin="round"':'';
   return`<rect class="g${dir}" style="--d:${dl}s" x="${x}" y="${y}" width="${w}" height="${h}" rx="18" fill="${c}"${edge}/>`;
 },
 desk:(x,y,z)=>`<rect x="${x}" y="${y-z*.8}" width="${z*.8}" height="${z*.8}" rx="${z*.18}" fill="var(--ink)"/><circle cx="${x+z*.4}" cy="${y-z*.4}" r="${z*.13}" fill="var(--bg)"/>`,
 cover:()=>`<svg class="wsart" viewBox="0 0 1920 420" width="1920" height="420">${line(8,400,440,[0,1,4,2])}</svg>`,
 section:()=>`<svg class="wsart" viewBox="0 0 1920 330" width="1920" height="330">${line(8,330,350,[3,1,4,2])}</svg>`,
 mark:()=>`<svg class="wsart" viewBox="0 0 560 420" width="560" height="420">${pawn(170,430,360,null,'',0)}${pawn(390,450,400,null,'',1)}</svg>`,
 each(el){
   const src=el.querySelector&&el.querySelector(':scope > .src');
   if(!src)return;
   const names=el.querySelector(':scope > .names');
   el.style.setProperty('--names-h',(names?names.offsetHeight:0)+'px');
 }};
}
