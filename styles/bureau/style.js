/* Bureau: solid figures on a strict grid. The highlight colour marks the one thing that matters. */
{
const man=(x,y,h,c='var(--ink)',o='')=>`<g transform="translate(${x-h*15/72} ${y-h}) scale(${h/72})" ${o}>`+
  `<circle cx="15" cy="13" r="12.5" fill="${c}"/>`+
  `<path d="M0 72V44a15 15 0 0 1 30 0V72z" fill="${c}"/></g>`;
const grid=red=>{
  let o='';
  for(let r=0;r<6;r++)for(let c=0;c<6;c++){
    const i=r*6+c;
    o+=man(44+c*129,124+r*136,112,i===red?'var(--hi)':'var(--ink)');
  }
  return`<svg width="734" height="806" viewBox="0 0 734 806">${o}</svg>`;
};
KIT.style={name:'bureau',pace:950,motion:{gap:75,ms:560,far:30,turn:'side'},cap:'butt',stroke:1.7,person:man,chart:{size:31,stroke:7,dot:14},
  desk:(x,y,z)=>`<rect x="${x}" y="${y-z*.78}" width="${z*.8}" height="${z*.78}" fill="var(--ink)"/>`,
  cover:(s,D,end)=>grid(end?-1:15),
  section:()=>{
    const people=[0,1,2,3].map(i=>man(60+i*140,220,200,i===3?'var(--hit)':'var(--bg)')).join('');
    return`<svg width="560" height="220">${people}</svg>`;
  }};
}
