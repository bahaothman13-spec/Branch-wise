'use strict';
// Shared module renderer; all operations use the authenticated API.
(() => {
 const api=window.BranchWiseAPI, $=id=>document.getElementById(id), all=['Owner','Branch Manager','Employee'], managers=all.slice(0,2), owner=['Owner'], employee=['Employee'];
 let me, current, generation=0;
 const lookups=new Map();
 const detailView=Boolean(document.body.dataset.view);
 if(detailView){
  Object.assign(BWUI.dictionary,{
   "Product details": "تفاصيل المنتج",
   "Inventory movements": "حركات المخزون",
   "My role and access": "دوري وصلاحياتي",
   "Lookup tools": "أدوات البحث",
   "Stock operations": "عمليات المخزون",
   "Available actions": "الإجراءات المتاحة",
   "Selected product": "المنتج المحدد",
   "View results": "عرض النتائج",
   "No data available.": "لا توجد بيانات متاحة.",
   "No records found.": "لا توجد سجلات.",
   "Product": "المنتج",
   "Variant": "المتغير",
   "Branch": "الفرع",
   "Category": "التصنيف",
   "User": "المستخدم",
   "Account status": "حالة الحساب",
   "Available units": "الوحدات المتاحة",
   "Stock units": "وحدات المخزون",
   "Selling price (JOD)": "سعر البيع (د.أ)",
   "Cost price (JOD)": "سعر التكلفة (د.أ)",
   "Created": "تاريخ الإنشاء",
   "Updated": "تاريخ التحديث",
   "Start Date": "تاريخ البداية",
   "End Date": "تاريخ النهاية",
   "Day": "اليوم",
   "Currency": "العملة",
   "Sales Basis": "أساس احتساب المبيعات",
   "Completed sales; gross before returns; returns reported separately": "إجمالي المبيعات المكتملة قبل خصم المرتجعات، وتُعرض المرتجعات بشكل منفصل",
   "Returned Units": "الوحدات المرتجعة",
   "Available Units": "الوحدات المتاحة",
   "Minimum Stock": "الحد الأدنى للمخزون",
   "Minimum Stock Level": "الحد الأدنى للمخزون",
   "Inspection Qty": "الكمية قيد الفحص",
   "Damaged Qty": "الكمية التالفة",
   "In Transit Qty": "الكمية قيد النقل",
   "Total Available Qty": "إجمالي الكمية المتاحة",
   "Branch Stock": "مخزون الفروع",
   "Recent Movements": "آخر حركات المخزون",
   "Movement Type": "نوع الحركة",
   "Signed Quantity": "التغير في الكمية",
   "Occurred At": "وقت الحركة",
   "Responsible User": "المستخدم المسؤول",
   "Is Default": "افتراضي",
   "Code": "الرمز",
   "Description": "الوصف",
   "Variant Code": "رمز المتغير",
   "Variant Count": "عدد المتغيرات",
   "Default Variant Id": "معرّف المتغير الافتراضي",
   "Movement Id": "معرّف الحركة",
   "Quantity Delta": "التغير في الكمية",
   "Source Type": "نوع المصدر",
   "Source Id": "معرّف المصدر",
   "Yes": "نعم",
   "No": "لا",
   "ok": "متوفر",
   "low": "مخزون منخفض",
   "out": "نفد المخزون",
   "IN_STOCK": "متوفر",
   "LOW_STOCK": "مخزون منخفض",
   "OUT_OF_STOCK": "نفد المخزون",
   "SALE": "بيع",
   "PURCHASE_RECEIPT": "استلام مشتريات",
   "SALE_CANCELLATION": "إلغاء بيع",
   "RETURN_RESTOCK": "إعادة مرتجع إلى المخزون",
   "TRANSFER_DISPATCH": "إرسال تحويل",
   "TRANSFER_RECEIPT": "استلام تحويل",
   "MANUAL_ADJUSTMENT": "تعديل يدوي",
   "INCREASE": "زيادة",
   "DECREASE": "نقصان",
   "JOD": "د.أ"
});
  BWUI.mark(document.querySelector('.bw-eyebrow'),'BRANCHWISE / WORKSPACE','BranchWise / مساحة العمل');
  for(const [id,ar] of [['sections','مساحات العمل'],['read','السجلات الحالية'],['actions','العمليات المتاحة']]){
   const node=$(id);
   node.dataset.enAria=node.getAttribute('aria-label');
   node.dataset.arAria=ar;
  }
  BWUI.refresh();
 }
 const selectedProduct=new URLSearchParams(location.search).get('product_id');
 async function allRows(path){let r=await api.get(path,{page:1,per_page:100});if(!Array.isArray(r.data))return [];const rows=[...r.data];for(let page=2;page<=Number(r.pagination?.total_pages||1);page++){r=await api.get(path,{page,per_page:100});rows.push(...r.data);}return rows;}
 function lookup(path){if(!lookups.has(path))lookups.set(path,allRows(path).catch(e=>{lookups.delete(path);throw e;}));return lookups.get(path);}
 async function choices(f){let rows, key, label; if(f.name.endsWith('branch_id')&&me.role==='Owner'){rows=await lookup('/branches');key='branch_id';label=r=>r.name;}else if(f.name==='product_id'){rows=await lookup('/products');key='product_id';label=r=>`${r.name} (${r.product_code})`;}else if(f.name==='category_id'){rows=await lookup('/categories');key='category_id';label=r=>r.name;}else if(['variant_id','product_variant_id'].includes(f.name)){const products=await lookup('/products');rows=(await Promise.all(products.map(async p=>(await lookup(`/products/${p.product_id}/variants`)).map(v=>({...v,display:`${p.name} — ${v.sku??v.code??v.variant_id}`}))))).flat();key='variant_id';label=r=>r.display;}else return [];return rows.filter(r=>r[key]!=null).map(r=>[r[key],label(r)]);}

 const n=(name,label=name,optional=false,min=1)=>({name,label,type:'number',optional,min});
 const t=(name,label=name,optional=false,type='text')=>({name,label,type,optional});
 const s=(name,label,options)=>({name,label,type:'select',options});
 const branch=(name='branch_id',label='Branch ID',optional=false)=>n(name,label,optional);
 const variant=()=>n('product_variant_id','Variant ID');
 const qty=(min=1)=>n('quantity','Quantity',false,min);
 const lines=(...fields)=>({name:'items',label:'Items',type:'lines',fields});
 const id=(name,label)=>({...n(name,label),path:true});
 const act=(title,method,path,fields,roles=all,extra={})=>({title,method,path,fields,roles,...extra});
 const money=(name,label,optional=false)=>({...t(name,label,optional),pattern:'[0-9]+(\\.[0-9]{1,3})?'});
 const productFields=[t('name','Product name'),t('product_code','Product code'),n('category_id','Category ID'),money('selling_price','Selling price JOD'),money('cost_price','Cost price JOD',true)];
 const variantFields=[t('sku','Variant SKU'),t('size','Size',true),t('color','Color',true),money('selling_price','Override selling price JOD',true),money('cost_price','Override cost price JOD',true)];
 const sections=[
 {key:'dashboard',title:'Dashboard',roles:all,reads:[['Dashboard','/dashboard']],actions:[act('Filter dashboard','GET','/dashboard',[branch('branch_id','Branch ID (optional)',true),t('start_date','From',true,'date'),t('end_date','To',true,'date')])]},
 {key:'users',title:'Users',roles:owner,reads:[['Staff','/users'],['Branches (IDs)','/branches']],actions:[act('Create staff','POST','/users',[t('name','Full name'),t('email','Email',false,'email'),s('role','Role',managers.slice(1).concat(employee)),branch(),t('initial_password','Initial password',false,'password')],owner),act('Change assignment','PATCH','/users/{user_id}',[id('user_id','User ID'),s('role','Role',['Branch Manager','Employee']),branch()],owner),act('Activate / deactivate','PATCH','/users/{user_id}/status',[id('user_id','User ID'),s('is_active','Active',[true,false])],owner)]},
 {key:'products',title:'Products & categories',roles:all,reads:[['Categories','/categories'],['Products','/products']],actions:[act('Add category','POST','/categories',[t('name','Name')],owner),act('Rename category','PATCH','/categories/{category_id}',[id('category_id','Category ID'),t('name','Name')],owner),act('Category status','PATCH','/categories/{category_id}/status',[id('category_id','Category ID'),s('is_active','Active',[true,false])],owner),act('Create product','POST','/products',productFields,owner),act('Edit product','PATCH','/products/{product_id}',[id('product_id','Product ID'),...productFields.map(f=>({...f,optional:true}))],owner),act('Product status','PATCH','/products/{product_id}/status',[id('product_id','Product ID'),s('is_active','Active',[true,false])],owner),act('List variants','GET','/products/{product_id}/variants',[id('product_id','Product ID')]),act('Search / page products','GET','/products',[t('q','Name or code',true),n('page','Page',true),n('per_page','Page size',true)]),act('Add variant','POST','/products/{product_id}/variants',[id('product_id','Product ID'),...variantFields],owner),act('Edit variant','PATCH','/products/{product_id}/variants/{variant_id}',[id('product_id','Product ID'),id('variant_id','Variant ID'),...variantFields.map(f=>({...f,optional:true}))],owner),act('Variant status','PATCH','/products/{product_id}/variants/{variant_id}/status',[id('product_id','Product ID'),id('variant_id','Variant ID'),s('is_active','Active',[true,false])],owner)]},
 {key:'inventory',title:'Inventory',roles:all,reads:[['Products','/products'],['Current inventory','/dashboard']],actions:[act('Product stock and recent movements','GET','/products/{product_id}/overview',[id('product_id','Product ID'),branch('branch_id','Branch ID (optional)',true)]),act('Manual adjustment','POST','/branches/{branch_id}/inventory/adjustments',[id('branch_id','Branch ID'),variant(),s('direction','Direction',['INCREASE','DECREASE']),qty(),t('reason','Reason')],managers,{idem:true})]},
 {key:'suppliers',title:'Suppliers',roles:managers,reads:[['Suppliers','/suppliers']],actions:[act('Add supplier','POST','/suppliers',[t('name','Name'),t('contact_person','Contact',true),t('email','Email',true,'email'),t('phone','Phone',true),t('address','Address',true),t('notes','Notes',true)],owner),act('Edit supplier','PATCH','/suppliers/{supplier_id}',[id('supplier_id','Supplier ID'),t('name','Name',true),t('contact_person','Contact',true),t('email','Email',true,'email'),t('phone','Phone',true),t('address','Address',true),t('notes','Notes',true)],owner),act('Supplier status','PATCH','/suppliers/{supplier_id}/status',[id('supplier_id','Supplier ID'),s('is_active','Active',[true,false])],owner)]},
 {key:'purchases',title:'Purchases & receiving',roles:managers,reads:[['Orders','/purchase-orders'],['Suppliers','/suppliers'],['Products / stock IDs','/dashboard']],actions:[act('Create purchase order','POST','/purchase-orders',[n('supplier_id','Supplier ID'),branch(),lines(n('variant_id','Variant ID'),qty(),money('purchase_cost','Unit cost JOD'))],managers),act('Order detail / line IDs','GET','/purchase-orders/{order_id}',[id('order_id','Order ID')],managers),act('Receive order','POST','/purchase-orders/{order_id}/receipts',[id('order_id','Order ID'),lines(n('purchase_order_line_id','Purchase order line ID'),n('received_quantity','Received quantity'))],managers,{key:true})]},
 {key:'sales',title:'Sales / POS',roles:all,reads:[['Sales','/sales'],['Sellable inventory','/dashboard']],actions:[act('Record sale','POST','/sales',[branch(),lines(n('product_id','Product ID'),variant(),qty())],all,{idem:true}),act('Sale detail','GET','/sales/{sale_id}',[id('sale_id','Sale ID')]),act('Request cancellation','POST','/sales/{sale_id}/cancellation-requests',[id('sale_id','Sale ID'),t('reason','Reason')],employee)]},
 {key:'cancellations',title:'Sale approvals',roles:all,reads:[['Cancellation requests','/sale-cancellation-requests']],actions:[act('Approve cancellation','POST','/sale-cancellation-requests/{request_id}/approve',[id('request_id','Request ID')],managers,{idem:true}),act('Reject cancellation','POST','/sale-cancellation-requests/{request_id}/reject',[id('request_id','Request ID'),t('reason','Reason')],managers)]},
 {key:'returns',title:'Returns & inspection',roles:all,reads:[['Returns','/returns']],actions:[act('Linked return','POST','/returns',[n('original_sale_id','Original sale ID'),t('reason','Reason'),lines(variant(),qty())],all,{idem:true}),act('Unlinked return','POST','/returns',[branch(),t('reason','Reason'),lines(variant(),qty())],all,{idem:true}),act('Verify unlinked return','POST','/returns/{return_id}/verify',[id('return_id','Return ID')],managers),act('Inspect return','POST','/returns/{return_id}/inspections',[id('return_id','Return ID'),lines(n('return_item_id','Return item ID'),qty(),s('condition','Condition',['RESALABLE','DAMAGED','UNDER_INSPECTION']))],managers,{idem:true})]},
 {key:'approvals',title:'Product approvals',roles:all,reads:[['Requests','/product-requests'],['Categories','/categories'],['Products','/products']],actions:[act('Request new product','POST','/product-requests',[t('reason','Reason'),...productFields],employee,{transform:b=>{const {reason,...payload}=b;return {change_type:'Add Product',reason,payload};}}),act('Request product edit','POST','/product-requests',[t('reason','Reason'),n('product_id','Product ID'),...productFields.map(f=>({...f,optional:true}))],employee,{transform:b=>{const {reason,product_id,...changes}=b;return {change_type:'Modify Product',reason,payload:{product_id,changes}};}}),act('Request new variant','POST','/product-requests',[t('reason','Reason'),n('product_id','Product ID'),...variantFields],employee,{transform:b=>{const {reason,...payload}=b;return {change_type:'Add Variant',reason,payload};}}),act('Request variant edit','POST','/product-requests',[t('reason','Reason'),n('product_id','Product ID'),n('variant_id','Variant ID'),...variantFields.map(f=>({...f,optional:true}))],employee,{transform:b=>{const {reason,product_id,variant_id,...changes}=b;return {change_type:'Modify Variant',reason,payload:{product_id,variant_id,changes}};}}),act('Manager review','PATCH','/product-requests/{request_id}/comment',[id('request_id','Request ID'),t('comment','Comment')],['Branch Manager']),act('Approve request','POST','/product-requests/{request_id}/approve',[id('request_id','Request ID')],owner),act('Reject request','POST','/product-requests/{request_id}/reject',[id('request_id','Request ID'),t('reason','Reason')],owner)]},
 {key:'transfers',title:'Stock transfers',roles:managers,reads:[['Transfers','/stock-transfers'],['Inventory IDs','/dashboard']],actions:[act('Request transfer','POST','/stock-transfers',[branch('source_branch_id','Source branch ID'),branch('destination_branch_id','Destination branch ID'),lines(variant(),qty())],managers,{idem:true}),act('Transfer detail','GET','/stock-transfers/{transfer_id}',[id('transfer_id','Transfer ID')],managers),act('Approve / dispatch','POST','/stock-transfers/{transfer_id}/approve',[id('transfer_id','Transfer ID')],managers,{idem:true}),act('Receive transfer (include zero quantities)','POST','/stock-transfers/{transfer_id}/receive',[id('transfer_id','Transfer ID'),lines(variant(),qty(0))],managers,{idem:true}),act('Cancel transfer','POST','/stock-transfers/{transfer_id}/cancel',[id('transfer_id','Transfer ID'),t('reason','Reason')],managers,{idem:true}),act('Reject transfer','POST','/stock-transfers/{transfer_id}/reject',[id('transfer_id','Transfer ID'),t('reason','Reason')],managers,{idem:true}),act('Resolve shortage','POST','/stock-transfers/{transfer_id}/reconcile',[id('transfer_id','Transfer ID'),variant(),qty(),s('resolution','Resolution',['RECEIVE','RETURN_SOURCE','DAMAGED','LOST']),t('reason','Reason')],owner,{idem:true})]},
 {key:'forecasts',title:'Forecasts & recommendations',roles:managers,reads:[['Forecast runs','/ai/forecasts'],['Recommendations','/ai/recommendations']],actions:[act('Generate forecast','POST','/ai/forecasts',[branch(),n('window_days','History days (7–90)'),n('forecast_days','Forecast days (1–90)')],managers),act('Forecast detail','GET','/ai/forecasts/{run_id}',[id('run_id','Run ID')],managers),act('Generate recommendations','POST','/ai/recommendations/generate',[n('forecast_run_id','Forecast run ID')],managers),act('Record decision','POST','/ai/recommendations/{rec_id}/decisions',[id('rec_id','Recommendation ID'),s('decision','Decision',['ACCEPTED','REJECTED','DEFERRED']),t('reason','Reason',true)],managers,{key:true})]},
 {key:'decisions',title:'AI decision log',roles:managers,reads:[['Decisions','/ai/decisions']],actions:[act('Measure outcome','POST','/ai/decisions/{decision_id}/measure',[id('decision_id','Decision ID')],managers)]},
 {key:'assistant',title:'AI business assistant',roles:managers,reads:[],actions:[act('Ask Gemini (optional service)','POST','/ai/assistant',[t('question','Business question',false,'textarea')],managers)]},
 {key:'reports',title:'Reports',roles:managers,reads:[['Summary','/reports/summary']],actions:[act('Detailed report','GET','/reports/details',[s('kind','Report type',['sales','inventory','branches']),branch('branch_id','Branch ID (optional)',true),t('start_date','From',true,'date'),t('end_date','To',true,'date')],managers),act('Export CSV','GET','/reports/export.csv',[s('kind','Report type',['sales','inventory','branches']),branch('branch_id','Branch ID (optional)',true),t('start_date','From',true,'date'),t('end_date','To',true,'date')],managers,{download:true})]},
 {key:'settings',title:'Account & settings',roles:all,reads:[['My profile','/users/me']],actions:[act('View business settings','GET','/business/settings',[],owner),act('Edit business settings','PATCH','/business/settings',[t('business_name','Business name'),t('email','Business email',false,'email')],owner),act('Edit my profile','PATCH','/users/me',[t('name','Full name'),t('email','Email',false,'email')]),act('Change password','PATCH','/users/me/password',[t('current_password','Current password',false,'password'),t('new_password','New password',false,'password'),t('confirm_password','Confirm new password',false,'password')],all,{logout:true})]}
 ];
 const viewInfo={
  'product-variants':['Catalog setup','Manage categories and variant SKUs. Changes are saved to your business catalog.','Categories and variants','Catalog actions'],
  'product-details':['Product overview','Select a product to inspect its stock and recent activity.','Product information','Lookup tools'],
  'inventory-movements':['Stock control','Review stock levels before recording any adjustment. Every adjustment needs a reason.','Inventory records','Stock operations'],
  'product-approval-requests':['Approval workflow','Employee requests are reviewed before any catalog change is applied.','Requests and catalog','Review and submit'],
  'sales-cancellation-approvals':['Sales review','Approval may restore eligible stock. Check the sale before confirming.','Cancellation queue','Approval actions'],
  'returns-inspection':['Returns desk','Only inspected resalable units are restored to sellable stock.','Return history','Receiving and inspection'],
  'stock-transfers':['Branch logistics','Track dispatch, receiving and reconciliation. Pending transfers do not move stock.','Transfer records','Transfer workflow'],
  'demand-forecasting':['Demand planning','Forecasts are estimates based on eligible sales history.','Historical forecasts','Forecast tools'],
  'replenishment-recommendations':['Replenishment','Recommendations are advisory and never automatically place purchase orders.','Recommendation results','Recommendation tools'],
  'ai-decision-log':['Decision tracking','Review decisions and measure outcomes only when actual results are available.','Recorded decisions','Outcome measurement'],
  'role-access':['Account permissions','View your role-based account details. Access is enforced by the backend.','Your account','Available actions']
 };
 const friendly={product_id:'Product',variant_id:'Variant',product_variant_id:'Variant',branch_id:'Branch',category_id:'Category',user_id:'User',request_id:'Request',return_id:'Return',transfer_id:'Transfer',supplier_id:'Supplier',rec_id:'Recommendation',run_id:'Forecast',decision_id:'Decision',is_active:'Account status',available_qty:'Available units',stock_qty:'Stock units',selling_price:'Selling price (JOD)',cost_price:'Cost price (JOD)',created_at:'Created',updated_at:'Updated',status:'Status',quantity:'Quantity',sku:'SKU',product_code:'Product code',name:'Name',email:'Email'};
 function heading(k){if(k==='is_active'&&document.body.dataset.view!=='role-access')return 'Status';
  const key=k.replaceAll('_',' ');
  const title=friendly[k]||key.replace(/\b\w/g,ch=>ch.toUpperCase());
  if(detailView && !Object.hasOwn(BWUI.dictionary,title) && Object.hasOwn(BWUI.dictionary,key)){
   BWUI.dictionary[title]=BWUI.dictionary[key];
  }
  return title;
 }
 function cellValue(v){if(v===null||v===undefined||v==='')return '—';if(v===true)return 'Yes';if(v===false)return 'No';if(typeof v==='object')return JSON.stringify(v);return String(v);}
 function presentValue(v,key){
  const translate=detailView && (typeof v==='boolean'||['role','status','stock_status','movement_type','source_type','direction','currency','sales_basis','request_type','recommendation_type','decision','return_type','condition','inspection_status','decision_type','type','request_status','change_type','data_quality_status','event','action'].includes(key));
  const span=translate?ui('span',cellValue(v)):el('span',cellValue(v));const val=String(v||'').toUpperCase();if(key==='status'&&['PENDING','APPROVED','REJECTED','COMPLETED','CANCELLED','IN_TRANSIT','RECEIVED','PARTIALLY_RECEIVED','ACCEPTED','DEFERRED','RESALABLE','DAMAGED','LOW','OUT'].includes(val)){span.className='bw-status';span.dataset.status=val;}return span;}
 function el(tag,text,cls){const a=document.createElement(tag);if(text!==undefined)a.textContent=text;if(cls)a.className=cls;return a;}
 function ui(tag,text,cls){return BWUI.localized(el(tag,text,cls),text);}
 function note(text,bad=false){BWUI.localized($('notice'),text);$('notice').dataset.error=String(bad)}
 function failure(e){if(e.status===401){location.replace('/index.html');return;}note(e.message||String(e),true);}
 function field(f){const label=el('label'), input=el(f.type==='select'?'select':f.type==='textarea'?'textarea':'input'); if(f.type==='select'){for(const option of f.options){const a=ui('option',String(option));a.value=String(option);input.append(a);}}else if(f.type!=='textarea'){input.type=f.type;}input.dataset.field=f.name;input.required=!f.optional; if(f.type==='number'){input.min=String(f.min??1);input.step='1'; if(f.name.includes('branch_id')&&me.branch_id)input.value=String(me.branch_id);}if(f.type==='number'){if(f.name==='product_id'&&selectedProduct&&/^\d+$/.test(selectedProduct))input.value=selectedProduct;const data=el('datalist');data.id='lookup-'+crypto.randomUUID();input.setAttribute('list',data.id);label.append(data);const populate=()=>{choices(f).then(rows=>{data.replaceChildren();for(const [value,name]of rows){const o=el('option');o.value=String(value);o.label=String(name);data.append(o);}}).catch(()=>{});};input.addEventListener('focus',populate); }if(f.pattern)input.pattern=f.pattern;if(f.type==='password')input.autocomplete='off';if(f.type==='textarea')input.maxLength=1000;label.append(ui('span',f.label),input);return {node:label,read:()=>{if(f.type==='number'){if(input.value==='')return undefined;const value=Number(input.value);if(!Number.isSafeInteger(value))throw new Error('ID or quantity outside safe range');return value;}if(f.type==='select'&&typeof f.options[0]==='boolean')return input.value==='true';return input.value===''&&f.optional?undefined:input.value;}};}
 function formField(f){if(f.type!=='lines')return field(f);const box=el('fieldset'), entries=[];box.append(ui('legend',f.label));const rows=el('div'), add=ui('button','Add line','secondary');add.type='button';box.append(rows,add);function addLine(){const line=el('fieldset'),parts=f.fields.map(field);parts.forEach(x=>line.append(x.node));const remove=ui('button','Remove line','secondary');remove.type='button';const entry={line,parts};remove.onclick=()=>{if(entries.length>1){entries.splice(entries.indexOf(entry),1);line.remove();}};line.append(remove);rows.append(line);entries.push(entry);}add.onclick=addLine;addLine();return {node:box,read:()=>entries.map(entry=>Object.fromEntries(entry.parts.map((p,i)=>[f.fields[i].name,p.read()]).filter(x=>x[1]!==undefined)))};}
 function actionFor(input,id){
    const btn=BWUI.mark(el('button',undefined,'secondary'),input.closest('details').querySelector('summary').dataset.en,input.closest('details').querySelector('summary').dataset.ar);
    btn.type='button';btn.onclick=()=>{input.value=id;input.closest('details').open=true;input.focus();};return btn;
 }
 function reviewCards(target,rows){
   const inputs=document.querySelectorAll('#actions input[data-field="request_id"]');
   for(const r of rows){
     const card=el('div',undefined,'bw-review');
     const title=el('h3');title.append(ui('span',r.change_type||'Request'),document.createTextNode(' #'+r.request_id),presentValue(r.status,'status'));card.append(title);
     if(r.reason)card.append(el('p',r.reason));
     const details=el('details');details.append(ui('summary','Details'));
     showData(details,r);card.append(details);
     if(String(r.status).toLowerCase()==='pending'){
       const actions=el('div',undefined,'bw-tools');
       for(const input of inputs)actions.append(actionFor(input,r.request_id));
       if(inputs.length)card.append(actions);
     }
     target.append(card);
   }
 }
 function showData(target,value){
  if(value===null||value===undefined){target.append(ui('p','No data available.','bw-empty'));return;}
  if(Array.isArray(value)){
   if(!value.length){target.append(ui('p','No records found.','bw-empty'));return;}
   if(value.every(r=>r&&typeof r==='object'&&!Array.isArray(r))){
    const keys=[...new Set(value.flatMap(Object.keys))].filter(k=>!['password_hash','secret','api_key','csrf_token'].includes(k));
    if(value.some(row=>row.predicted_demand_qty!=null)){
      const plot=el('div',undefined,'bw-predictions');
      plot.append(BWUI.mark(el('h3'),'Predicted demand','الطلب المتوقع'));
      const peak=Math.max(1,...value.map(r=>Number(r.predicted_demand_qty)||0));
      for(const r of value.filter(x=>x.predicted_demand_qty!=null).slice(0,12)){
        const line=el('label'),bar=el('meter');bar.max=peak;bar.value=Number(r.predicted_demand_qty);
        line.append(el('span',r.product_name||r.sku),bar,el('b',r.predicted_demand_qty));plot.append(line);
      }
      target.append(plot);
    }
    const wrapper=el('div',undefined,'scroll bw-table-scroll'),table=el('table');table.className='bw-data-table';
    const thead=el('thead'),head=el('tr');keys.forEach(k=>head.append(ui('th',heading(k))));thead.append(head);table.append(thead);
    const body=el('tbody');
    const view=document.body.dataset.view;
    const ids={'product-approval-requests':'request_id','sales-cancellation-approvals':'request_id','stock-transfers':'transfer_id','returns-inspection':'return_id','demand-forecasting':'run_id','replenishment-recommendations':'rec_id','ai-decision-log':'decision_id'};
    const fieldName=ids[view];
    const candidates=fieldName?[...document.querySelectorAll('#actions input[data-field="'+fieldName+'"]')]:[];
    const canSelect=candidates.length>0&&target===document.querySelector('#read>article')&&value.some(r=>r[fieldName]!=null||r.id!=null);
    if(canSelect)head.prepend(BWUI.mark(el('th'),'Actions','الإجراءات'));
    for(const row of value){const tr=el('tr');keys.forEach(k=>{const td=el('td');if(row[k] && typeof row[k]==='object'){
        const nested=el('details');nested.append(ui('summary','Details'));showData(nested,row[k]);td.append(nested);
      }else td.append(presentValue(row[k],k));tr.append(td);});if(canSelect){
       const controls=el('td'),id=row[fieldName]??row.id;
       if(id!=null){
        const select=BWUI.mark(el('button',undefined,'secondary'),'Select','اختيار');
        select.type='button';select.onclick=()=>{
          const dest=candidates.find(input=>input.closest('details').open)||candidates[0];
          dest.value=id;
          dest.closest('details').open=true;dest.focus();
          for(const line of body.rows)line.classList.toggle('bw-selected',line===tr);
        };controls.append(select);
       }
       tr.prepend(controls);
      }
      body.append(tr);}table.append(body);wrapper.append(table);
    if(target.parentElement?.id==='read' && value.length>3){
      const search=el('input');search.type='search';
      search.dataset.enPlaceholder='Search records';search.dataset.arPlaceholder='البحث في السجلات';
      search.placeholder=BWUI.label('Search records');search.className='record-search';
      search.oninput=()=>{for(const r of body.rows)r.hidden=!r.textContent.toLowerCase().includes(search.value.trim().toLowerCase());};
      target.append(search);
    }
    target.append(wrapper);return;
   }
   const list=el('ul',undefined,'bw-simple-list');for(const valueItem of value)list.append(el('li',cellValue(valueItem)));target.append(list);return;
  }
  if(typeof value==='object'){
   const primitives=Object.entries(value).filter(([k,v])=>(v===null||typeof v!=='object')&&!['password_hash','secret','api_key','csrf_token'].includes(k));
   if(primitives.length){const grid=el('div',undefined,'metrics bw-metrics');for(const [k,v] of primitives){const card=el('div',undefined,'metric');card.append(ui('span',heading(k)),presentValue(v,k));grid.append(card);}target.append(grid);}
   for(const [k,v] of Object.entries(value).filter(([,v])=>v!==null&&typeof v==='object')){target.append(ui('h3',heading(k)));showData(target,v);}return;
  }
  target.append(el('p',cellValue(value)));
 }
 function makeAction(a){const card=el('article');card.className='bw-action-card';const disclosure=el('details');disclosure.className='bw-action-details';const summary=ui('summary',a.title);
 if(['returns-inspection','stock-transfers'].includes(document.body.dataset.view)){
    const index=current.actions.filter(x=>x.roles.includes(me.role)).indexOf(a)+1;
    summary.dataset.step=String(index);
 }disclosure.append(summary);const form=el('form'),parts=a.fields.map(formField);form.method='post';parts.forEach(p=>form.append(p.node));const button=ui('button',a.method==='GET'?'View results':a.title);button.type='submit';form.append(button);const result=el('div');disclosure.append(form,result);card.append(disclosure);let lastSignature='',lastKey='';form.onsubmit=async e=>{e.preventDefault();button.disabled=true;result.replaceChildren();try{let route=a.path,body={};for(let i=0;i<a.fields.length;i++){const f=a.fields[i],v=parts[i].read();if(v===undefined)continue;if(f.path)route=route.replace(`{${f.name}}`,encodeURIComponent(v));else body[f.name]=v;}if(a.transform)body=a.transform(body);const headers={};if(a.idem||a.key){const signature=JSON.stringify([route,body]);if(lastSignature!==signature){lastSignature=signature;lastKey=crypto.randomUUID();}if(a.idem)headers['Idempotency-Key']=lastKey;if(a.key)body.request_key=lastKey;}if(a.method!=='GET'&&!confirm(BWUI.label(a.title)+BWUI.tr(' — submit this operation to MySQL?',' — تأكيد إرسال العملية إلى MySQL؟')))return;if(a.download){const csv=await api.get(route,body);const link=el('a');link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));link.download='branchwise-report.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);note('Report downloaded.');return;}const response=await api.request(a.method,route,a.method==='GET'?{params:body}:{body,headers});showData(result,response.data??response);note(a.method==='GET'?'Data loaded.':'Server confirmed the request.');lastSignature='';lastKey='';if(a.logout){location.assign('/index.html');return;}if(a.method!=='GET'){lookups.clear();form.reset();await loadRead(current);}}catch(error){failure(error);}finally{button.disabled=false;}};return card;}
 async function inventory(host,seq){
  host.append(ui('p','Loading…'));
  try{
    const [response,branches]=await Promise.all([api.get('/dashboard'),me.role==='Owner'?api.branches.list():Promise.resolve({data:[]})]);
    if(seq!==generation)return;
    const rows=response.data.inventory;
    const branchNames=new Map(branches.data.map(b=>[String(b.branch_id??b.id),b.name]));
    const name=id=>branchNames.get(String(id))||BWUI.tr('Branch ','الفرع ')+id;
    const summary=el('div',undefined,'bw-overview');
    const counts=[['Available units','الوحدات المتاحة'],['Low stock','مخزون منخفض'],['Out of stock','مخزون نافد']].map(([en,ar])=>{
      const card=el('div'),number=el('strong');
      card.append(BWUI.mark(el('span'),en,ar),number);summary.append(card);return number;
    });
    const article=el('article'),tools=el('div',undefined,'bw-tools'),search=el('input'),filter=el('select'),status=el('select');
    search.type='search';search.dataset.enPlaceholder='Search by name or SKU';search.dataset.arPlaceholder='البحث بالاسم أو رمز المنتج';
    function choice(parent,value,en,ar){
      const o=BWUI.mark(el('option'),en,ar);o.value=value;parent.append(o);
    }
    choice(filter,'','All branches','كل الفروع');
    for(const id of new Set(rows.map(x=>String(x.branch_id)))){
      const n=branchNames.get(id);choice(filter,id,n||'Branch '+id,n||'الفرع '+id);
    }
    filter.hidden=me.role!=='Owner';
    const states={ok:['In stock','متوفر'],low:['Low stock','مخزون منخفض'],out:['Out of stock','نفد المخزون']};
    choice(status,'','All stock levels','كل حالات المخزون');
    for(const [k,v] of Object.entries(states))choice(status,k,...v);
    tools.append(search,filter,status);
    const wrap=el('div',undefined,'scroll bw-table-scroll'),table=el('table',undefined,'bw-data-table'),head=table.createTHead().insertRow(),body=table.createTBody();
    for(const pair of [['Product','المنتج'],['SKU','رمز المتغير'],['Branch','الفرع'],['Available','المتاح'],['Stock status','حالة المخزون'],['Movements','الحركات']]) head.append(BWUI.mark(el('th'),...pair));
    wrap.append(table);article.append(tools,wrap);host.replaceChildren(summary,article);
    function draw(){
      if(!article.isConnected)return;
      const scoped=rows.filter(r=>!filter.value||String(r.branch_id)===filter.value);
      counts[0].textContent=scoped.reduce((n,x)=>n+Number(x.available_qty),0);
      counts[1].textContent=scoped.filter(r=>r.stock_status==='low').length;
      counts[2].textContent=scoped.filter(r=>r.stock_status==='out').length;
      body.replaceChildren();
      const q=search.value.trim().toLowerCase();
      for(const r of scoped){
        if((status.value&&status.value!==r.stock_status)||!(r.product_name+' '+r.sku).toLowerCase().includes(q))continue;
        const row=body.insertRow();
        row.insertCell().textContent=r.product_name;row.insertCell().textContent=r.sku;
        const branchCell=row.insertCell();
        if(branchNames.has(String(r.branch_id)))branchCell.textContent=name(r.branch_id);
        else BWUI.mark(branchCell,'Branch '+r.branch_id,'الفرع '+r.branch_id);
        row.insertCell().textContent=r.available_qty;
        const key=r.stock_status;
        row.insertCell().append(BWUI.mark(el('span',undefined,'bw-pill '+({ok:'good',low:'warn',out:'bad'}[key]||'neutral')),...(states[key]||[key,key])));
        const action=BWUI.mark(el('button',undefined,'secondary'),'History','السجل');action.type='button';
        action.onclick=()=>{
          const detail=$('actions').querySelector('details'),form=detail.querySelector('form');
          detail.open=true;const fields=form.querySelectorAll('input');
          fields[0].value=r.product_id;fields[1].value=r.branch_id;
          detail.scrollIntoView({block:'start'});form.requestSubmit();
        };
        row.insertCell().append(action);
      }
      if(!body.rows.length){const cell=body.insertRow().insertCell();cell.colSpan=6;cell.append(ui('span','No records found.'));}
    }
    search.oninput=filter.onchange=status.onchange=draw;
    filter.dataset.enAria='Branch';filter.dataset.arAria='الفرع';status.dataset.enAria='Stock status';status.dataset.arAria='حالة المخزون';
    BWUI.refresh();draw();
  }catch(e){if(seq===generation){host.replaceChildren();failure(e);}}
 }

 async function loadRead(section){const seq=++generation, host=$('read');host.replaceChildren();if(document.body.dataset.view==='inventory-movements')return inventory(host,seq);for(const [label,path]of section.reads){const card=el('article');card.className='bw-record-card';card.append(ui('h2',label),ui('p','Loading…'));host.append(card);try{const data=await api.get(path);let value=data.data??data;if(Array.isArray(value)&&Number(data.pagination?.total_pages)>1)value=await allRows(path);if(seq!==generation)return;card.lastChild.remove();
 if(['/product-requests','/sale-cancellation-requests'].includes(path)&&Array.isArray(value)&&value.length)reviewCards(card,value);
 else showData(card,value);}catch(e){if(seq!==generation)return;card.lastChild.replaceWith(el('p',e.message));if(e.status===401){location.replace('/index.html');return;}}}}
 async function open(){const key=document.body.dataset.module;current=sections.find(x=>x.key===key&&x.roles.includes(me.role));if(!current){location.replace('/pages/dashboard.html');return;}const view=document.body.dataset.view;if(view==='product-details')current={...current,title:'Product details',actions:current.actions.filter(a=>a.method==='GET')};if(view==='product-variants')current={...current,actions:current.actions.filter(a=>!['Create product','Edit product','Product status'].includes(a.title))};if(view==='inventory-movements')current={...current,title:'Inventory movements'};if(view==='demand-forecasting')current={...current,title:'Demand forecasting',reads:current.reads.slice(0,1),actions:current.actions.slice(0,2)};if(view==='replenishment-recommendations')current={...current,title:'Replenishment recommendations',reads:current.reads.slice(1),actions:current.actions.slice(2)};if(view==='role-access')current={...current,title:'My role and access',actions:[]};BWUI.refresh();note('');const info=viewInfo[view];if(info){document.body.classList.add('bw-workspace-detail');const noteEl=document.querySelector('main > .note');if(noteEl){noteEl.textContent=info[1];noteEl.removeAttribute('data-ar');noteEl.removeAttribute('data-en');}const readHeading=$('read-heading');if(readHeading)readHeading.textContent=info[2];const operationsHeading=$('actions-heading');if(operationsHeading)operationsHeading.textContent=info[3];} for(const link of $('sections').querySelectorAll('[data-key]')){if(link.dataset.key===current.key)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');}$('actions').replaceChildren();const head=el('article');head.append(ui('h2',viewInfo[view]?.[3]||'Operations')); const grid=el('div',undefined,'actions-grid');const actions=(current.actions||[]).filter(a=>a.roles.includes(me.role));actions.forEach(a=>grid.append(makeAction(a)));if(!actions.length)grid.append(ui('p','No write operations available for this view.'));head.append(grid);const refresh=ui('button','Refresh data','secondary');refresh.type='button'; refresh.onclick=()=>loadRead(current);head.append(refresh);$('actions').append(head);await loadRead(current);if(view==='product-details'&&selectedProduct&&/^\d+$/.test(selectedProduct)){const card=el('article');card.append(ui('h2','Selected product'));$('read').prepend(card);try{const r=await api.get(`/products/${selectedProduct}/overview`);showData(card,r.data??r);}catch(e){card.append(el('p',e.message));}}}
 async function init(){try{me=(await api.auth.me()).data;BWUI.nav(me,api,failure);if(me.role==='Owner'){const b=await api.branches.list();if(!b.data.some(x=>x.is_active)){location.replace('/pages/branches.html');return;}}await open();}catch(e){failure(e);}}
 init();
})();
