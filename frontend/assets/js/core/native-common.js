'use strict';
window.BW = (()=>{
 const api=window.BranchWiseAPI,$=id=>document.getElementById(id);
 const safe=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text??'');if(cls)n.className=cls;return n;};
 const error=e=>{if(e?.status===401){location.replace('/index.html');return;}const n=$('bw-native-error');n.hidden=false;n.textContent=e?.message||String(e);};
 const clear=()=>{$('bw-native-error').hidden=true;$('bw-native-error').textContent='';};
 const option=(select,value,label)=>{const o=safe('option',label);o.value=value;select.append(o);return o;};
 const table=(node,rows)=>{node.replaceChildren();for(const row of rows){const tr=safe('tr');for(const cell of row)tr.append(safe('td',cell??'—'));node.append(tr);}};
 async function list(path,params={}){let result=await api.get(path,{...params,per_page:100,page:1});const rows=[...result.data];for(let page=2;page<=Number(result.pagination?.total_pages||1);page++){result=await api.get(path,{...params,per_page:100,page});rows.push(...result.data);}return rows;}
 async function init(roles=['Owner','Branch Manager','Employee']){const me=(await api.auth.me()).data;if(!roles.includes(me.role)){location.replace('/pages/dashboard.html');throw new Error('Permission denied.');}BWUI.nav(me,api,error);return me;}
 async function branches(me,select,{allowAll=false}={}){select.replaceChildren();if(me.role!=='Owner'){BWUI.mark(option(select,me.branch_id,''),`Branch ${me.branch_id}`,`الفرع ${me.branch_id}`);select.disabled=true;return [{id:me.branch_id,name:`Branch ${me.branch_id}`}];}const rows=(await api.branches.list()).data.filter(x=>x.is_active);if(allowAll)BWUI.localized(option(select,'','All branches'),'All branches');for(const b of rows)option(select,b.branch_id??b.id,b.name);if(!rows.length){location.assign('/pages/branches.html');throw new Error('Create a branch first.');}return rows;}
 async function catalog(){const products=await list('/products',{is_active:'true'});const combined=await Promise.all(products.map(async p=>{const variants=await list(`/products/${p.product_id}/variants`,{is_active:'true'});return variants.filter(v=>v.is_active).map(v=>({...v,product_id:p.product_id,category_id:p.category_id,image_url:p.image_url,category_name:p.category_name,name:p.name,product_code:p.product_code,price:v.selling_price??p.selling_price,cost:v.cost_price??p.cost_price}));}));return combined.flat();}
 function language(button,render=()=>{}){return BWUI.bind(button,render);}
 function key(){return crypto.randomUUID();}
 const ui=(tag,en,ar,cls)=>BWUI.mark(safe(tag,undefined,cls),en,ar);
 const uiOption=(select,value,en,ar)=>BWUI.mark(option(select,value,en),en,ar);
 function productImage(host,product){
   const colors=[['#e5f6e6','#6eac68'],['#fff0df','#ec9857'],['#eff6d9','#9eb74e'],['#f7e5ed','#c16d89']];
   const [tile,tone]=colors[Number(product.product_id||0)%colors.length];
   host.style.setProperty('--tile',tile);
   host.style.setProperty('--tone',tone);
   const fallback=/tonic|tea|juice|soda|water|drink|عصير|مشروب|شاي|مياه/i.test(product.name||'')
      ? safe('i','','bottle') : BWUI.icon('M12 2 2 7v10l10 5 10-5V7L12 2ZM2 7l10 5 10-5M12 12v10M7 4.5l10 5');
   host.replaceChildren(fallback);
   if(!product.image_url)return;
   const image=new Image();
   image.alt='';image.loading='lazy';image.decoding='async';
   image.onerror=()=>image.replaceWith(fallback);
   image.src='/api/products/'+encodeURIComponent(product.product_id)+'/image';
   host.replaceChildren(image);
 }


 return {productImage,api,$,safe,error,clear,option,table,list,init,branches,catalog,language,key,ui,uiOption};
})();
