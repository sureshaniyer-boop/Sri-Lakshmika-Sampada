/* Product-specific model previews; never substitute another product's photo. */
(()=>{
'use strict';
const tones=[['M01','Fair','#e7b991'],['M02','Dusky','#ad7957'],['M03','Dark','#694330']];
const views=[['front','Front view'],['back','Back view']];
const style=document.createElement('style');
style.textContent='.sls-preview{padding:16px 0;display:grid;gap:10px;color:#4d1428}.sls-preview fieldset{border:0;padding:0;margin:0;min-width:0}.sls-preview legend{font-size:12px;font-weight:700;margin-bottom:8px}.sls-options{display:flex;flex-wrap:wrap;gap:7px}.sls-options button{display:inline-flex;align-items:center;gap:6px;border:1px solid #d9c6b8;background:#fffaf5;color:#4d1428;border-radius:6px;padding:8px 11px;font:inherit;font-size:13px;cursor:pointer}.sls-options button[aria-pressed=true]{background:#4d1428;color:white;border-color:#4d1428}.sls-swatch{width:17px;height:17px;border-radius:50%;border:1px solid #bda491}.sls-preview-status{font-size:12px;line-height:1.5;margin:0}.sls-model-photo{object-fit:contain!important;background:#f5eee8}';
document.head.append(style);
let currentId='';
document.addEventListener('click',e=>{const b=e.target.closest('[data-view]');if(b)currentId=b.dataset.view;},true);
function enhance(){
 const body=document.getElementById('modalBody');
 if(!body||body.querySelector('.sls-preview'))return;
 const info=body.querySelector('.modal-info'),photo=body.querySelector('.modal-grid > img');
 if(!info||!photo)return;
 const id=currentId||((info.querySelector('.eyebrow')?.textContent||'').split('·')[0].trim());
 if(!/^[a-z0-9-]+$/i.test(id))return;
 const p=window.SHOP?.products?.find(x=>x.id===id);
 const original=photo.getAttribute('src'),originalAlt=photo.alt;
 let tone=p?.defaultModel||'M01',view='front',request=0;
 const panel=document.createElement('section');panel.className='sls-preview';panel.setAttribute('aria-label','Model preview');
 function group(label,options,choose){
  const f=document.createElement('fieldset'),l=document.createElement('legend'),row=document.createElement('div');l.textContent=label;row.className='sls-options';f.append(l,row);
  options.forEach(([value,name,color])=>{const b=document.createElement('button');b.type='button';b.dataset.value=value;b.setAttribute('aria-pressed','false');if(color){const s=document.createElement('span');s.className='sls-swatch';s.style.backgroundColor=color;s.setAttribute('aria-hidden','true');b.append(s)}b.append(document.createTextNode(name));b.addEventListener('click',()=>{choose(value);render()});row.append(b)});panel.append(f);return row;
 }
 const toneRow=group('Choose model skin tone',tones,v=>tone=v),viewRow=group('Choose blouse view',views,v=>view=v);
 const status=document.createElement('p');status.className='sls-preview-status';status.setAttribute('role','status');panel.append(status);
 const dl=info.querySelector('dl');info.insertBefore(panel,dl||info.querySelector('button')||null);
 if(p?.stock){const fields=info.querySelectorAll('dt');for(const field of fields){if(/^(stock|availability)$/i.test(field.textContent.trim())&&field.nextElementSibling?.tagName==='DD'){field.nextElementSibling.textContent=p.stock;field.nextElementSibling.style.color='#237544';}}const description=info.querySelector('h2 + p');if(description)description.textContent='Styled model preview of the Aari blouse material. Enquire to confirm fabric details, stitching and delivery.';}
 function render(){
  const token=++request;
  toneRow.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.value===tone)));
  viewRow.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.value===view)));
  const name=tones.find(t=>t[0]===tone)[1],label=name+' model · '+view+' view';
  photo.src=original;photo.alt=originalAlt;photo.classList.remove('sls-model-photo');if(p?.defaultModel)photo.style.visibility='hidden';
  status.textContent='Loading '+label+'…';
  const path=p?.modelImages?.[tone]?.[view]||'images/products/'+id+'/'+tone+'-'+view+'.webp';
  const probe=new Image();
  probe.onload=()=>{if(token!==request)return;photo.style.visibility='visible';photo.src=path;photo.alt=(p?.name||id)+' — '+label;photo.classList.add('sls-model-photo');status.textContent=label+' · Styled model preview';};
  probe.onerror=()=>{if(token!==request)return;status.textContent=label+' not available yet.'+(p?.defaultModel?' Choose another model or view.':' Showing the catalogue illustration instead.');};
  probe.src=path;
 }
 render();
}
function init(){const body=document.getElementById('modalBody');if(body){new MutationObserver(enhance).observe(body,{childList:true});enhance()}}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();