"use strict";

// Explicitly locally managed catalog data. Stock is read for validation and never changed here.
let category="",generation=0;const categoryNames=new Map();const catalog=[];let me, busy=false, signature='',operationKey='';const api=BW.api;
async function refreshCatalog(){const run=++generation;const branch=Number(BW.$('bw-branch-filter').value);const [variants,dash]=await Promise.all([BW.catalog(),api.get('/dashboard',{branch_id:branch})]);if(run!==generation)return;const stock=new Map(dash.data.inventory.map(x=>[String(x.variant_id),x.available_qty]));const grouped=new Map();for(const v of variants){const pid=String(v.product_id);if(!grouped.has(pid))grouped.set(pid,{id:pid,image_url:v.image_url,category:v.category_name||categoryNames.get(String(v.category_id))||"",name:{en:v.name,ar:v.name},sku:v.product_code,price:Number(v.price),stock:0,variants:[]});const group=grouped.get(pid);const label=[v.size,v.color].filter(Boolean).join(' / ')||v.sku;const q=Number(stock.get(String(v.variant_id))||0);group.variants.push({id:String(v.variant_id),label:{ar:label,en:label},sku:v.sku,price:Number(v.price),stock:q});group.stock+=q;}catalog.splice(0,catalog.length,...grouped.values());renderCatalog();}
const messages = {
  ar: { stock: (name, available) => `الكمية المطلوبة من ${name} تتجاوز المخزون المتاح (${available}).`, added: "تمت إضافة المنتج إلى السلة.", removed: "تم حذف المنتج من السلة.", local: "معاينة محلية: لم يتم إنشاء عملية بيع أو خصم المخزون لعدم وجود Backend.", empty: "أضف منتجاً واحداً على الأقل قبل تأكيد البيع.", items: "منتجات", result: n => `${n} منتجات`, variant: "اختر المتغير", add: "إضافة", qty: "الكمية", remove: "حذف", available: "المتاح", noStock: "غير متوفر" },
  en: { stock: (name, available) => `Requested quantity for ${name} exceeds available stock (${available}).`, added: "Product added to cart.", removed: "Product removed from the cart.", local: "Storage status: no sale was created and no stock was deducted because no backend is connected.", empty: "Add at least one product before confirming the sale.", items: "items", result: n => `${n} products`, variant: "Select variant", add: "Add", qty: "Qty", remove: "Remove", available: "Available", noStock: "Out of stock" }
};

