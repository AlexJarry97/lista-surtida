'use strict';
(()=>{
  const el=document.getElementById('shopify');
  if(!el)return;
  const skus=Object.keys(variantes);
  const key='ls-sucursal-1';
  const valid=(data)=>data && typeof data==='object' && Object.keys(data).length===skus.length && skus.every(k=>{
    const p=data[k];
    return p && Number.isSafeInteger(p.precio)&&p.precio>0&&p.precio<=2147483647&&Number.isSafeInteger(p.stock)&&p.stock>=0&&p.stock<=2147483647;
  });
  let data;
  try {data=JSON.parse(sessionStorage.getItem(key))}catch{}
  if(valid(data)){
    for(const k of skus){variantes[k][2]=data[k].precio;variantes[k][3]=data[k].stock}
    document.getElementById('origen').textContent='Copia local · Shopify';
    window.idCatalogo='-'+skus.map(k=>data[k].precio+'x'+data[k].stock).join('-');
  }
  function csv(s){
    const rows=[];let row=[],field='',quote=false,after=false;
    for(let i=0;i<=s.length;i++){
      const c=s[i]??'\n';
      if(quote){if(c==='"'){if(s[i+1]==='"'){i++;field+='"'}else{quote=false;after=true}}else field+=c;continue}
      if(c===','||c==='\r'||c==='\n'){
        row.push(field.trim());field='';after=false;
        if(c!==','){if(row.some(Boolean))rows.push(row);row=[]}
      }else if(after)throw Error();
      else if(c==='"'&&!field)quote=true;
      else field+=c;
    }
    if(quote||!rows.length)throw Error();
    const header=rows.shift().map(h=>h.toLowerCase());
    const indices=[['variant sku','sku'],['variant price','price','precio'],['variant inventory qty','inventory quantity','cantidad de inventario']].map(names=>{
      const i=header.map((n,i)=>names.includes(n)?i:-1).filter(i=>i>=0);
      if(i.length!==1)throw Error();return i[0]
    });
    const out=Object.create(null);
    for(const row of rows){
      const [k,t,n]=indices.map(i=>row[i]);
      if(!skus.includes(k))continue;
      if(out[k]||row.length!==header.length||!/^\d{1,8}(\.\d{1,2})?$/.test(t)||!/^\d{1,10}$/.test(n))throw Error();
      const [p,d='']=t.split('.');
      out[k]={precio:100*Number(p)+Number(d.padEnd(2,'0')),stock:Number(n)}
    }
    if(!valid(out))throw Error();
    return out
  }
  el.innerHTML='<details><summary>Catálogo de Shopify · '+(valid(data)?'8 variantes importadas':'Probar con mi archivo')+'</summary><p>Usa un CSV de productos en pesos de una sola sucursal, con los ocho SKU del ejemplo. También puedes leer el JSON del conector de inventario. Solo se guardan precios y existencias en esta pestaña. Ninguna compra se envía a Shopify.</p><a href="./demo-shopify.csv" download>Descargar CSV de ejemplo</a><p>Al cambiar de catálogo abres otro turno de práctica. Vuelve al catálogo anterior para recuperar sus entregas.</p><input type="file" aria-label="Importar catálogo" accept=".csv,.json"><button class="second" id="original">Usar datos de ejemplo</button><p role="status"></p></details>';
  function update(next){
    try{
      if(typeof state!=='undefined' && !['quote','delivered'].includes(state.step)){el.querySelector('[role=status]').textContent='Termina o cancela el pedido antes de cambiar el catálogo.';return}
      if(next)sessionStorage.setItem(key,JSON.stringify(next));else sessionStorage.removeItem(key);
      location.reload();
    }catch{el.querySelector('[role=status]').textContent='El navegador no permite guardar el catálogo.'}
  }
  el.querySelector('input').onchange=async e=>{
    const file=e.target.files[0];if(!file)return;
    try{
      if(file.size>1000000)throw Error();
      const s=(await file.text()).replace(/^\uFEFF/,'');
      const d=file.name.toLowerCase().endsWith('.json')?JSON.parse(s):csv(s);
      if(!valid(d))throw Error();
      update(Object.fromEntries(skus.map(k=>[k,{precio:d[k].precio,stock:d[k].stock}])))
    }catch{
      el.querySelector('[role=status]').textContent='Sin cambios. Revisa los ocho SKU sin duplicados, precio decimal, stock no negativo y tamaño de hasta 1 MB.';
      e.target.value='';
    }
  };
  el.querySelector('#original').onclick=()=>update(null);
})();
