KIT_ART.photo=(w,h)=>`<img src="images/hill.jpg" width="${w}" height="${h}" style="object-fit:cover;display:block" alt="A hill">`;
KIT_PARTS.tap=(s,el)=>{let n=0;const b=el.querySelector('.tap'),show=()=>b.textContent=`Pressed ${n} times`;b.addEventListener('click',()=>{n++;show()});return{reset(){n=0;show()}}};
