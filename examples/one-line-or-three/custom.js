/* Custom drawings for this deck. They use the style's own person, so they match in all six styles. */
{
const P=(...a)=>KIT.style.person(...a),range=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('');
const desk=(x,y,z)=>KIT.style.desk?KIT.style.desk(x,y,z):`<rect x="${x}" y="${y-z}" width="${z*.8}" height="${z}" fill="var(--ink)"/>`;
const ground=(a,b,y)=>`<path d="M${a} ${y}H${b}" stroke="var(--ink)" stroke-width="3" stroke-opacity=".35"/>`;
const mini=(rows,n)=>(w,h)=>{const H=h/3,z=Math.min(H*.88,(w-150)/(n*.86));let o='';for(let r=0;r<3;r++){const y=(r+1)*h/3-8;o+=desk(0,y,z*.9);if(rows===3)o+=range(n,i=>P(z*1.5+i*z*.86,y,z))}if(rows===1)o+=`<path d="M${z*.95} ${h/3-8-z*.45}H${z*1.3}V${h-8-z*.45}H${z*.95}M${z*1.3} ${2*h/3-8-z*.45}H${z*1.55}" fill="none" stroke="var(--ink)" stroke-width="4"/>`+range(n,i=>P(z*1.95+i*z*.86,2*h/3-8,z));return`<svg width="${w}" height="${h}">${o}</svg>`};
KIT_ART.threeLines=mini(3,5);KIT_ART.oneLine=mini(1,7);
KIT_ART.stuck=(w,h)=>{const m=w/2,z=Math.min(h/3-44,150),row=r=>h*(r+1)/3-26;let o='';
 for(let r=0;r<3;r++){const y=row(r);o+=desk(70,y,z)+desk(m+70,y,z)+ground(70,m-70,y);const slow=r===1;o+=range(slow?5:2,i=>P(70+z*1.5+i*z*.72+(slow&&i?z*.35:0),y,z,slow&&!i?'var(--hi)':undefined))}
 const y=row(1),x=m+70+z*1.35;o+=`<path d="M${m+70+z*.95} ${row(0)-z/2}H${x}V${row(2)-z/2}H${m+70+z*.95}M${x} ${y-z/2}H${x+z*.35}" fill="none" stroke="var(--ink)" stroke-width="4"/>`+range(5,i=>P(x+z*.8+i*z*.72,y,z));
 return`<svg width="${w}" height="${h}"><path d="M${m} 30V${h-30}" stroke="var(--line)" stroke-width="3"/>${o}</svg>`};
}
