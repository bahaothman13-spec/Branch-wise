"use strict";

const suppliers = [];
const purchases = [];
let currentUser;
const api=BW.api;
async function refreshSuppliers(){const rows=(await api.get('/suppliers')).data;suppliers.splice(0,suppliers.length,...rows.map(r=>({...r,id:String(r.id),contact:r.contact_person||'',phone:r.phone||'',email:r.email||'',address:r.address||'',notes:r.notes||''})));renderSuppliers();}
const translations = {
  en: {
    edit: "Edit", details: "Details", noContact: "Not provided", noEmail: "Not provided", noPhone: "Not provided", noAddress: "Not provided", noNotes: "No notes",
    formAdd: "Add supplier", formEdit: "Edit supplier", save: "Save supplier", saved: "Supplier added successfully.", updated: "Supplier updated successfully.", nameRequired: "Enter a supplier name.", duplicate: "A supplier with this name already exists in the local business.", invalidPhone: "Enter a valid phone number (7 to 15 digits; +, spaces, parentheses, and hyphens are allowed).", invalidEmail: "Enter a valid email address.",
    purchaseHeading: "Purchase records", noPurchases: "No local purchase records are linked to this supplier.", purchaseId: "Purchase ID", reference: "Reference", date: "Date", items: "Items", total: "Total", status: "Status", received: "Received", pending: "Pending", currency: "JOD", dateLocale: "en-GB"
  },
  ar: {
    edit: "تعديل", details: "التفاصيل", noContact: "غير متوفر", noEmail: "غير متوفر", noPhone: "غير متوفر", noAddress: "غير متوفر", noNotes: "لا توجد ملاحظات",
    formAdd: "إضافة مورد", formEdit: "تعديل المورد", save: "حفظ المورد", saved: "تمت إضافة المورد بنجاح.", updated: "تم تحديث المورد بنجاح.", nameRequired: "أدخل اسم المورد.", duplicate: "يوجد مورد بهذا الاسم بالفعل ضمن بيانات النشاط التجاري المحلية.", invalidPhone: "أدخل رقم هاتف صحيحاً من 7 إلى 15 رقماً؛ يُسمح بـ + والمسافات والأقواس والواصلات.", invalidEmail: "أدخل بريداً إلكترونياً صحيحاً.",
    purchaseHeading: "سجلات المشتريات", noPurchases: "لا توجد سجلات مشتريات محلية مرتبطة بهذا المورد.", purchaseId: "معرّف الشراء", reference: "المرجع", date: "التاريخ", items: "الأصناف", total: "الإجمالي", status: "الحالة", received: "مستلمة", pending: "قيد الانتظار", currency: "د.أ", dateLocale: "ar-JO"
  }
};

let language = document.documentElement.lang === "ar" ? "ar" : "en";
let editingSupplierId = null;
let activeSupplierId = null;
const $ = (selector, root = document) => root.querySelector(selector);
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);
const normalizeName = value => value.trim().replace(/\s+/g, " ").toLocaleLowerCase("en");
const displayValue = (value, fallback) => value?.trim() ? value.trim() : fallback;

