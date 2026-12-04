const CAPS=["connect","signals","payoff","line","wallet"];
let cap="all";
function paintTiles(){
 document.querySelectorAll('.tile').forEach(t=>{
  const f=Object.fromEntries((t.dataset.fits||'').split(' ').filter(Boolean).map(x=>x.split(':')));
  const bar=t.querySelector('.tfit'); if(!bar) return;
  bar.innerHTML=CAPS.map(c=>`<i class="${f[c]||'none'}${cap!=='all'&&c!==cap?' dim':''}"></i>`).join('');
 });
 document.querySelectorAll('svg.grid rect').forEach(r=>r.classList.toggle('dim',cap!=='all'&&r.dataset.c!==cap));
 document.querySelectorAll('.fits tr').forEach(r=>r.classList.toggle('lit',cap!=='all'&&r.dataset.c===cap));
}
function open(t,scroll){
 document.querySelectorAll('.lender').forEach(s=>s.hidden=s.id!=='d-'+t);
 document.querySelectorAll('.tile').forEach(b=>b.classList.toggle('on',b.dataset.t===t));
 const p=document.getElementById('pick'); if(p) p.hidden=true;
 if(scroll){const s=document.getElementById('d-'+t); s&&s.scrollIntoView({behavior:'smooth',block:'start'});}
}
document.querySelectorAll('.seg button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.seg button').forEach(x=>x.setAttribute('aria-checked',String(x===b)));
 cap=b.dataset.c; paintTiles();
}));
document.querySelectorAll('.tile').forEach(b=>b.addEventListener('click',()=>open(b.dataset.t,true)));
document.querySelectorAll('svg.grid [data-t]').forEach(r=>r.addEventListener('click',()=>open(r.dataset.t,true)));
paintTiles();
const first=document.querySelector('.tile'); if(first) open(first.dataset.t,false);
