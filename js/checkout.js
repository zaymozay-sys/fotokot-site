/* Final checkout for the existing cart. No customer data is persisted in the browser. */
(()=>{
  const section=$('siteCheckout'),form=$('checkoutForm'),fields=$('checkoutFields'),status=$('checkoutStatus'),progress=$('checkoutProgress'),send=$('checkoutSend'),dialog=$('cartDialog');
  if(!section||!form)return;
  const live=document.documentElement.dataset.siteMode==='live';
  let ready=false,version='',busy=false,attempt=null,received=false;
  const tell=t=>{status.textContent=t};
  const updateAddress=()=>{
    const method=$('checkoutReceive').value;
    const show=method!=='Самовывоз в Липецке'&&method!=='Уточним позже';
    $('checkoutAddressRow').hidden=!show;$('checkoutAddress').disabled=!show;
  };
  const refresh=()=>{
    section.hidden=!cart.length;
    fields.disabled=!live||!ready||busy;
    if(!cart.length)return;
    const chosen=cart.map(x=>x.receive).filter(x=>x&&x!=='Уточним позже');
    if(!$('checkoutReceive').dataset.changed&&chosen.length&&chosen.every(x=>x===chosen[0]))$('checkoutReceive').value=chosen[0];
    updateAddress();
    const list=cart.flatMap(x=>x.attachments||[]);
    $('checkoutFiles').textContent=list.length?'В заказе '+list.length+' фото · '+attachmentSize(attachmentBytes(list))+' · оригиналы без сжатия.':'Фотографии можно приложить к каждой позиции или отправить позднее в переписке.';
    send.disabled=!ready||busy||!$('checkoutAccepted').checked;
  };
  $('checkoutReceive').addEventListener('change',()=>{$('checkoutReceive').dataset.changed='1';updateAddress()});
  $('checkoutAccepted').addEventListener('change',refresh);
  document.addEventListener('fotokot:cart-change',()=>{if(!busy){attempt=null;received=false;refresh()}});
  form.addEventListener('input',()=>{if(!busy)attempt=null});
  dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
  const checkAPI=async()=>{
    if(!live){tell('Демонстрационная версия: заявка не отправляется.');refresh();return}
    try{
      const r=await fetch('/api/orders/status',{cache:'no-store',credentials:'same-origin',signal:AbortSignal.timeout(5000)});
      if(!r.ok)throw Error();
      const j=await r.json();
      if(j.enabled!==true||typeof j.offer_version!=='string'||!j.offer_version)throw Error();
      ready=true;version=j.offer_version;tell('');
    }catch{ready=false;tell('Отправка через сайт пока недоступна. Заказ можно оформить через ВКонтакте.')}
    refresh();
  };
  const lock=()=>{
    const nodes=[...dialog.querySelectorAll('button,input,select,textarea,fieldset')];
    const prior=nodes.map(n=>[n,n.disabled]);nodes.forEach(n=>n.disabled=true);
    const links=[...dialog.querySelectorAll('a[href]')];
    const block=e=>{e.preventDefault();e.stopImmediatePropagation()};
    links.forEach(n=>n.addEventListener('click',block,true));
    return ()=>{prior.forEach(([n,disabled])=>n.disabled=disabled);links.forEach(n=>n.removeEventListener('click',block,true))};
  };
  dialog.addEventListener('click',e=>{if(busy&&e.target===dialog){e.stopImmediatePropagation();e.preventDefault()}},true);
  form.addEventListener('submit',async e=>{
    e.preventDefault();
    if(!live||!ready||fields.disabled||busy||received||!cart.length||!$('checkoutAccepted').checked||!form.reportValidity())return;
    const totalFiles=cart.flatMap(x=>x.attachments||[]);
    if(attachmentBytes(totalFiles)>uploadMaxTotal||totalFiles.some(f=>f.size>uploadMaxFile)){tell('Превышен допустимый объём фотографий.');return}
    const phone=$('checkoutPhone');
    if(!phone.value.trim()){
      phone.value='';
      phone.reportValidity();
      return;
    }
    const data=new FormData(form);data.set('offer_accepted','true');data.set('offer_version',version);
    if(!attempt)attempt=crypto.randomUUID();data.set('request_id',attempt);
    busy=true;
    const unlock=lock();
    const finish=()=>{busy=false;unlock();progress.hidden=true;refresh()};
    const fail=message=>{finish();tell(message+' Заявка сохранена в открытой вкладке; можно повторить отправку.')};
    tell(totalFiles.length?'Подготавливаем оригиналы…':'Отправляем заявку…');
    const positions=[];
    for(const [i,position] of cart.entries()){
      const {attachments=[],...item}=position;
      for(const [j,file] of attachments.entries()){
        try{
          // Read the original before handing it to the browser's upload transport.
          const bytes=await file.arrayBuffer();
          if(bytes.byteLength!==file.size)throw new Error('File size changed');
          data.append('photo_'+i+'_'+j,new Blob([bytes],{type:file.type}),file.name);
        }catch{
          finish();
          tell('Не удалось прочитать фото «'+file.name+'». Откройте позицию в корзине и прикрепите этот файл заново.');
          return;
        }
      }
      positions.push({...item,fileCount:attachments.length});
    }
    data.set('positions',JSON.stringify(positions));
    progress.hidden=false;progress.value=0;tell(totalFiles.length?'Отправляем оригиналы…':'Отправляем заявку…');
    const req=new XMLHttpRequest();req.open('POST','/api/orders');req.timeout=600000;
    req.upload.addEventListener('progress',ev=>{if(ev.lengthComputable){progress.value=Math.round(100*ev.loaded/ev.total);if(progress.value===100)tell('Проверяем и сохраняем заявку…')}});
    req.onload=()=>{
      let response;try{response=JSON.parse(req.responseText)}catch{}
      if(req.status>=200&&req.status<300&&Number.isSafeInteger(response?.order_number)&&response.order_number>0){
        received=true;finish();cart=[];lastRemoved=null;editing=-1;clearUpload();form.reset();delete $('checkoutReceive').dataset.changed;attempt=null;renderCart();
        close(dialog);
        open($('orderAcceptedDialog'));
      }else if(req.status===409){fail('Условия оферты обновились. Обновите подтверждение перед отправкой.');$('checkoutAccepted').checked=false;attempt=null;checkAPI()}
      else if(req.status===413){fail('Фотографии превышают допустимый объём.')}
      else if(req.status===429){fail('Слишком много запросов. Попробуйте немного позже.')}
      else if(req.status===507){fail('На сервере временно недостаточно места.')}
      else{fail('Не удалось подтвердить приём заявки.')}
    };
    req.onerror=()=>fail('Ошибка соединения.');req.ontimeout=()=>fail('Время отправки истекло.');req.onabort=()=>fail('Отправка прервана.');
    try{req.send(data)}catch{fail('Ошибка отправки.')}
  });
  refresh();checkAPI();
})();
