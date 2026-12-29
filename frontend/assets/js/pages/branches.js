"use strict";

const branchTranslations = {
  en: {
    add: "Add branch", edit: "Edit", save: "Save branch", details: "Branch", noAddress: "Not provided", noPhone: "Not provided", noNotes: "No notes",
    active: "Active", inactive: "Inactive", deactivate: "Deactivate", emptyTitle: "No branches yet", emptyCopy: "Create the first branch for this business.",
    nameRequired: "Enter a branch name.", duplicate: "A branch with this name already exists in this business.",
    saved: "Branch added successfully.", updated: "Branch updated successfully.", confirmDeactivate: "Deactivate this branch? Its historical details will remain visible."
  },
  ar: {
    add: "إضافة فرع", edit: "تعديل", save: "حفظ الفرع", details: "الفرع", noAddress: "غير متوفر", noPhone: "غير متوفر", noNotes: "لا توجد ملاحظات",
    active: "نشط", inactive: "معطل", deactivate: "تعطيل", emptyTitle: "لا توجد فروع بعد", emptyCopy: "أنشئ الفرع الأول لهذا النشاط التجاري.",
    nameRequired: "أدخل اسم الفرع.", duplicate: "يوجد فرع بهذا الاسم بالفعل ضمن هذا النشاط التجاري.",
    saved: "تمت إضافة الفرع بنجاح.", updated: "تم تحديث الفرع بنجاح.", confirmDeactivate: "هل تريد تعطيل هذا الفرع؟ ستبقى بياناته التاريخية ظاهرة."
  }
};

