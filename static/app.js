(function(){
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const money=n=>window.CUR+Number(n).toLocaleString('en-IN'),esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(m,err){const t=$('#toast');t.textContent=m;t.className='show'+(err?' err':'');clearTimeout(t._h);t._h=setTimeout(()=>t.className='',2300)}
async function post(u,b){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':(document.querySelector('meta[name=csrf]')||{}).content||''},body:JSON.stringify(b||{})});return{status:r.status,data:await r.json().catch(()=>({}))}}
function setCount(n){$$('.cartb span').forEach(e=>{e.textContent=n;e.classList.remove('pop');void e.offsetWidth;e.classList.add('pop')})}
document.addEventListener('click',async e=>{
 const add=e.target.closest('[data-add]');
 if(add){e.preventDefault();const r=await post('/api/cart/add/'+add.dataset.add,{src:add.dataset.src||''});if(r.data.ok){setCount(r.data.count);toast('Added to your cart');const o=add.textContent;add.textContent='Added \u2713';setTimeout(()=>add.textContent=o,1200)}else toast(r.data.msg||'Could not add',true);return}
 const many=e.target.closest('[data-addmany]');
 if(many){const r=await post('/api/cart/add_many',{ids:many.dataset.addmany.split(','),src:many.dataset.src||''});if(r.data.ok){setCount(r.data.count);toast(r.data.added+' items added to your cart')}return}
 const w=e.target.closest('[data-wish]');
 if(w){e.preventDefault();const r=await post('/api/wish/'+w.dataset.wish);if(r.status===401){toast('Sign in as a customer to use the wishlist',true);return}w.classList.toggle('on',r.data.on);if(w.dataset.label)w.textContent=r.data.on?'Remove from Wishlist':'Add to Wishlist';toast(r.data.on?'Saved to your wishlist':'Removed from wishlist');return}
 const sc=e.target.closest('[data-scroll]');
 if(sc){const row=sc.closest('.sec').querySelector('.rowscroll');row.scrollBy({left:+sc.dataset.scroll*row.clientWidth*.85,behavior:'smooth'});return}
 const chip=e.target.closest('.chip');if(chip){ask(chip.textContent);return}
 if(!e.target.closest('.sw'))$('#sg').hidden=true;
});
/* live search suggestions with typo correction */
const inp=$('.sbar input[name=q]'),box=$('#sg');let tmr,sel=-1;
function items(){return $$('.sgi,.sgp',box)}
function mark(){items().forEach((el,i)=>el.classList.toggle('sel',i===sel))}
if(inp){
 inp.addEventListener('input',()=>{clearTimeout(tmr);const q=inp.value.trim();if(!q){box.hidden=true;return}
  tmr=setTimeout(async()=>{const d=await(await fetch('/api/suggest?q='+encodeURIComponent(q))).json();let h='';
   if(d.correction)h+=`<div class="sgc">Showing results for <b>${esc(d.correction)}</b></div>`;
   h+=d.suggestions.map(s=>`<a class="sgi" href="/search?q=${encodeURIComponent(s)}">${esc(s)}</a>`).join('');
   h+=d.products.map(p=>`<a class="sgp" href="${p.url}?src=search"><img src="${p.img}" alt=""><span>${esc(p.name)}<b>${money(p.price)}</b></span></a>`).join('');
   box.innerHTML=h;box.hidden=!h;sel=-1},140)});
 inp.addEventListener('keydown',e=>{const it=items();if(box.hidden||!it.length)return;
  if(e.key==='ArrowDown'){e.preventDefault();sel=(sel+1)%it.length;mark()}else if(e.key==='ArrowUp'){e.preventDefault();sel=(sel<=0?it.length:sel)-1;mark()}
  else if(e.key==='Enter'&&sel>=0){e.preventDefault();location.href=it[sel].href}else if(e.key==='Escape')box.hidden=true})}
/* AI shopping assistant */
const fab=$('#chatfab'),panel=$('#chat'),logEl=$('#chatlog'),chips=$('#chips'),form=$('#chatform'),cin=$('#chatin');let greeted=false;
function bubble(html,cls){const d=document.createElement('div');d.className='msg '+cls;d.innerHTML=html;logEl.appendChild(d);logEl.scrollTop=logEl.scrollHeight;return d}
function cards(ps){if(!ps||!ps.length)return;bubble('<div class="cp">'+ps.map(p=>`<div class="cpi"><a href="${p.url}?src=chat"><img src="${p.img}" alt=""></a><div><a class="n" href="${p.url}?src=chat">${esc(p.name)}</a><div class="pr">${money(p.price)} <s>${money(p.mrp)}</s> <i>${p.off}% off</i></div><div class="muted small">\u2605 ${p.rating} \u00b7 ${esc(p.shop)}</div><button class="btn sm" data-add="${p.id}" data-src="chat">Add to cart</button></div></div>`).join('')+'</div>','bot wide')}
async function ask(t,silent){if(!silent)bubble(esc(t),'me');chips.innerHTML='';const ty=bubble('<span class="typing"><i></i><i></i><i></i></span>','bot');
 const r=await post('/api/chat',{message:t});ty.remove();if(r.data.reply)bubble(esc(r.data.reply),'bot');cards(r.data.products);chips.innerHTML=(r.data.chips||[]).map(c=>`<button class="chip">${esc(c)}</button>`).join('')}
fab.onclick=()=>{panel.hidden=!panel.hidden;fab.classList.toggle('open',!panel.hidden);if(!panel.hidden){cin.focus();if(!greeted){greeted=true;ask('hi',true)}}};
$('#chatx').onclick=()=>{panel.hidden=true;fab.classList.remove('open')};
form.onsubmit=e=>{e.preventDefault();const t=cin.value.trim();if(t){cin.value='';ask(t)}};
})();
