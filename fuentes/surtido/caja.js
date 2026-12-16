'use strict';
const $ = id => document.getElementById(id);
const pesos = cents => '$' + (cents/100).toFixed(2);
const key = 'lista-surtida-local-v2' + (window.idCatalogo || '');
const newList = grade => ({grade, owned:{}, accepted:{}, priorities:{}, limited:false, budget:'150', step:'quote'});
const blank = () => ({...newList('3'), history:[], stock:Object.fromEntries(Object.entries(variantes).map(([sku,item])=>[sku,item[3]]))});
let state = blank();
try { state = JSON.parse(sessionStorage.getItem(key)) || state }
catch { $('storage').hidden = false }
const art = {
  cuaderno:'<rect x="9" y="5" width="29" height="36" rx="3" fill="#6894fb"/><path d="M16 5v35M6 12h6M6 20h6M6 28h6M6 36h6"/><path d="M21 12h12v8H21Z" fill="white"/>',
  lapiz:'<g transform="rotate(40 23 23)"><path d="M17 3h12v31l-6 9-6-9Z" fill="#ffd54d"/><path d="M17 3h12v7H17Z" fill="#ff9596"/><path d="M17 14h12M23 14v19m-6 1h12"/></g>',
  colores:'<path d="M8 21V11l4-8 4 8v10M20 21V11l4-8 4 8v10M32 21V11l4-8 4 8v10" fill="#ffc44f"/><path d="M6 17h36v24H6Z" fill="#ff8e76"/><path d="m16 32 7-8 7 8-7 5Z" fill="#fff"/>',
  tijera:'<path d="m17 30 18-26q3 9-6 18l-4 3M30 30 12 4q-3 9 6 18l4 3" fill="white"/><circle cx="14" cy="34" r="7" fill="#f79097"/><circle cx="33" cy="34" r="7" fill="#f79097"/><circle cx="23" cy="22" r="2" fill="white"/>',
  goma:'<g transform="rotate(-40 23 22)"><rect x="6" y="12" width="35" height="21" rx="5" fill="#fff"/><path d="M18 12h15v21H18Z" fill="#f999ac"/></g>',
  regla:'<g transform="rotate(-36 23 23)"><rect x="3" y="15" width="41" height="16" rx="2" fill="#ffdc63"/><path d="M9 16v7m6-7v4m6-4v7m6-7v4m6-4v7m6-7v4"/></g>'
};
art.verde = art.cuaderno.replace('#6894fb','#68daba');
const icon = id => '<svg class="icon" viewBox="0 0 48 48" stroke="#142c54" stroke-linejoin="round" stroke-linecap="round" stroke-width="2.1" fill="none" aria-hidden="true">'+art[id]+'</svg>';
const product = sku => variantes[sku][0] + ' · ' + variantes[sku][1];
function toCents(value) {
  const match = /^(\d{1,9})(?:[.,](\d{0,2}))?$/.exec(value.trim());
  return match ? Number(match[1])*100 + Number((match[2] || '').padEnd(2, '0')) : null;
}
function quote(s) {
  const limit = s.limited ? toCents(s.budget) : null;
  const bag = [], unavailable = [], deferred = [];
  let amount = 0, units = 0, ownedTotal = 0;
  const choices = grados[s.grade].map(([sku,want,alt]) => {
    const own = s.owned[sku] || 0;
    const primary = Math.min(want-own, s.stock[sku]);
    const offer = alt ? Math.min(want-own-primary,s.stock[alt]) : 0;
    const accepted = !!(offer && s.accepted[sku]);
    const codes = Array(primary).fill(sku);
    if (accepted) codes.push(...Array(offer).fill(alt));
    // Los dos colores cubren un solo renglón y solo compiten con permiso.
    if (s.limited) codes.sort((a,b) => variantes[a][2] - variantes[b][2]);
    const rest = want-own-codes.length;
    if (rest) unavailable.push([sku,rest]);
    ownedTotal += own;
    return {sku,alt,want,own,offer,accepted,codes,priority:!!s.priorities[sku],stock:s.stock[sku],available:s.stock[alt]};
  });
  const eligible = choices.filter(item => item.codes.length);
  const counts = s.limited ? planEscolar(eligible.map(({sku,codes,priority}) => ({
    sku, cantidad:codes.length, precio:variantes[sku][2], prioridad:priority,
    precios:codes.map(code => variantes[code][2])
  })), limit ?? 0) : eligible.map(item => item.codes.length);
  const selected = new Map(eligible.map((item,i) => [item.sku,counts[i]]));
  const lines = choices.map(({codes,...item}) => {
    const count = selected.get(item.sku) || 0;
    const today = codes.slice(0,count);
    const later = codes.slice(count);
    for (const code of new Set(codes)) {
      const taken = today.filter(c => c===code).length;
      const left = later.filter(c => c===code).length;
      if (taken) bag.push([code,taken]);
      if (left) deferred.push([code,left]);
    }
    const cost = today.reduce((sum,code) => sum + variantes[code][2], 0);
    amount += cost;
    units += count;
    return {...item,count,cost,extra:today.filter(c => c===item.alt).length,later:later.length};
  });
  const pending = [...deferred,...unavailable];
  const missing = pending.reduce((sum,[,n]) => sum+n,0);
  return {bag,pending,deferred,unavailable,lines,amount,units,missing,ownedTotal,grade:s.grade,limit,limited:s.limited};
}
function change(action, sku, id) {
  const q = state.sale || quote(state);
  const item = q.lines.find(l=>l.sku===sku);
  const editing = state.step==='quote';
  if(editing && item) {
    if(action==='priority' && state.limited && item.count+item.later) state.priorities[sku] = !item.priority;
    if(action==='swap' && item.offer) state.accepted[sku] = !state.accepted[sku];
    if(action==='plus'||action==='minus') {
      const n = item.own + (action==='plus'?1:-1);
      if(n<0 || n>item.want) return;
      state.owned[sku] = n;
      delete state.accepted[sku];
      if(n===item.want) delete state.priorities[sku];
    }
  } else if(editing && action==='open' && q.amount && (!q.limited || q.limit!==null)) {
    state.sale = {...q,id:'LS-'+String(state.history.length+41).padStart(3,'0')};
    state.step='waiting';
  } else if(id && state.sale?.id===id) {
    if(state.step==='waiting' && action==='cancel') {
      delete state.sale;
      state.step='quote';
    } else if(state.step==='waiting' && action==='confirm') {
      state.step='ready';
    } else if(state.step==='ready' && action==='release') {
      const sale = state.sale;
      if(state.history.some(h=>h.id===id)) return;
      const next = {...state.stock};
      for(const [code,n] of sale.bag) {
        if(next[code]<n) return;
        next[code]-=n;
      }
      state.stock = next;
      state.history.push(sale);
      state.step='delivered';
    } else if(state.step==='delivered' && action==='again') {
      Object.assign(state,newList(state.grade));
      delete state.sale;
    } else return;
  } else return;
  render();
}
const pair = (a,b) => '<div class="pair"><span>'+a+'</span><b>'+b+'</b></div>';
const pendingList = list => list.map(([sku,n])=>'<p>'+n+' × '+product(sku)+' ('+sku+')</p>').join('');
function pending(q) {
  if (!q.missing) return '<div class="todo complete">Lista completa ✓</div>';
  const later = q.deferred.length ? '<div class="later"><b>Para después · por presupuesto</b>'+pendingList(q.deferred)+'</div>' : '';
  const missing = q.unavailable.length ? '<div class="missing"><b>'+(q.limited?'Agotados en la variante pedida':'Pendientes sin cobrar · '+q.missing)+'</b>'+pendingList(q.unavailable)+'</div>' : '';
  return '<div class="todo">'+later+missing+'</div>';
}
function balance(q) {
  if (!q.limited) return '';
  if (q.limit===null) return '<p class="budget-warning">Revisa el presupuesto para continuar.</p>';
  return '<div class="balance">'+pair('Te quedan',pesos(q.limit-q.amount))+
    '<progress aria-label="Presupuesto utilizado" max="'+(q.limit||1)+'" value="'+q.amount+'"></progress>'+
    '<small>'+pesos(q.amount)+' de '+pesos(q.limit)+' MXN</small></div>';
}
function line(l, locked, limited){
  const {sku,alt,want,own,offer,accepted,extra,cost,count,stock,available,priority,later}=l;
  const [name,desc,cents,,pic] = variantes[sku];
  const stepper = (a,label,text,limit) => '<button aria-label="'+label+' '+name+'" data-action="'+a+'" data-sku="'+sku+'" '+(locked||limit?'disabled':'')+'>'+text+'</button>';
  const star = limited && count+later ? '<button class="priority" aria-pressed="'+priority+'" aria-label="Prioridad para '+name+'" data-action="priority" data-sku="'+sku+'" '+(locked?'disabled':'')+'><span aria-hidden="true">'+(priority?'★':'☆')+'</span> Prioridad</button>' : '';
  const colors = limited && accepted ? '<small>Hoy en azul · '+(count-extra)+' &nbsp; En verde · '+extra+'</small>' : '';
  return '<article class="row" id="row-'+sku+'"><div class="name">'+icon(pic)+'<div><b>'+want+' × '+name+'</b><small>'+desc+' · '+pesos(cents)+'</small><small><code>'+sku+'</code> · '+(locked?'Existencias al cotizar':'En tienda')+' '+stock+'</small>'+star+'</div></div>'+
   '<div class="quantity">'+stepper('minus','Quitar de lo que ya tengo','−',!own)+'<span>'+own+'</span>'+stepper('plus','Ya tengo otro','+',own===want)+'</div>'+
   '<div class="price">'+pesos(cost)+'<small>'+count+' '+(count===1?'pieza':'piezas')+'</small>'+(later?'<small class="held">'+later+' después</small>':'')+'</div>'+
   (offer ? '<label class="swap"><input type="checkbox" data-action="swap" data-sku="'+sku+'" '+(accepted?'checked ':'')+(locked?'disabled':'')+'><span><b>'+(accepted?'Cambio aceptado':locked?'Cambio omitido':'Acepto el cambio')+' · '+(limited?'hasta ':'')+offer+' en verde</b><small>'+alt+' · '+variantes[alt][1]+' · '+pesos(variantes[alt][2])+' c/u · '+available+' en tienda</small>'+colors+'</span></label>':'')+'</article>';
}
function render() {
  try { sessionStorage.setItem(key,JSON.stringify(state)) }
  catch { $('storage').hidden=false }
  const {step} = state;
  const q = state.sale || quote(state);
  const done = step==='delivered';
  $('grade').value = state.grade;
  $('grade').disabled = step!=='quote';
  $('history').textContent='Entregas ('+state.history.length+')';
  $('budget-on').checked = q.limited;
  $('budget-on').disabled = $('budget').disabled = step!=='quote';
  $('budget-panel').hidden = !q.limited;
  if ($('budget').value!==state.budget) $('budget').value = state.budget;
  $('budget-error').hidden = !q.limited || q.limit!==null;
  $('budget').setAttribute('aria-invalid', String(!$('budget-error').hidden));
  $('lines').innerHTML=q.lines.map(l=>line(l,step!=='quote',q.limited)).join('');
  const btn = (action,text,css='primary')=>'<button class="'+css+'" data-action="'+action+'" data-id="'+(q.id||'')+'" '+(!q.amount?'disabled':'')+'>'+text+'</button>';
  const stages={
    quote:['Tu cotización',btn('open','Simular compra en caja →'),'Los útiles no se cobran. Usamos un catálogo de ejemplo o un archivo de Shopify, sin conexión en vivo. El centavo del video pagó solo las etiquetas.'],
    waiting:['CoDi pendiente',btn('confirm','Simular confirmación CoDi')+btn('cancel','Cancelar y editar','second'),'Sin confirmar, la entrega está bloqueada.'],
    ready:['CoDi simulado ✓',btn('release','Entregar '+q.units+(q.units===1?' pieza':' piezas')),'Verifica el paquete antes de entregarlo.'],
    delivered:['Entrega registrada',btn('again','Nueva lista →'),'Los pendientes siguen en Entregas.']
  };
  const [title,action,help]=stages[step];
  const detail=done?'<div class="done"><b>Inventario actualizado</b>'+q.bag.map(([sku,n])=>'<p>'+sku+' · '+n+' entregados · quedan '+state.stock[sku]+'</p>').join('')+'</div>':'';
  $('ticket').innerHTML='<div class="stamp">'+(q.id?'CAJA FÍSICA / '+q.id:'LISTA / '+state.grade+'.º DE PRIMARIA')+'</div><h2>'+title+'</h2>'+
    pair('Ya tengo',q.ownedTotal)+pair(done?'Piezas entregadas':'Piezas para hoy',q.units)+balance(q)+(!q.limited?pending(q):'')+
    '<div class="gap"></div>'+pair('Total MXN','<span class="total">'+pesos(q.amount)+'</span>')+action+
    '<p class="help">'+(!q.amount?'Sin piezas para cobrar. ':help+' ')+'Simulación sin dinero real.</p>'+detail+(q.limited?pending(q):'');
  $('shortcut').textContent=q.limited && q.limit!==null ? 'Hoy '+pesos(q.amount)+' · Quedan '+pesos(q.limit-q.amount)+' ↓' : title+' · '+pesos(q.amount)+' ↓';
}
$('budget-on').onchange=()=>{
  if(state.step!=='quote') return;
  state.limited = $('budget-on').checked;
  render();
  if (state.limited) $('budget').select();
};
$('budget').oninput=()=>{
  if(state.step!=='quote' || !state.limited) return;
  state.budget = $('budget').value;
  render();
};
$('grade').innerHTML=Object.keys(grados).map(n=>'<option value="'+n+'">'+n+'.º de primaria</option>').join('');
$('grade').onchange=()=>{
  if(state.step!=='quote') return;
  Object.assign(state,newList($('grade').value));
  render();
};
document.addEventListener('click',event=>{
  const b = event.target.closest('[data-action]');
  if(!b) return;
  const {action,sku,id} = b.dataset;
  change(action,sku,id);
  if(sku) document.querySelector('[data-action="'+action+'"][data-sku="'+sku+'"]')?.focus({preventScroll:true});
  else if(action==='again') window.scrollTo(0,0);
  else $('ticket').focus({preventScroll:true});
});
$('history').onclick=()=>{
  $('records').innerHTML=state.history.slice().reverse().map(q=>'<article><b>'+q.id+' · '+q.grade+'.º · '+pesos(q.amount)+' MXN</b><p>Entrega simulada de '+q.units+' piezas</p>'+q.bag.map(([sku,n])=>'<small>'+n+' × '+product(sku)+' · '+sku+'</small>').join('')+pending(q)+'</article>').join('') || '<p>Aún no hay entregas en este turno.</p>';
  $('book').showModal();
};
$('close').onclick=()=>$('book').close();
$('reset').onclick=()=>{
  if(confirm('¿Reiniciar el inventario y borrar las entregas y pendientes de esta práctica?')){
    state=blank();render();window.scrollTo(0,0);
  }
};
$('verTienda').onclick=()=>{const d=$('shopify').querySelector('details');d.open=true;d.querySelector('summary').focus();d.scrollIntoView({block:'center'})};
$('caso100').onclick=()=>{
  $('guiaCaso').hidden=false;
  if(state.step!=='quote'){$('guiaCaso').textContent='Termina o cancela la operación en curso para probar el ejemplo.';return}
  if(window.idCatalogo||state.history.length){$('guiaCaso').textContent='El ejemplo usa el inventario inicial. Vuelve al catálogo de ejemplo y reinicia la práctica para verlo.';return}
  Object.assign(state,newList('3'),{limited:true,budget:'100',priorities:{'CU-R-A':true}});
  render();
  $('guiaCaso').textContent='Tercero de primaria · El presupuesto es de $100. Los cuadernos van primero. ¿Aceptas uno verde? Marca el cambio y compara cuánto te queda.';
  $('guiaCaso').scrollIntoView({block:'start'});
};
const memoriaLS='ls-etiquetas-ficha-v1';
let faseLS='inicio';
try{if(['espera','lista'].includes(sessionStorage.getItem(memoriaLS)))faseLS=sessionStorage.getItem(memoriaLS)}catch{}
function mostrarLS(){
  const enEspera=faseLS==='espera',hecho=faseLS==='lista';
  $('respEtiquetas').textContent=hecho?'Pago simulado correcto. 1 entrega de etiquetas. Puedes abrir la misma hoja de nuevo.':enEspera?'Esperando la confirmación simulada. La descarga sigue bloqueada.':'Comprueba cómo se habilita la descarga con el importe correcto.';
  const acciones=$('btnEtiquetas');
  acciones.replaceChildren();
  function accion(t,fn,css='primary'){
    const b=document.createElement('button');b.className=css;b.type='button';b.textContent=t;b.onclick=fn;acciones.append(b)
  }
  function pasar(a,b){if(faseLS!==a)return;faseLS=b;try{sessionStorage.setItem(memoriaLS,b)}catch{}mostrarLS()}
  if(hecho){
    const a=document.createElement('a');a.href='https://alexjarry97.github.io/lista-surtida/etiquetas.pdf';a.target='_blank';a.rel='noopener noreferrer';a.textContent='Abrir hoja de etiquetas ↗';a.className='primary';acciones.append(a);
    accion('Repetir el aviso de pago',()=>{$('respEtiquetas').textContent='Aviso repetido. Conservamos 1 entrega y el mismo PDF.'},'second');
  }else if(enEspera){
    accion('Simular confirmación de $0.01',()=>pasar('espera','lista'));
    accion('Probar importe distinto',()=>{$('respEtiquetas').textContent='Importe distinto. La hoja sigue bloqueada. 0 entregas.'},'second')
  }else accion('Simular solicitud por $0.01',()=>pasar('inicio','espera'));
}
$('verEtiquetas').onclick=()=>{mostrarLS();$('etiquetas').showModal()};
$('cerrarEtiquetas').onclick=()=>$('etiquetas').close();
new IntersectionObserver(([entry])=>{$('shortcut').hidden=entry.isIntersecting}).observe($('ticket'));
render();