function formatDate(value) {
  return new Intl.DateTimeFormat(translations[language].dateLocale, { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(`${value}T12:00:00Z`));
}

function renderSuppliers() {
  const query = $("#supplier-search").value.trim().toLocaleLowerCase(language);
  const filtered = suppliers.filter(supplier => [supplier.name, supplier.contact, supplier.phone].some(value => value.toLocaleLowerCase(language).includes(query)));
  $("#result-count").textContent = filtered.length;
  $("#suppliers-body").innerHTML = filtered.map(supplier => `<tr>
    <td><span class="supplier-name">${escapeHtml(supplier.name)}</span><span class="supplier-id">${escapeHtml(supplier.id)}</span></td>
    <td>${escapeHtml(displayValue(supplier.contact, translations[language].noContact))}</td>
    <td dir="ltr" class="text-nowrap">${escapeHtml(displayValue(supplier.phone, translations[language].noPhone))}</td>
    <td>${escapeHtml(displayValue(supplier.email, translations[language].noEmail))}</td>
    <td><div class="supplier-actions"><button class="btn btn-outline-primary btn-sm" type="button" data-edit-supplier="${escapeHtml(supplier.id)}" ${currentUser?.role!=="Owner"?"hidden":""}>${translations[language].edit}</button><button class="btn btn-outline-secondary btn-sm" type="button" data-view-supplier="${escapeHtml(supplier.id)}">${translations[language].details}</button></div></td>
  </tr>`).join("");
  $("#empty-state").hidden = filtered.length > 0;
}

function setField(id, value) { $(`#${id}`).value = value ?? ""; }

function openForm(supplier = null) {
  if(currentUser?.role!=="Owner")return;
  editingSupplierId = supplier?.id ?? null;
  const form = $("#supplier-form");
  form.reset();
  $("#supplier-success").classList.add("d-none");
  form.classList.remove("was-validated");
  ["supplier-name", "supplier-phone", "supplier-email"].forEach(id => $(`#${id}`).classList.remove("is-invalid"));
  $("#form-error").hidden = true;
  $("#form-error").textContent = "";
  $("#supplier-form-title").textContent = supplier ? translations[language].formEdit : translations[language].formAdd;
  $("#save-supplier-button").textContent = translations[language].save;
  if (supplier) {
    setField("supplier-name", supplier.name);
    setField("supplier-contact", supplier.contact);
    setField("supplier-phone", supplier.phone);
    setField("supplier-email", supplier.email);
    setField("supplier-address", supplier.address);
    setField("supplier-notes", supplier.notes);
  }
  bootstrap.Modal.getOrCreateInstance($("#supplier-form-modal")).show();
}

function detailItem(label, value) {
  return `<div class="detail-item"><span class="detail-label">${escapeHtml(label)}</span><div class="detail-value">${escapeHtml(value)}</div></div>`;
}

async function openDetails(supplierId) {
  const supplier = suppliers.find(record => record.id === supplierId);
  if (!supplier) return;
  activeSupplierId = supplier.id;
  const t = translations[language];
  $("#supplier-details-title").textContent = supplier.name;
  const details = [
    detailItem(BWUI.label("Supplier ID"), supplier.id), detailItem(language === "ar" ? "الاسم" : "Name", supplier.name),
    detailItem(language === "ar" ? "الشخص المسؤول" : "Contact person", displayValue(supplier.contact, t.noContact)),
    detailItem(language === "ar" ? "الهاتف" : "Phone", displayValue(supplier.phone, t.noPhone)),
    detailItem(language === "ar" ? "البريد الإلكتروني" : "Email", displayValue(supplier.email, t.noEmail)),
    detailItem(language === "ar" ? "العنوان" : "Address", displayValue(supplier.address, t.noAddress)),
    detailItem(language === "ar" ? "ملاحظات" : "Notes", displayValue(supplier.notes, t.noNotes))
  ].join("");
  const host=$("#supplier-details-body");host.innerHTML=`<div class="detail-grid">${details}</div>`;
  const list=BW.safe('div',BWUI.tr('Loading purchase history…','جارٍ تحميل سجلات المشتريات…'));host.append(list);
  try{const orders=(await api.get('/purchase-orders')).data;const rows=await Promise.all(orders.map(o=>api.get(`/purchase-orders/${o.id}`).then(r=>r.data)));const linked=rows.filter(o=>String(o.supplier_id)===supplier.id);list.replaceChildren(BW.safe('h3',t.purchaseHeading));for(const o of linked)list.append(BW.safe('p',`${o.purchase_reference} · ${BWUI.label(o.status)} · ${o.expected_total_cost} JOD`));if(!linked.length)list.append(BW.safe('p',language==='ar'?'لا توجد مشتريات مسجلة':'No recorded purchases'));}catch(e){list.textContent=e.message;}
  bootstrap.Modal.getOrCreateInstance($("#supplier-details-modal")).show();
}

function setInvalid(input, invalid) {
  input.classList.toggle("is-invalid", invalid);
  return !invalid;
}

async function saveSupplier(event) {
  event.preventDefault();
  const nameInput = $("#supplier-name");
  const phoneInput = $("#supplier-phone");
  const emailInput = $("#supplier-email");
  const name = nameInput.value.trim().replace(/\s+/g, " ");
  const phone = phoneInput.value.trim();
  const email = emailInput.value.trim();
  nameInput.value = name;
  phoneInput.value = phone;
  emailInput.value = email;

  const duplicate = suppliers.some(supplier => supplier.id !== editingSupplierId && normalizeName(supplier.name) === normalizeName(name));
  const nameValid = setInvalid(nameInput, !name || duplicate);
  $("#name-feedback").textContent = duplicate ? translations[language].duplicate : translations[language].nameRequired;
  const phoneDigits = phone.replace(/\D/g, "");
  const phoneValid = setInvalid(phoneInput, Boolean(phone) && (!/^[+\d\s().-]+$/.test(phone) || phoneDigits.length < 7 || phoneDigits.length > 15));
  const emailValid = setInvalid(emailInput, Boolean(email) && !emailInput.validity.valid);
  const error = $("#form-error");
  if (!nameValid || !phoneValid || !emailValid || duplicate) {
    $("#supplier-form").classList.add("was-validated");
    error.textContent = duplicate ? translations[language].duplicate : !nameValid ? translations[language].nameRequired : !phoneValid ? translations[language].invalidPhone : translations[language].invalidEmail;
    error.hidden = false;
    return;
  }

  const values = {
    name, contact: $("#supplier-contact").value.trim(), phone, email,
    address: $("#supplier-address").value.trim(), notes: $("#supplier-notes").value.trim()
  };
  const payload={name:values.name,contact_person:values.contact,phone:values.phone,email:values.email,address:values.address,notes:values.notes};
  const button=$("#save-supplier-button");button.disabled=true;
  try { if(editingSupplierId) await api.patch(`/suppliers/${editingSupplierId}`,payload);else await api.post('/suppliers',payload); await refreshSuppliers(); } catch(e){error.textContent=e.message;error.hidden=false;return;}finally{button.disabled=false;}
  const success = $("#supplier-success");
  success.textContent = editingSupplierId ? translations[language].updated : translations[language].saved;
  success.classList.remove("d-none");
  bootstrap.Modal.getInstance($("#supplier-form-modal"))?.hide();
}

function applyLanguage(nextLanguage) {
  language = nextLanguage;
  BWUI.set(language, false);
  const isArabic = language === "ar";
  document.documentElement.lang = language;
  document.documentElement.dir = isArabic ? "rtl" : "ltr";
  $("#bootstrap-ltr").disabled = isArabic;
  $("#bootstrap-rtl").disabled = !isArabic;
  document.querySelectorAll("[data-en][data-ar]").forEach(element => { element.textContent = element.dataset[language]; });
  document.querySelectorAll("[data-en-placeholder][data-ar-placeholder]").forEach(element => { element.placeholder = element.dataset[`${language}Placeholder`]; });
  document.querySelectorAll("[data-en-aria][data-ar-aria]").forEach(element => { element.setAttribute("aria-label", element.dataset[`${language}Aria`]); });
  $("#language-button").textContent = isArabic ? "English" : "عربي";
  $("#language-button").setAttribute("aria-label", isArabic ? "Switch language to English" : "Switch language to Arabic");
  renderSuppliers();
  if (activeSupplierId) openDetails(activeSupplierId);
  if (!$("#supplier-form-modal").classList.contains("show")) return;
  $("#supplier-form-title").textContent = editingSupplierId ? translations[language].formEdit : translations[language].formAdd;
  $("#save-supplier-button").textContent = translations[language].save;
  if (!$("#form-error").hidden && $("#form-error").textContent) {
    const duplicate = suppliers.some(supplier => supplier.id !== editingSupplierId && normalizeName(supplier.name) === normalizeName($("#supplier-name").value));
    const name = $("#supplier-name").value.trim();
    $("#name-feedback").textContent = duplicate ? translations[language].duplicate : translations[language].nameRequired;
    const phone = $("#supplier-phone").value.trim();
    const email = $("#supplier-email").value.trim();
    const phoneDigits = phone.replace(/\D/g, "");
    const invalidPhone = Boolean(phone) && (!/^[+\d\s().-]+$/.test(phone) || phoneDigits.length < 7 || phoneDigits.length > 15);
    $("#form-error").textContent = duplicate ? translations[language].duplicate : !name ? translations[language].nameRequired : invalidPhone ? translations[language].invalidPhone : email && !$("#supplier-email").validity.valid ? translations[language].invalidEmail : "";
  }
}

$("#add-supplier-button").addEventListener("click", () => openForm());
$("#supplier-search").addEventListener("input", renderSuppliers);
$("#supplier-form").addEventListener("submit", saveSupplier);
$("#language-button").addEventListener("click", () => BWUI.set(language === "ar" ? "en" : "ar"));
BWUI.onChange(applyLanguage);
$("#suppliers-body").addEventListener("click", event => {
  const editButton = event.target.closest("[data-edit-supplier]");
  const viewButton = event.target.closest("[data-view-supplier]");
  if (currentUser?.role==="Owner" && editButton) openForm(suppliers.find(supplier => supplier.id === editButton.dataset.editSupplier));
  if (viewButton) openDetails(viewButton.dataset.viewSupplier);
});
$("#supplier-details-modal").addEventListener("hidden.bs.modal", () => { activeSupplierId = null; });
$("#supplier-form-modal").addEventListener("hidden.bs.modal", () => { editingSupplierId = null; });

(async()=>{try{currentUser=await BW.init(['Owner','Branch Manager']);$("#add-supplier-button").hidden=currentUser.role!=="Owner";await refreshSuppliers();}catch(e){BW.error(e);}})();