let cart = [];
let language = document.documentElement.lang === "ar" ? "ar" : "en";
const $ = (selector, root = document) => root.querySelector(selector);
const money = amount => Number(amount).toFixed(3);
const escapeHTML = value => String(value).replace(/[&<>"']/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);

function setMessage(text, type = "error") {
  const box = $("#cart-message");
  box.textContent = text;
  box.className = `status-message status-${type}`;
}

function clearMessage() {
  $("#cart-message").className = "status-message d-none";
  $("#cart-message").textContent = "";
}

function getProduct(id) { return catalog.find(product => product.id === id); }
function getSelection(product, variantId) {
  const variant = product.variants.find(item => item.id === variantId) || null;
  return variant || { id: "base", label: null, sku: product.sku, price: product.price, stock: product.stock };
}

function renderCatalog() {
  const categories=[...new Set(catalog.map(p=>p.category).filter(Boolean))];
  if(!categories.includes(category))category='';
  const choices=BW.$('pos-categories');
  choices.replaceChildren();
  if(categories.length)for(const c of ['',...categories]){
    const b=BW.safe('button',c||BWUI.tr('All','الكل'),'btn '+(c===category?'btn-primary':'btn-outline-secondary'));
    b.type='button';b.setAttribute('aria-pressed',String(c===category));b.onclick=()=>{category=c;renderCatalog()};choices.append(b);
  }
  const current=new Map([...document.querySelectorAll('.variant-select')].map(s=>[s.dataset.variantFor,s.value]));

  const query = $("#product-search").value.trim().toLocaleLowerCase();
  const matches = catalog.filter(product => {
    const names = `${product.name.en} ${product.name.ar}`.toLocaleLowerCase();
    const skus = [product.sku, ...product.variants.map(variant => variant.sku)].join(" ").toLocaleLowerCase();
    return (!category||product.category===category)&&(names.includes(query)||skus.includes(query));
  });
  $("#result-count").textContent = messages[language].result(matches.length);
  $("#catalog-empty").hidden = matches.length > 0;
  $("#product-list").innerHTML = matches.map(product => {
    const variantSelect = product.variants.length ? `<select class="form-select variant-select" aria-label="${language === "ar" ? "اختر متغير المنتج" : "Select product variant"}" data-variant-for="${product.id}">
      <option value="">${messages[language].variant}</option>
      ${product.variants.map(variant => `<option value="${variant.id}">${escapeHTML(variant.label[language]===variant.sku?variant.sku:variant.label[language]+" · "+variant.sku)} · ${money(variant.price)} ${BWUI.tr("JOD","د.أ")} (${variant.stock})</option>`).join("")}
    </select>` : `<span class="stock-label">${messages[language].available}: ${product.stock}</span>`;
    const matchingVariant = product.variants.find(variant => variant.sku.toLocaleLowerCase().includes(query));
    const selectValue = matchingVariant ? matchingVariant.id : "";
    return `<article class="product-option"><div class="product-art" aria-hidden="true"></div>
      <div><h3>${escapeHTML(product.name[language])}</h3><div class="product-meta"><span>${BWUI.tr("SKU","رمز المنتج")}: ${escapeHTML(product.sku)}</span>${product.variants.length ? `<span>${product.variants.length} ${language === "ar" ? "متغيرات" : "variants"}</span>` : ""}</div></div>
      <div class="product-price">${money(product.price)} ${BWUI.tr("JOD","د.أ")}</div>
      <div class="product-controls">${variantSelect}<button class="btn btn-primary btn-sm add-product" type="button" data-product-id="${product.id}" data-selected-variant="${selectValue}">${messages[language].add}</button></div>
    </article>`;
  }).join("");
  // Re-select the variant suggested by an SKU search.
  $("#product-list").querySelectorAll(".variant-select").forEach(select => {
    const product = getProduct(select.dataset.variantFor);
    const match = product.variants.find(variant => variant.sku.toLocaleLowerCase().includes(query));
    const choice=product.variants.find(v=>v.id===current.get(product.id));
    if(choice||match)select.value=query&&match?match.id:(choice||match).id;
    const card=select.closest('.product-option');
    const art=card.querySelector('.product-art');
    BW.productImage(art,{product_id:product.id,name:product.name.en,image_url:product.image_url});
    const sync=()=>{
      const variant=product.variants.find(v=>v.id===select.value);
      card.querySelector('.add-product').dataset.selectedVariant=select.value;
      card.querySelector('.product-price').textContent=money(variant?.price??product.price)+' '+BWUI.tr('JOD','د.أ');
    };
    select.onchange=sync;sync();
  });
}

function addToCart(productId, variantId) {
  if(busy)return;
  const product = getProduct(productId);
  if (!product) return;
  if (product.variants.length && !variantId) {
    setMessage(language === "ar" ? "اختر متغير المنتج أولاً." : "Select a product variant first.");
    return;
  }
  const selection = getSelection(product, variantId);
  const key = `${product.id}:${selection.id}`;
  const existing = cart.find(item => item.key === key);
  if (existing && quantityError(existing)) {
    setMessage(quantityError(existing));
    return;
  }
  const requested = Number(existing?.quantity ?? 0) + 1;
  if (requested > selection.stock) {
    setMessage(messages[language].stock(product.name[language], selection.stock));
    return;
  }
  if (existing) existing.quantity = requested;
  else cart.push({ key, productId: product.id, variantId: selection.id, name: product.name, variantLabel: selection.label, sku: selection.sku, price: selection.price, stock: selection.stock, quantity: 1 });
  setMessage(messages[language].added, "success");
  renderCart();
}

function quantityError(item) {
  const quantity = Number(item.quantity);
  if (!Number.isSafeInteger(quantity) || quantity < 1) {
    return language === "ar" ? "يجب أن تكون الكمية رقماً صحيحاً أكبر من صفر." : "Quantity must be a whole number greater than zero.";
  }
  if (quantity > item.stock) {
    return messages[language].stock(item.name[language], item.stock);
  }
  return "";
}

function canConfirmSale() {
  return !busy && cart.length > 0 && !cart.some(quantityError);
}

function renderCartQuantities() {
  let firstError = "";
  let quantityCount = 0;
  let subtotal = 0;
  for (const item of cart) {
    const input = document.getElementById(`qty-${item.key}`);
    const error = quantityError(item);
    const line = input.closest(".cart-line");
    input.classList.toggle("is-invalid", Boolean(error));
    input.setAttribute("aria-invalid", String(Boolean(error)));
    $(".invalid-feedback", line).textContent = error;
    $(".cart-line-total", line).textContent = error ? "—" : `${money(item.price * Number(item.quantity))} ${BWUI.tr("JOD","د.أ")}`;

    if (error) firstError ||= error;
    else {
      quantityCount += Number(item.quantity);
      subtotal += item.price * Number(item.quantity);
    }
  }
  $("#confirm-sale").disabled = !canConfirmSale();
  $("#cart-count").textContent = firstError ? "—" : quantityCount;
  $("#subtotal").textContent = firstError ? "—" : money(subtotal);
  $("#total").textContent = firstError ? "—" : money(subtotal);
  if (firstError) setMessage(firstError);
}

function updateQuantity(key, rawValue) {
  if (busy) return;
  const item = cart.find(row => row.key === key);
  if (!item) return;
  item.quantity = rawValue;
  clearMessage();
  renderCartQuantities();
}

function renderCart() {
  const list = $("#cart-items");
  $("#cart-empty").hidden = cart.length > 0;
  list.innerHTML = cart.map(item => `<article class="cart-line" data-cart-key="${escapeHTML(item.key)}">
    <div><h3>${escapeHTML(item.name[language])}${item.variantLabel ? ` · ${escapeHTML(item.variantLabel[language])}` : ""}</h3><div class="cart-line-meta">${BWUI.tr("SKU","رمز المنتج")}: ${escapeHTML(item.sku)} · ${money(item.price)} ${BWUI.tr("JOD","د.أ")} ${messages[language].available}: ${item.stock}</div></div>
    <div class="cart-line-total"></div>
    <div class="cart-line-controls"><label class="small" for="qty-${escapeHTML(item.key)}">${messages[language].qty}</label><input class="form-control quantity-input" id="qty-${escapeHTML(item.key)}" type="number" min="1" max="${item.stock}" step="1" value="${escapeHTML(item.quantity)}" data-cart-key="${escapeHTML(item.key)}"><button type="button" class="btn btn-outline-danger btn-sm remove-item" data-cart-key="${escapeHTML(item.key)}">${messages[language].remove}</button><div class="invalid-feedback"></div></div>
  </article>`).join("");
  renderCartQuantities();
}

function applyLanguage(nextLanguage) {
  language = nextLanguage;
  if(!$("#cart-message").classList.contains("status-error"))clearMessage();
  BWUI.set(language, false);
  document.documentElement.lang = language;
  document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  $("#bootstrap-rtl").disabled = language !== "ar";
  $("#bootstrap-ltr").disabled = language !== "en";
  document.querySelectorAll("[data-en][data-ar]").forEach(element => { element.textContent = element.dataset[language]; });
  document.querySelectorAll("[data-en-placeholder][data-ar-placeholder]").forEach(element => { element.placeholder = element.dataset[`${language}Placeholder`]; });
  $("#language-button").textContent = language === "ar" ? "English" : "عربي";
  $("#language-button").setAttribute("aria-label", language === "ar" ? "Switch language to English" : "Switch language to Arabic");
  renderCatalog();
  renderCart();
}

$("#product-search").addEventListener("input", renderCatalog);
$("#product-list").addEventListener("change", event => {
  if (event.target.matches(".variant-select")) {
    const button = event.target.closest(".product-option").querySelector(".add-product");
    button.dataset.selectedVariant = event.target.value;
  }
});
$("#product-list").addEventListener("click", event => {
  const button = event.target.closest(".add-product");
  if (button) addToCart(button.dataset.productId, button.dataset.selectedVariant);
});
$("#cart-items").addEventListener("input", event => {
  if (event.target.matches(".quantity-input")) updateQuantity(event.target.dataset.cartKey, event.target.value);
});
$("#cart-items").addEventListener("click", event => {
  const button = event.target.closest(".remove-item");
  if (!button || busy) return;
  cart = cart.filter(item => item.key !== button.dataset.cartKey);
  setMessage(messages[language].removed, "success");
  renderCart();
});
$("#confirm-sale").addEventListener("click", async()=>{if(!canConfirmSale())return;const branch=Number(BW.$('bw-branch-filter').value);const payload={branch_id:branch,items:cart.map(x=>({product_id:Number(x.productId),product_variant_id:Number(x.variantId),quantity:Number(x.quantity)}))};const next=JSON.stringify(payload);if(next!==signature){signature=next;operationKey=BW.key();}busy=true;$("#confirm-sale").disabled=true;BW.$('bw-branch-filter').disabled=true;try{const result=await api.request('POST','/sales',{body:payload,headers:{'Idempotency-Key':operationKey}});cart=[];signature='';operationKey='';renderCart();setMessage(language==='ar'?'تم تسجيل البيع وتحديث المخزون.':'Sale saved and stock updated.','success');try{await refreshCatalog();}catch(e){BW.error(e);}}catch(e){setMessage(e.message);}finally{busy=false;BW.$('bw-branch-filter').disabled=me.role!=='Owner';renderCart();}});
$("#language-button").addEventListener("click", () => BWUI.set(language === "ar" ? "en" : "ar"));
BWUI.onChange(applyLanguage);

renderCart();
(async()=>{try{me=await BW.init();try{for(const c of await BW.list('/categories'))categoryNames.set(String(c.category_id),c.name);}catch(e){if(e.status===401)throw e;}await BW.branches(me,BW.$('bw-branch-filter'));BW.$('bw-branch-filter').onchange=async()=>{cart=[];catalog.length=0;renderCart();renderCatalog();clearMessage();try{await refreshCatalog();}catch(e){BW.error(e);}};await refreshCatalog();}catch(e){BW.error(e);}})();
