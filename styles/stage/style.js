/* Stage: type is the picture. Anybody fills the wall with its width axis;
   Noto Sans Arabic does the same with its own 62.5 to 100 axis and is fitted by size too. */
{
const AR=/[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]/;
const ARL=/[\u0621-\u064A\u066E-\u06D3\u06D5\u06EE-\u06EF\u06FA-\u06FF\u0750-\u077F\u08A0-\u08FF]/;
const hasAr=s=>AR.test(s||'');
const lhOf=s=>ARL.test(s||'')?1.25:hasAr(s)?1:.78;
const wd=(n,v)=>{n.style.fontVariationSettings=`"wdth" ${v}`};
const wt=v=>v>=100?900:v<=50?700:Math.round(700+(v-50)*4);
const axis=(n,v)=>{wd(n,v);n.style.fontWeight=wt(v)};
const lum=c=>{
  const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};
  return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2]);
};
const rgbOf=s=>{
  const a=((s||'').match(/[\d.]+/g)||[]).slice(0,3).map(Number);
  return /^color\(/.test(s||'')?a.map(v=>v*255):a;
};
const norm=s=>String(s).replace(/[\u0660-\u0669\u06F0-\u06F9]/g,c=>String(c.charCodeAt(0)&15));
const sepCache={};
const seps=locale=>{
  const k=locale||'en-US';
  if(sepCache[k])return sepCache[k];
  let d='.',g=',';
  try{
    new Intl.NumberFormat(k).formatToParts(12345.6).forEach(p=>{
      if(p.type==='decimal')d=norm(p.value);
      if(p.type==='group')g=norm(p.value);
    });
  }catch(e){}
  d=d.replace(/\u066B/g,'.').replace(/\u066C/g,',');
  g=g.replace(/\u066B/g,'.').replace(/\u066C/g,',');
  if(d.length!==1)d='.';
  if(g.length!==1||g===d)g=',';
  return sepCache[k]={d,g};
};
/* fit a line to a width: first the width axis, then the type size */
const wall=(n,W,H)=>{
  const txt=n.textContent,ar=hasAr(txt),lh=lhOf(txt);
  const lo=ar?62.5:50,hi=ar?100:150,fs0=ar?H/lh:H/.76;
  const set=v=>axis(n,v);
  n.style.lineHeight=lh;n.style.fontSize=fs0+'px';
  set(lo);
  const wlo=n.offsetWidth;
  if(wlo>W){n.style.fontSize=(fs0*W/wlo*.995)+'px';return lo}
  set(hi);
  const whi=n.offsetWidth;
  if(Math.abs(whi-wlo)<1){ /* no width axis in this font: fit by size */
    const z=fs0*W/whi*.995;
    if(Number.isFinite(z))n.style.fontSize=Math.min(z,fs0*1.3)+'px';
    return hi;
  }
  let a=lo,b=hi;
  for(let i=0;i<8;i++){const m=(a+b)/2;set(m);n.offsetWidth>W?b=m:a=m}
  set(a);
  if(n.offsetWidth>W+1)n.style.fontSize=parseFloat(n.style.fontSize)*W/n.offsetWidth*.995+'px';
  return a;
};
/* break a sentence into 1 to 4 lines whose letters end up at a comfortable width for this wall.
   Prefer a split that keeps the width axis at 65 or wider when one exists. */
const split=(t,W,H,st)=>{
  if(t.includes('\n'))return t.split('\n');
  const w=t.split(/\s+/);
  const ar=hasAr(t),lh=lhOf(t),target=ar?.44:.62;
  const total=w.reduce((n,s)=>n+s.length,0);
  const cands=[];
  for(let k=1;k<=Math.min(4,w.length);k++){
    const fs=Math.min((H-(k-1)*20)/k,520)/(ar?lh:.76);
    let bestK=[t],bsK=1e9;
    const rec=(i,l)=>{
      if(l.length===k-1){
        const a=[...l,w.slice(i).join(' ')],n=a.map(s=>s.length);
        const big=Math.max(...n),small=Math.max(1,Math.min(...n)),avg=total/k;
        let score=Math.abs(Math.log((W/(fs*big))/target))*3;
        score+=(big/small-1)*(ar?2.2:1);
        score+=Math.abs(big-avg)/avg*2;
        if(k>1&&(w.length>4||k>2)&&a.some(s=>s.trim().split(/\s+/).length===1))score+=ar?8:4;
        if(ar&&w.length>=2&&w.length<=4)score+=k===2?0:1.5;
        if(score<bsK){bsK=score;bestK=a}
        return;
      }
      for(let j=i+1;j<=w.length-(k-1-l.length);j++)rec(j,[...l,w.slice(i,j).join(' ')]);
    };
    rec(0,[]);
    cands.push({lines:bestK,score:bsK,fs});
  }
  if(cands.length===1)return cands[0].lines;
  const probe=document.createElement('span');
  probe.style.cssText='position:absolute;left:-9999px;top:-9999px;visibility:hidden;display:inline-block;white-space:nowrap';
  probe.style.fontFamily=st&&st.fontFamily||'';
  probe.style.textTransform=st&&st.textTransform||'none';
  if(st&&st.letterSpacing&&st.letterSpacing!=='normal')probe.style.letterSpacing=st.letterSpacing;
  document.body.appendChild(probe);
  const lo=ar?62.5:50,hi=ar?100:150;
  const minAxis=c=>{
    probe.style.fontSize=c.fs+'px';
    let m=hi;
    for(const line of c.lines){
      probe.textContent=line;
      const set=v=>{probe.style.fontVariationSettings=`"wdth" ${v}`;probe.style.fontWeight=wt(v)};
      set(lo);
      const wlo=probe.offsetWidth;
      if(wlo>W+1){m=Math.min(m,lo);continue}
      set(hi);
      const whi=probe.offsetWidth;
      if(Math.abs(whi-wlo)<1){m=Math.min(m,hi);continue}
      let a=lo,b=hi;
      for(let i=0;i<8;i++){const mid=(a+b)/2;set(mid);probe.offsetWidth>W+1?b=mid:a=mid}
      m=Math.min(m,a);
    }
    return m;
  };
  try{
    cands.forEach(c=>{c.minW=minAxis(c);if(c.minW<lo)c.score+=6});
    const free=cands.filter(c=>c.minW>=65);
    const pick=(free.length?free:cands).reduce((a,b)=>b.score<a.score?b:a);
    return pick.lines;
  }finally{probe.remove()}
};
/* a poster figure: a ball and a wedge */
const blockman=(x,y,h,c,o='')=>`<g transform="translate(${x} ${y}) scale(${h/100})" fill="${c||'var(--ink)'}" ${o}><circle cy="-80" r="20"/><path d="M-33 -54H33L21 0H-21Z"/></g>`;
/* end of figure */
const esc=s=>s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const poster=(e,H,W=1776)=>{
  const cs=getComputedStyle(e);
  const l=split(e.dataset.raw,W,H,{fontFamily:cs.fontFamily,textTransform:cs.textTransform,letterSpacing:cs.letterSpacing});
  e.innerHTML=l.map(s=>`<span class="w">${esc(s)}</span>`).join('');
  /* capitals with accents need air above them; Arabic marks need air on every line */
  const arLine=l.some(s=>ARL.test(s));
  const marks=/[\u064B-\u065F\u0670\u06D6-\u06ED]/;
  const air=l.map(s=>{
    let a=/[\u0300-\u031B]/.test(s.normalize('NFD').toUpperCase())?.27:0;
    if(ARL.test(s))a+=marks.test(s)?.38:.2;
    else if(arLine)a+=marks.test(s)?.3:.12;
    return a;
  });
  const h=(H-(l.length-1)*20)/(l.length+air.reduce((a,b)=>a+b,0));
  [...e.children].forEach((n,i)=>{
    n.style.marginTop=air[i]*Math.min(h,520)+'px';
    n.style.display='inline-block';n.style.width='max-content';
    n.dataset.w=wall(n,W,Math.min(h,520));
    n.style.display='block';
    if(l.length===1)n.style.marginInline='auto';
  });
};
const factValue=F=>v=>{
  if(typeof v==='number')return v;
  const s=String(v??''),m=s.match(/^\s*\{\{([\w-]+)\}\}\s*$/);
  if(m&&F[m[1]])return typeof F[m[1]].value==='number'?F[m[1]].value:String(F[m[1]].show??F[m[1]].value??'');
  return s;
};
const numVal=(raw,locale,F)=>{
  const x=factValue(F)(raw);
  if(typeof x==='number')return Number.isFinite(x)?x:null;
  let s=norm(x);
  if(!/\d/.test(s))return null;
  s=s.replace(/\u066B/g,'.').replace(/\u066C/g,',').replace(/[\s\u00a0\u202f\u2009]/g,'');
  let neg=false;
  if(/^[\-\u2212]/.test(s)){neg=true;s=s.slice(1)}else if(/^\+/.test(s))s=s.slice(1);
  const {d,g}=seps(locale);
  const escRe=c=>c.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  s=s.replace(new RegExp(`[^0-9${escRe(d)}${escRe(g)}.,]`,'g'),'');
  if(!s||!/\d/.test(s))return null;
  if(d===','){s=s.replace(/\./g,'').replace(/,/g,'.')}
  else{s=s.replace(new RegExp(escRe(g),'g'),'').replace(new RegExp(escRe(d),'g'),'.').replace(/,/g,'')}
  const p=s.split('.'),n=Number(p.length>2?p.join(''):s);
  if(!Number.isFinite(n))return null;
  return neg?-n:n;
};
KIT.style={
 name:'stage',ownNumbers:true,pace:620,motion:{gap:55,ms:460,far:60,ease:'cubic-bezier(.1,.9,.2,1)',turn:'side'},stroke:2.6,cap:'butt',person:blockman,
 chart:{size:37.5,stroke:12,dot:20,width:.94,axis:8},
 desk:(x,y,z)=>`<rect x="${x}" y="${y-z*.8}" width="${z*.86}" height="${z*.8}" fill="var(--ink)"/>`,
 ownCards:'.pts', // each() fits these headings by their width axis
 fit(e){
  const s=e.closest('.slide');
  if(!e.dataset.raw)e.dataset.raw=e.innerHTML.replace(/<br>/g,'\n').replace(/<[^>]+>/g,'')
    .replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
  if(e.matches('h1')){poster(e,s.querySelector('.brand-logo-hero')?520:640);return true}
  if(e.matches('.t-section h2')){poster(e,640);return true}
  if(e.matches('.qtext')&&hasAr(e.textContent)){
    const cs=getComputedStyle(e),maxH=parseFloat(cs.maxHeight)||640;
    e.style.fontSize='';e.style.lineHeight='';
    const base=parseFloat(getComputedStyle(e).fontSize)||132;
    const cv=document.createElement('canvas'),cx=cv.getContext('2d');
    cx.font=`${cs.fontWeight} 100px ${cs.fontFamily}`;
    const say=e.querySelector('.qsay')||e;
    const m=cx.measureText(say.textContent.trim());
    const ratio=(m.actualBoundingBoxAscent+m.actualBoundingBoxDescent)/100;
    e.style.lineHeight=Math.max(1.4,ratio+.04).toFixed(3);
    const fits=()=>e.scrollHeight<=maxH+1&&e.scrollWidth<=e.clientWidth+1;
    let lo=40,hi=base;
    for(let k=0;k<14;k++){
      const mid=(lo+hi)/2;
      e.style.fontSize=mid+'px';
      if(fits())lo=mid;else hi=mid;
    }
    e.style.fontSize=Math.floor(lo)+'px';
    return true;
  }
  if(e.matches('.t-statement .say')){s.classList.contains('drawn')?poster(e,700,1040):poster(e,700);return true}
  if(e.matches('.big')){
    const one=e.closest('.one'),b=e.querySelector('b'),u=e.querySelector('span');
    const say=one.querySelector('.say');
    const cs=getComputedStyle(one);
    const padY=parseFloat(cs.paddingTop)+parseFloat(cs.paddingBottom);
    const sayH=say&&say.textContent.trim()?say.offsetHeight+24:0;
    const avail=one.clientHeight-padY-sayH;
    const uH=u.textContent.trim()?u.offsetHeight+16:0;
    const cap=Math.max(120,avail-uH);
    b.style.width='max-content';
    wall(b,1780,cap*.97);
    const lh=hasAr(b.textContent)?1.12:1.04;
    let fs=parseFloat(b.style.fontSize);
    if(fs*lh>cap)fs=cap*fs/(fs*lh);
    b.style.fontSize=fs+'px';
    b.style.lineHeight=lh;
    const cv=document.createElement('canvas'),cx=cv.getContext('2d');
    const csB=getComputedStyle(b),csU=getComputedStyle(u);
    cx.direction=csB.direction||'ltr';
    cx.font=`${csB.fontWeight} ${fs}px ${csB.fontFamily}`;
    const mb=cx.measureText(b.textContent.trim());
    const hs=b.offsetWidth/Math.max(1,mb.width);
    const bBear=Math.max(0,(cx.direction==='rtl'?mb.actualBoundingBoxRight-mb.width
      :-mb.actualBoundingBoxLeft))*hs;
    const word=(u.textContent.trim().split(/\s+/)[0]||'');
    cx.direction=csU.direction||'ltr';
    cx.font=`${csU.fontWeight} ${parseFloat(csU.fontSize)}px ${csU.fontFamily}`;
    const mu=cx.measureText(word);
    const uBear=Math.max(0,cx.direction==='rtl'?mu.actualBoundingBoxRight-mu.width
      :-mu.actualBoundingBoxLeft);
    u.style.marginInlineStart=Math.max(0,Math.round((bBear-uBear)*10)/10)+'px';
    return true;
  }
  return false;
 },
 each(el,s,i){
  const type=s.type;
  const g=type==='cover'?0:type==='section'?1:type==='thanks'?0:type==='statement'?1
    :type==='compare'?2:[2,0,1][(s.n||i)%3];
  el.classList.add('g'+g);el.dataset.g=g;
  el.dataset.tone=lum(rgbOf(getComputedStyle(el).color))>.5?'dark':'light';
  const bgc=rgbOf(getComputedStyle(el).backgroundColor);
  el.classList.toggle('brand-on-dark',bgc.length>=3&&lum(bgc)<.45);
  if(type==='points'){
    [...el.querySelectorAll('.pts h3')].forEach(n=>{
      const ar=hasAr(n.textContent),lo=ar?62.5:50,hi=ar?100:150;
      n.style.width='max-content';axis(n,lo);
      let z=parseFloat(getComputedStyle(n).fontSize);
      n.style.whiteSpace='';
      while(n.offsetWidth>1180&&z>26){z*=.95;n.style.fontSize=z+'px'}
      if(n.offsetWidth>1180){n.style.width='1180px';n.style.whiteSpace='normal';return}
      let a=lo,b=hi;
      for(let k=0;k<7;k++){const m=(a+b)/2;axis(n,m);n.offsetWidth>1180?b=m:a=m}
      axis(n,Math.min(a,ar?100:130));
    });
  }
  if(type==='steps'){
    el.querySelectorAll('.stp .n').forEach(n=>{
      if(ARL.test(n.textContent))n.classList.add('arword');
    });
  }
  if(type==='compare'){
    const D=KIT.D||{},F=KIT.F||{},locale=D.locale||'en-US',A=s.a||{},B=s.b||{};
    const uv=v=>String(KIT.plain?KIT.plain(v||''):(v||'')).trim().toLowerCase();
    const unit=q=>{
      const u=uv(q.unit);
      return /%/.test(String(factValue(F)(q.value)))?(u?u+' ':'')+'%':u;
    };
    const va=numVal(A.value,locale,F),vb=numVal(B.value,locale,F);
    const ok=va!=null&&vb!=null&&va>=0&&vb>=0&&va+vb>0&&unit(A)===unit(B);
    let r=ok?va/(va+vb):.5;
    if(ok&&va<vb&&r>.5)r=.5;
    if(ok&&va>vb&&r<.5)r=.5;
    r=Math.min(.8,Math.max(.2,r));
    const W=[Math.round(1920*r),1920-Math.round(1920*r)];
    const v=el.querySelector('.verdict'),sides=[...el.querySelectorAll('.side')];
    const wide=W[0]>=W[1]?0:1;
    v.style.width=Math.max(...W)-150+'px';
    v.classList.toggle('on-hi',!!(sides[wide]&&sides[wide].classList.contains('hi')));
    if(wide!==0)v.style.insetInlineStart=(W[0]+52)+'px';
    const reserve=v.offsetHeight+48;
    const info=sides.map((d,k)=>{
      const b=d.querySelector('.val b'),val=d.querySelector('.val'),span=val.querySelector('span');
      const cs=getComputedStyle(d);
      const uTxt=span?span.textContent.trim():'';
      let unitW=0;
      if(uTxt){
        const rg=document.createRange();rg.selectNodeContents(span);
        unitW=rg.getBoundingClientRect().width;
      }
      const glyphs=(b.textContent||'').trim().length;
      const inner=W[k]-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);
      return {d,b,h3:d.querySelector('h3'),val,span,cs,unitW,glyphs,inner};
    });
    const beside=info.every(x=>x.unitW>0&&x.glyphs<=5&&x.unitW+16<=x.inner*.42);
    info.forEach((x,k)=>{
      const {d,b,h3,span,cs,unitW}=x;
      d.style.width=W[k]+'px';
      d.classList.toggle('unit-inline',beside);
      const spanH=span&&!beside?span.offsetHeight+parseFloat(getComputedStyle(span).marginTop):0;
      const cap=Math.max(160,Math.round(d.clientHeight-parseFloat(cs.paddingTop)
        -parseFloat(cs.paddingBottom)-h3.offsetHeight-spanH-reserve));
      const room=Math.max(140,W[k]-120-(beside?unitW+16:0));
      b.style.width='max-content';wall(b,room,cap*.98);
      const lh=hasAr(b.textContent)?1.12:1.04;
      let fs=parseFloat(b.style.fontSize);
      if(fs*lh>cap)fs=cap*fs/(fs*lh);
      b.style.fontSize=fs+'px';
      b.style.lineHeight=lh;
    });
  }
 },
 enter(el,s,stage){
  stage.dataset.g=el.dataset.g;
  const calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
  el.querySelectorAll('h1 .w,.t-section h2 .w,.say .w').forEach((n,i)=>{
    const to=+n.dataset.w,lo=hasAr(n.textContent)?62.5:50,ease='cubic-bezier(.1,.9,.2,1)';
    n.style.transition='none';axis(n,lo);void n.offsetWidth;
    if(!calm)n.style.transition=`font-variation-settings .8s ${ease} ${i*.08}s, font-weight .8s ${ease} ${i*.08}s`;
    axis(n,to);
  });
 },
};
}