let language = document.documentElement.lang === "ar" ? "ar" : "en";
let editingBranchId = null;
const $ = (selector, root = document) => root.querySelector(selector);
const escapeHtml = value => String(value ?? "").replace(/[&<>\"']/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);
const t = () => branchTranslations[language];
const localizedName = branch => branch?.name?.[language] || branch?.name?.en || "—";
const displayValue = (value, fallback) => String(value ?? "").trim() || fallback;

let branches = [];
async function loadBranches() {
  const response = await BranchWiseAPI.branches.list();
  branches = response.data.map(row => ({id: String(row.branch_id), name:{en:row.name,ar:row.name}, address:row.address||'', phone:row.phone||'', notes:row.notes||'', isActive:row.is_active}));
  renderBranches();
}

function showStorageMessage(message = "") {
  const box = $("#storage-message");
  box.textContent = message;
  box.classList.toggle("d-none", !message);
}

function renderBranches() {
  const body = $("#branches-body");
  const empty = branches.length === 0;
  $("#branch-count").textContent = String(branches.length);
  body.innerHTML = branches.map(branch => `<tr class="${branch.isActive ? "" : "branch-row-inactive"}">
    <td><span class="branch-name">${escapeHtml(localizedName(branch))}</span><span class="branch-id" dir="ltr">${escapeHtml(branch.id)}</span></td>
    <td>${escapeHtml(displayValue(branch.address, t().noAddress))}</td>
    <td dir="ltr" class="text-nowrap">${escapeHtml(displayValue(branch.phone, t().noPhone))}</td>
    <td><div class="branch-notes">${escapeHtml(displayValue(branch.notes, t().noNotes))}</div></td>
    <td><span class="branch-status ${branch.isActive ? "branch-status-active" : "branch-status-inactive"}">${branch.isActive ? t().active : t().inactive}</span></td>
    <td><div class="branch-actions"><button class="btn btn-outline-primary btn-sm" type="button" data-edit-branch="${escapeHtml(branch.id)}">${t().edit}</button>${branch.isActive ? `<button class="btn btn-outline-secondary btn-sm" type="button" data-deactivate-branch="${escapeHtml(branch.id)}">${t().deactivate}</button>` : ""}</div></td>
  </tr>`).join("");
  const headings=body.closest('table').querySelectorAll('thead th');
  for(const row of body.rows){
    for(const [i,cell] of Array.from(row.cells).entries()){
      if(i>0&&i<4)cell.prepend(BWUI.mark(document.createElement('small'),headings[i].dataset.en,headings[i].dataset.ar));
    }
  }
  $("#empty-state").hidden = !empty;
}

function setField(id, value) { $(`#${id}`).value = value ?? ""; }

function openForm(branch = null) {
  editingBranchId = branch?.id ?? null;
  $("#branch-success").classList.add("d-none");
  const form = $("#branch-form");
  form.reset();
  form.classList.remove("was-validated");
  $("#branch-name").classList.remove("is-invalid");
  $("#form-error").hidden = true;
  $("#form-error").textContent = "";
  $("#branch-form-title").textContent = branch ? (language === "ar" ? "تعديل الفرع" : "Edit branch") : t().add;
  $("#save-branch-button").textContent = t().save;
  if (branch) {
    setField("branch-name", localizedName(branch));
    setField("branch-address", branch.address);
    setField("branch-phone", branch.phone);
    setField("branch-notes", branch.notes);
  }
  if(window.bootstrap?.Modal) bootstrap.Modal.getOrCreateInstance($("#branch-form-modal")).show();
  else { const modal=$("#branch-form-modal");modal.classList.add("show", "fallback-modal");modal.setAttribute("aria-hidden","false");modal.style.display="block"; }
}

function normalizeBranchName(value) { return value.trim().toLocaleLowerCase("en"); }

function nextBranchId() {
  const maximum = branches.reduce((max, branch) => {
    const match = branch.id.match(/^BR-(\d+)$/);
    return match ? Math.max(max, Number(match[1])) : max;
  }, 0);
  return `BR-${String(maximum + 1).padStart(3, "0")}`;
}

async function saveBranch(event) {
  event.preventDefault();
  const nameInput = $("#branch-name");
  const name = nameInput.value.trim();
  nameInput.value = name;
  const duplicate = branches.some(branch => branch.id !== editingBranchId && localizedNameForCompare(branch).some(existingName => normalizeBranchName(existingName) === normalizeBranchName(name)));
  const error = $("#form-error");
  if (!name || duplicate) {
    $("#branch-form").classList.add("was-validated");
    nameInput.classList.toggle("is-invalid", !name || duplicate);
    error.textContent = duplicate ? t().duplicate : t().nameRequired;
    error.hidden = false;
    return;
  }

  const current = editingBranchId ? branches.find(branch => branch.id === editingBranchId) : null;
  const payload = {name, address:$("#branch-address").value.trim(), phone:$("#branch-phone").value.trim(), notes:$("#branch-notes").value.trim()};
  const button = $("#save-branch-button"); button.disabled = true;
  try {
    if (current) await BranchWiseAPI.branches.update(current.id,payload);
    else await BranchWiseAPI.branches.create(payload);
    await loadBranches();
  } catch (failure) { error.textContent = failure.message; error.hidden = false; return; }
  finally { button.disabled = false; }
  const success = $("#branch-success");
  success.textContent = current ? t().updated : t().saved;
  success.classList.remove("d-none");
  closeBranchModal();
}

function closeBranchModal(){ const modal=$("#branch-form-modal");if(window.bootstrap?.Modal) bootstrap.Modal.getInstance(modal)?.hide();else{modal.classList.remove("show","fallback-modal");modal.setAttribute("aria-hidden","true");modal.style.display="none";editingBranchId=null;}}
$("#branch-form-modal").querySelectorAll('[data-bs-dismiss="modal"]').forEach(button=>button.addEventListener('click',()=>{if(!window.bootstrap?.Modal) closeBranchModal();}));
function localizedNameForCompare(branch) { return [branch.name?.en, branch.name?.ar].filter(Boolean); }

async function deactivateBranch(branchId) {
  const branch = branches.find(record => record.id === branchId);
  if (!branch || !branch.isActive || !window.confirm(t().confirmDeactivate)) return;
  try { await BranchWiseAPI.patch(`/branches/${branchId}/deactivate`,{}); await loadBranches(); }
  catch(error) { showStorageMessage(error.message); }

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
  document.querySelectorAll("[data-en-aria][data-ar-aria]").forEach(element => { element.setAttribute("aria-label", element.dataset[`${language}Aria`]); });
  $("#language-button").textContent = isArabic ? "English" : "عربي";
  $("#language-button").setAttribute("aria-label", isArabic ? "Switch language to English" : "Switch language to Arabic");
  renderBranches();
  if (!$("#branch-form-modal").classList.contains("show")) return;
  $("#branch-form-title").textContent = editingBranchId ? (isArabic ? "تعديل الفرع" : "Edit branch") : t().add;
  $("#save-branch-button").textContent = t().save;
  if (!$("#form-error").hidden) $("#form-error").textContent = !$("#branch-name").value.trim() ? t().nameRequired : t().duplicate;
}

$("#add-branch-button").addEventListener("click", () => openForm());
$("#create-first-branch-button").addEventListener("click", () => openForm());
$("#branch-form").addEventListener("submit", saveBranch);
$("#language-button").addEventListener("click", () => BWUI.set(language === "ar" ? "en" : "ar"));
BWUI.onChange(applyLanguage);
$("#branches-body").addEventListener("click", event => {
  const editButton = event.target.closest("[data-edit-branch]");
  const deactivateButton = event.target.closest("[data-deactivate-branch]");
  if (editButton) openForm(branches.find(branch => branch.id === editButton.dataset.editBranch));
  if (deactivateButton) deactivateBranch(deactivateButton.dataset.deactivateBranch);
});
$("#branch-form-modal").addEventListener("hidden.bs.modal", () => { editingBranchId = null; });

(async()=>{
  try {
    const profile = (await BranchWiseAPI.auth.me()).data;
    if(profile.role!=="Owner") {location.replace('/pages/dashboard.html');return;}
    BWUI.nav(profile,BranchWiseAPI,e=>showStorageMessage(e.message));
    await loadBranches();
  } catch(e) { if(e.status===401) location.replace('/index.html'); else showStorageMessage(e.message); }
})();


