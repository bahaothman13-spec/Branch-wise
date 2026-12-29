'use strict';
(async()=>{const {ui,uiOption,api,$,safe,option,init,list,error,language}=BW;try{const me=await init(),owner=me.role==='Owner';let products=[],categories=[],balances=[];const add=$('bw-add-product');add.disabled=true;add.hidden=!owner;const form=$('productForm'),modal=$('productModal');const picker=$('productImage'),drop=$('photoDrop'),preview=$('photoPreview'),remove=$('removeImage'),msg=$('photoMessage');
let selected=null,hasPhoto=false,removePhoto=false,revision=0,saving=false,checking=false;
const submit=form.querySelector('[type=submit]');
function message(en,ar){
  msg.hidden=!en;
  BWUI.mark(msg,en||'',ar||'');
}
function resetPhoto(p){
  revision++;
  checking=false;
  submit.disabled=saving;
  picker.value='';
  selected=null;
  hasPhoto=Boolean(p?.image_url);
  removePhoto=false;
  remove.hidden=!hasPhoto;
  message();
  BW.productImage(preview,p||{});
}
function choose(files){
  if(saving||!files?.length)return;
  const file=files[0],token=++revision;
  picker.value='';
  checking=false;
  submit.disabled=false;
  if(files.length!==1||!['image/jpeg','image/png','image/webp'].includes(file.type)||!file.size){
    message('Choose one JPG, PNG or WebP image.','اختر صورة واحدة بصيغة JPG أو PNG أو WebP.');return;
  }
  if(file.size>5*1024*1024){
    message('Product image exceeds 5 MB.','حجم الصورة يتجاوز ٥ ميغابايت.');return;
  }
  checking=true;submit.disabled=true;
  const reader=new FileReader();
  function fail(){
    if(token!==revision)return;
    message('Choose a valid image up to 25 megapixels.','اختر صورة صالحة بدقة لا تزيد عن ٢٥ ميغابكسل.');
    checking=false;submit.disabled=false;
  }
  reader.onerror=fail;
  reader.onload=()=>{
    if(token!==revision)return;
    const img=new Image();img.alt='';img.onerror=fail;
    img.onload=()=>{
      if(token!==revision)return;
      if(img.naturalWidth*img.naturalHeight>25000000)return fail();
      preview.replaceChildren(img);
      selected=file;removePhoto=false;remove.hidden=false;
      checking=false;submit.disabled=false;message();
    };
    img.src=reader.result;
  };
  reader.readAsDataURL(file);
}
picker.onchange=()=>choose(Array.from(picker.files));
remove.onclick=()=>{
  if(saving)return;
  revision++;checking=false;submit.disabled=false;
  selected=null;removePhoto=hasPhoto;remove.hidden=true;picker.value='';
  BW.productImage(preview,{});message();
};
for(const type of ['dragenter','dragover','dragleave','drop']){
  drop.addEventListener(type,e=>{
    e.preventDefault();
    drop.classList.toggle('dragging',type==='dragenter'||type==='dragover');
    if(type==='drop')choose(e.dataTransfer.files);
  });
}
modal.addEventListener('hide.bs.modal',event=>{if(saving)event.preventDefault();});
modal.addEventListener('hidden.bs.modal',()=>resetPhoto());
function productBody(payload){
  if(!selected&&!removePhoto)return payload;
  const body=new FormData();
  body.append('product',JSON.stringify(payload));
  if(selected)body.append('image',selected);
  else body.append('remove_image','1');
  return body;
}


const feedback=$('products-feedback');const say=(text,bad=false)=>{feedback.className='alert '+(bad?'alert-danger':'alert-success');feedback.textContent=text;};const catName=id=>categories.find(c=>c.category_id===id)?.name??`#${id}`;function draw(){const q=$('searchInput').value.trim().toLowerCase(),cat=$('categoryFilter').value,status=$('statusFilter').value;const shown=products.filter(p=>(cat==='all'||String(p.category_id)===cat)&&(status==='all'||p.is_active===(status==='Active'))&&`${p.name} ${p.product_code}`.toLowerCase().includes(q));$('totalProducts').textContent=products.length;$('activeProducts').textContent=products.filter(p=>p.is_active).length;$('inactiveProducts').textContent=products.filter(p=>!p.is_active).length;$('emptyMessage').classList.toggle('d-none',shown.length>0);const body=$('productsTableBody');body.replaceChildren();for(const p of shown){const tr=safe('tr');let qty=p.is_active?balances.filter(v=>v.product_id===p.product_id).reduce((n,v)=>n+Number(v.available_qty),0):'—';for(const x of [p.name,p.product_code,catName(p.category_id),p.selling_price+' JOD',qty,BWUI.label(p.is_active?'Active':'Inactive')])tr.append(safe('td',x));const cell=safe('div',undefined,'bw-product-cell'),photo=safe('div',undefined,'bw-photo-tile');
  BW.productImage(photo,p);cell.append(photo,safe('span',p.name));tr.firstChild.replaceChildren(cell);
  tr.lastElementChild.replaceChildren(BWUI.badge(p.is_active?'Active':'Inactive'));const actions=safe('td');const link=ui('a','Variants','المتغيرات','btn btn-sm btn-outline-secondary');link.href='/pages/product-variants.html?product_id='+encodeURIComponent(p.product_id);const details=ui('a','Details','التفاصيل','btn btn-sm btn-outline-secondary');details.href='/pages/product-details.html?product_id='+encodeURIComponent(p.product_id);actions.append(details,link);if(owner){const edit=ui('button','Edit','تعديل','btn btn-sm btn-outline-primary'),status=ui('button',p.is_active?'Disable':'Enable',p.is_active?'تعطيل':'تفعيل','btn btn-sm btn-outline-secondary');edit.onclick=()=>openForm(p);status.onclick=async()=>{if(!confirm(BWUI.tr('Confirm product status change?','تأكيد تغيير حالة المنتج؟')))return;status.disabled=true;try{await api.patch(`/products/${p.product_id}/status`,{is_active:!p.is_active});await load();}catch(e){say(e.message,true);status.disabled=false;}};actions.append(edit,status);}tr.append(actions);body.append(tr);}}async function load(){const cat=$('categoryFilter').value;[products,categories,balances]=await Promise.all([list('/products'),list('/categories'),api.get('/dashboard').then(r=>r.data.inventory)]);$('categoryFilter').replaceChildren();uiOption($('categoryFilter'),'all','All categories','كل التصنيفات');for(const c of categories)option($('categoryFilter'),c.category_id,c.name);if([...$('categoryFilter').options].some(o=>o.value===cat))$('categoryFilter').value=cat;draw();}function openForm(p){form.reset();resetPhoto(p);$('productId').value=p?.product_id??'';BWUI.mark($('modalTitle'),p?'Edit product':'Add product',p?'تعديل المنتج':'إضافة منتج');$('productName').value=p?.name??'';$('productSKU').value=p?.product_code??'';$('productPrice').value=p?.selling_price??'';$('productQuantity').value=p?.cost_price??'0';const select=$('productCategory');select.replaceChildren();uiOption(select,'','Select category','اختر التصنيف');for(const c of categories.filter(c=>c.is_active||c.category_id===p?.category_id))option(select,c.category_id,c.name);if(p)select.value=p.category_id;bootstrap.Modal.getOrCreateInstance(modal).show();}add.onclick=()=>openForm();for(const id of ['searchInput','categoryFilter','statusFilter'])$(id).addEventListener(id==='searchInput'?'input':'change',draw);form.onsubmit=async e=>{e.preventDefault();if(!owner||!form.reportValidity())return;const button=form.querySelector('[type=submit]');if(button.disabled||checking||saving)return;saving=true;button.disabled=picker.disabled=remove.disabled=true;message();try{const id=$('productId').value,payload={name:$('productName').value.trim(),product_code:$('productSKU').value.trim(),category_id:Number($('productCategory').value),selling_price:$('productPrice').value,cost_price:$('productQuantity').value};const body=productBody(payload);
if(id)await api.patch(`/products/${id}`,body);else await api.post('/products',body);
saving=false;bootstrap.Modal.getInstance(modal)?.hide();say(BWUI.tr('Product saved. Update quantity from Inventory.','تم حفظ المنتج. تحديث الكمية من المخزون.'));await load();}catch(e){msg.hidden=false;BWUI.localized(msg,e.message);say(e.message,true);error(e);}finally{saving=false;button.disabled=picker.disabled=remove.disabled=false;}};language($('languageButton'),draw);await load();add.disabled=!owner;}catch(e){error(e);}})();

