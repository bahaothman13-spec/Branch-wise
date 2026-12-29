/* Shared UI language: only a display preference; never stores credentials or business records. */
'use strict';
window.BWUI = (() => {
  const storageKey = 'branchwise.ui.language';
  const valid = value => value === 'en' || value === 'ar';
  let lang = 'ar';
  try { const previous = localStorage.getItem(storageKey); if (valid(previous)) lang = previous; } catch (_) {}
  const callbacks = new Set();
  const dictionary = Object.assign(Object.create(null), {"UNDER_INSPECTION":"قيد الفحص", "RETURN_SOURCE":"إعادة إلى المصدر", "LOST":"مفقود", "Owner": "المالك", "Branch Manager": "مدير الفرع", "Employee": "الموظف", "Active": "نشط", "Inactive": "غير نشط", "all": "الكل", "Completed": "مكتملة", "Cancelled": "ملغاة", "COMPLETED": "مكتملة", "CANCELLED": "ملغاة", "PENDING": "قيد الانتظار", "PARTIALLY_RECEIVED": "مستلمة جزئيًا", "RECEIVED": "مستلمة", "LOW": "منخفض", "OUT": "نفد المخزون", "OK": "متوفر", "INCREASE": "زيادة", "DECREASE": "نقصان", "APPROVED": "مقبول", "REJECTED": "مرفوض", "IN_TRANSIT": "قيد النقل", "PURCHASE": "شراء", "TRANSFER": "تحويل", "ACCEPTED": "مقبول", "DEFERRED": "مؤجل", "RESALABLE": "صالح للبيع", "DAMAGED": "تالف", "true": "نعم", "false": "لا", "sales": "المبيعات", "inventory": "المخزون", "branches": "الفروع", "Dashboard": "لوحة التحكم", "Users": "المستخدمون", "Products & categories": "المنتجات والتصنيفات", "Inventory": "المخزون", "Suppliers": "الموردون", "Purchases & receiving": "المشتريات والاستلام", "Sales / POS": "المبيعات / نقطة البيع", "Sale approvals": "موافقات إلغاء المبيعات", "Returns & inspection": "المرتجعات والفحص", "Product approvals": "موافقات المنتجات", "Stock transfers": "تحويلات المخزون", "Forecasts & recommendations": "التوقعات والتوصيات", "AI decision log": "سجل قرارات الذكاء الاصطناعي", "AI business assistant": "مساعد الأعمال", "Reports": "التقارير", "Account & settings": "الحساب والإعدادات", "Filter dashboard": "تصفية لوحة التحكم", "Create staff": "إنشاء حساب موظف", "Change assignment": "تغيير التعيين", "Activate / deactivate": "تفعيل / تعطيل", "Add category": "إضافة تصنيف", "Rename category": "تعديل اسم التصنيف", "Category status": "حالة التصنيف", "Create product": "إنشاء منتج", "Edit product": "تعديل المنتج", "Product status": "حالة المنتج", "List variants": "عرض المتغيرات", "Search / page products": "البحث في المنتجات", "Add variant": "إضافة متغير", "Edit variant": "تعديل المتغير", "Variant status": "حالة المتغير", "Product stock and recent movements": "رصيد المنتج والحركات الأخيرة", "Manual adjustment": "تعديل المخزون يدويًا", "Add supplier": "إضافة مورد", "Edit supplier": "تعديل المورد", "Supplier status": "حالة المورد", "Create purchase order": "إنشاء أمر شراء", "Order detail / line IDs": "تفاصيل الأمر ومعرّفات الأصناف", "Receive order": "استلام أمر الشراء", "Record sale": "تسجيل عملية بيع", "Sale detail": "تفاصيل البيع", "Request cancellation": "طلب إلغاء البيع", "Approve cancellation": "اعتماد الإلغاء", "Reject cancellation": "رفض الإلغاء", "Linked return": "مرتجع مرتبط ببيع", "Unlinked return": "مرتجع غير مرتبط ببيع", "Verify unlinked return": "التحقق من المرتجع غير المرتبط", "Inspect return": "فحص المرتجع", "Request new product": "طلب منتج جديد", "Request product edit": "طلب تعديل منتج", "Request new variant": "طلب متغير جديد", "Request variant edit": "طلب تعديل متغير", "Manager review": "مراجعة المدير", "Approve request": "اعتماد الطلب", "Reject request": "رفض الطلب", "Request transfer": "طلب تحويل", "Transfer detail": "تفاصيل التحويل", "Approve / dispatch": "اعتماد وإرسال التحويل", "Receive transfer (include zero quantities)": "استلام التحويل (بما في ذلك الكميات الصفرية)", "Cancel transfer": "إلغاء التحويل", "Reject transfer": "رفض التحويل", "Resolve shortage": "تسوية النقص", "Generate forecast": "إنشاء توقع", "Forecast detail": "تفاصيل التوقع", "Generate recommendations": "إنشاء توصيات", "Record decision": "تسجيل قرار", "Measure outcome": "قياس النتيجة", "Ask Gemini (optional service)": "اسأل Gemini (خدمة اختيارية)", "Detailed report": "تقرير تفصيلي", "Export CSV": "تصدير CSV", "View business settings": "عرض إعدادات النشاط", "Edit business settings": "تعديل إعدادات النشاط", "Edit my profile": "تعديل حسابي", "Change password": "تغيير كلمة المرور", "Variant ID": "معرّف المتغير", "Quantity": "الكمية", "Product name": "اسم المنتج", "Product code": "رمز المنتج", "Category ID": "معرّف التصنيف", "Selling price JOD": "سعر البيع (د.أ)", "Cost price JOD": "التكلفة (د.أ)", "Variant SKU": "رمز المتغير", "Size": "المقاس", "Color": "اللون", "From": "من", "To": "إلى", "Full name": "الاسم الكامل", "Email": "البريد الإلكتروني", "Role": "الدور", "Initial password": "كلمة المرور الأولية", "User ID": "معرّف المستخدم", "Name": "الاسم", "Product ID": "معرّف المنتج", "Name or code": "الاسم أو الرمز", "Page": "الصفحة", "Page size": "حجم الصفحة", "Branch ID": "معرّف الفرع", "Branch ID (optional)": "معرّف الفرع (اختياري)", "Direction": "الاتجاه", "Reason": "السبب", "Contact": "جهة الاتصال", "Phone": "الهاتف", "Address": "العنوان", "Notes": "الملاحظات", "Supplier ID": "معرّف المورد", "Unit cost JOD": "تكلفة الوحدة (د.أ)", "Order ID": "معرّف الأمر", "Purchase order line ID": "معرّف بند الشراء", "Received quantity": "الكمية المستلمة", "Sale ID": "معرّف البيع", "Request ID": "معرّف الطلب", "Original sale ID": "معرّف البيع الأصلي", "Return ID": "معرّف المرتجع", "Return item ID": "معرّف بند المرتجع", "Condition": "الحالة", "Comment": "التعليق", "Transfer ID": "معرّف التحويل", "Resolution": "التسوية", "History days (7–90)": "أيام السجل (7–90)", "Forecast days (1–90)": "أيام التوقع (1–90)", "Run ID": "معرّف التشغيل", "Forecast run ID": "معرّف تشغيل التوقع", "Recommendation ID": "معرّف التوصية", "Decision": "القرار", "Decision ID": "معرّف القرار", "Business question": "سؤال الأعمال", "Report type": "نوع التقرير", "Business name": "اسم النشاط التجاري", "Business email": "بريد النشاط التجاري", "Current password": "كلمة المرور الحالية", "New password": "كلمة المرور الجديدة", "Confirm new password": "تأكيد كلمة المرور الجديدة", "Staff": "الموظفون", "Branches (IDs)": "الفروع (المعرّفات)", "Categories": "التصنيفات", "Products": "المنتجات", "Current inventory": "المخزون الحالي", "Orders": "الطلبات", "Products / stock IDs": "معرّفات المنتجات والمخزون", "Sales": "المبيعات", "Sellable inventory": "المخزون القابل للبيع", "Cancellation requests": "طلبات الإلغاء", "Returns": "المرتجعات", "Requests": "الطلبات", "Transfers": "التحويلات", "Inventory IDs": "معرّفات المخزون", "Forecast runs": "عمليات التوقع", "Recommendations": "التوصيات", "Decisions": "القرارات", "Summary": "الملخص", "My profile": "حسابي", "Items": "الأصناف", "Add line": "إضافة بند", "Remove line": "حذف بند", "No data.": "لا توجد بيانات.", "No records.": "لا توجد سجلات.", "No records": "لا توجد سجلات", "View": "عرض", "Submit": "إرسال", "Report downloaded.": "تم تنزيل التقرير.", "Data loaded.": "تم تحميل البيانات.", "Server confirmed the request.": "أكد الخادم العملية.", "Loading…": "جارٍ التحميل…", "Connecting…": "جارٍ الاتصال…", "Operations": "العمليات", "No write operations available for this view.": "لا توجد عمليات تعديل متاحة هنا.", "Refresh data": "تحديث البيانات", "ID or quantity outside safe range": "المعرّف أو الكمية خارج النطاق المسموح", "All branches": "كل الفروع", "All categories": "كل التصنيفات", "Select category": "اختر التصنيف", "Select supplier": "اختر المورد", "Select product / variant": "اختر المنتج / المتغير", "Select purchase order": "اختر أمر شراء", "Edit": "تعديل", "Disable": "تعطيل", "Enable": "تفعيل", "Details": "التفاصيل", "Remove": "حذف", "Variants": "المتغيرات", "Last 7 days": "آخر 7 أيام", "Last 30 days": "آخر 30 يومًا", "Last 90 days": "آخر 90 يومًا", "Last 365 days": "آخر سنة", "Purchase cost JOD": "تكلفة الشراء (د.أ)", "Out of stock": "نفد المخزون", "Low stock": "مخزون منخفض", "Source branch ID": "معرّف الفرع المصدر", "Destination branch ID": "معرّف الفرع الوجهة", "Transfer item ID": "معرّف بند التحويل", "Dispatched quantity": "الكمية المرسلة", "Missing quantity": "الكمية الناقصة", "Actual quantity": "الكمية الفعلية", "Reference": "المرجع", "Return reason": "سبب المرتجع", "External reference": "المرجع الخارجي", "Comment (optional)": "التعليق (اختياري)", "Reason (optional)": "السبب (اختياري)", "Quantity (optional)": "الكمية (اختيارية)", "RETURN_TO_SOURCE": "إعادة إلى المصدر", "WRITE_OFF": "شطب", "RECEIVE": "استلام", "sales value": "قيمة المبيعات", "sales count": "عدد المبيعات", "sale count": "عدد عمليات البيع", "gross sales jod": "إجمالي المبيعات (د.أ)", "low stock count": "عدد المنتجات منخفضة المخزون", "out of stock count": "عدد المنتجات النافدة", "available qty": "الكمية المتاحة", "branch id": "معرّف الفرع", "branch name": "اسم الفرع", "product id": "معرّف المنتج", "variant id": "معرّف المتغير", "product name": "اسم المنتج", "sku": "SKU", "status": "الحالة", "id": "المعرّف", "name": "الاسم", "quantity": "الكمية", "daily sales": "المبيعات اليومية", "stock status": "حالة المخزون", "category name": "اسم التصنيف", "sale date": "تاريخ البيع", "sale reference": "مرجع البيع", "total amount": "الإجمالي", "business id": "معرّف النشاط", "role": "الدور", "email": "البريد الإلكتروني", "is active": "نشط", "user id": "معرّف المستخدم", "created at": "تاريخ الإنشاء", "updated at": "تاريخ التحديث", "items": "الأصناف", "notes": "ملاحظات", "unit cost": "تكلفة الوحدة", "selling price": "سعر البيع", "cost price": "سعر التكلفة", "expected total cost": "إجمالي التكلفة المتوقعة", "purchase reference": "مرجع الشراء", "ordered qty": "الكمية المطلوبة", "received qty": "الكمية المستلمة"});
  Object.assign(dictionary,{
  "Profile updated successfully.": "تم تحديث الملف الشخصي.",
  "Business settings saved successfully.": "تم حفظ إعدادات المؤسسة.",
  "Password updated successfully.": "تم تحديث كلمة المرور.",
  "Please provide a name and email.": "يرجى إدخال الاسم والبريد الإلكتروني.",
  "No profile changes to save.": "لا توجد تغييرات على الملف الشخصي.",
  "Permission denied.": "ليس لديك صلاحية لهذا الإجراء.",
  "Please complete the business name and email.": "يرجى إدخال اسم المؤسسة والبريد الإلكتروني.",
  "No business changes to save.": "لا توجد تغييرات على بيانات المؤسسة.",
  "New passwords do not match.": "كلمتا المرور غير متطابقتين.",
  "Account data refreshed.": "تم تحديث بيانات الحساب.",
  "Unable to save changes.": "تعذّر حفظ التغييرات.",
  "Unable to refresh.": "تعذّر تحديث البيانات.",
  "Unable to load account settings.": "تعذّر تحميل إعدادات الحساب.",
  "Invalid email or password.": "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
  "Request cancelled or timed out.": "أُلغي الطلب أو انتهت مهلته.",
  "Cannot reach the backend. Verify API base URL and CORS configuration.": "تعذر الاتصال بالخادم. تحقق من إعدادات الاتصال.",
  "Catalog actions": "إجراءات الفهرس",
  "Review and submit": "المراجعة والإرسال",
  "Approval actions": "إجراءات الموافقة",
  "Receiving and inspection": "الاستلام والفحص",
  "Transfer workflow": "إجراءات التحويل",
  "Forecast tools": "أدوات التوقع",
  "Recommendation tools": "أدوات التوصيات",
  "Outcome measurement": "قياس النتائج",
  "Category": "التصنيف",
  "Product": "المنتج",
  "Variant": "المتغير",
  "Created": "تاريخ الإنشاء",
  "Updated": "تاريخ التحديث",
  "Status": "الحالة",
  "Branch": "الفرع",
  "User": "المستخدم",
  "Request": "الطلب",
  "Return": "المرتجع",
  "Transfer": "التحويل",
  "Supplier": "المورد",
  "Recommendation": "التوصية",
  "Forecast": "التوقع",
  "Decision": "القرار",
  "Product Name": "اسم المنتج",
  "Branch Name": "اسم الفرع",
  "Product Code": "رمز المنتج",
  "Variant Name": "اسم المتغير",
  "Category Name": "اسم التصنيف",
  "Original Sale Id": "معرّف البيع الأصلي",
  "Sale Id": "معرّف البيع",
  "Request Type": "نوع الطلب",
  "Request Status": "حالة الطلب",
  "Requested By": "مقدّم الطلب",
  "Reviewed By": "المراجع",
  "Approved By": "المعتمد",
  "Requested At": "تاريخ الطلب",
  "Reviewed At": "تاريخ المراجعة",
  "Approved At": "تاريخ الموافقة",
  "Reason": "السبب",
  "Comment": "التعليق",
  "Comments": "التعليقات",
  "Manager Comment": "تعليق المدير",
  "Owner Comment": "تعليق المالك",
  "Source Branch Id": "معرّف الفرع المصدر",
  "Destination Branch Id": "معرّف الفرع الوجهة",
  "Source Branch Name": "الفرع المصدر",
  "Destination Branch Name": "الفرع الوجهة",
  "Transfer Reference": "مرجع التحويل",
  "Return Reference": "مرجع المرتجع",
  "Order Reference": "مرجع الطلب",
  "Returned At": "تاريخ الإرجاع",
  "Return Type": "نوع الإرجاع",
  "Condition": "الحالة",
  "Return Reason": "سبب الإرجاع",
  "Inspection Status": "حالة الفحص",
  "Returned Qty": "الكمية المرتجعة",
  "Inspected Qty": "الكمية المفحوصة",
  "Requested Qty": "الكمية المطلوبة",
  "Dispatched Qty": "الكمية المرسلة",
  "Missing Qty": "الكمية الناقصة",
  "Received At": "تاريخ الاستلام",
  "Dispatched At": "تاريخ الإرسال",
  "Reference": "المرجع",
  "Suggested Qty": "الكمية المقترحة",
  "Recommendation Type": "نوع التوصية",
  "Forecast Item Id": "معرّف بند التوقع",
  "History Days": "أيام السجل",
  "Forecast Days": "أيام التوقع",
  "Generated At": "تاريخ الإنشاء",
  "Forecast Date": "تاريخ التوقع",
  "Forecast Run Id": "معرّف التوقع",
  "Forecast Start": "بداية التوقع",
  "Forecast End": "نهاية التوقع",
  "Predicted Demand": "الطلب المتوقع",
  "Predicted Qty": "الكمية المتوقعة",
  "Actual Qty": "الكمية الفعلية",
  "Suggested Supplier Id": "معرّف المورد المقترح",
  "Stock Snapshot Qty": "كمية المخزون وقت التوقع",
  "Historical Sales Snapshot Qty": "المبيعات السابقة وقت التوقع",
  "Predicted Demand Snapshot Qty": "الطلب المتوقع وقت التوصية",
  "Explanation": "التفسير",
  "Decision Type": "نوع القرار",
  "Decision Status": "حالة القرار",
  "Decided At": "تاريخ القرار",
  "Decided By": "صاحب القرار",
  "Outcome": "النتيجة",
  "Measured At": "تاريخ القياس",
  "Details": "التفاصيل",
  "Unit Price": "سعر الوحدة",
  "Line Subtotal": "المجموع الفرعي",
  "External Reference": "المرجع الخارجي",
  "Manager Review": "مراجعة المدير",
  "Manager Reviewed At": "تاريخ مراجعة المدير",
  "Manager Reviewed By": "المدير المراجع",
  "Owner Reviewed At": "تاريخ مراجعة المالك",
  "Owner Reviewed By": "المالك المراجع",
  "Payload": "بيانات الطلب",
  "Id": "المعرّف",
  "Type": "النوع",
  "Default Variant": "المتغير الافتراضي",
  "Minimum Stock": "الحد الأدنى للمخزون",
  "Account status": "حالة الحساب",
  "true": "نعم",
  "false": "لا",
  "ACTIVE": "نشط",
  "INACTIVE": "غير نشط",
  "LOW": "مخزون منخفض",
  "OUT": "نفد المخزون",
  "OK": "متوفر",
  "NORMAL": "طبيعي",
  "PURCHASE": "شراء",
  "TRANSFER": "تحويل",
  "ACCEPT": "قبول",
  "REJECT": "رفض",
  "DEFER": "تأجيل",
  "PENDING_MANAGER": "بانتظار المدير",
  "PENDING_OWNER": "بانتظار المالك",
  "MANAGER_APPROVED": "وافق المدير",
  "MANAGER_REJECTED": "رفض المدير",
  "NEW_PRODUCT": "منتج جديد",
  "EDIT_PRODUCT": "تعديل منتج",
  "NEW_VARIANT": "متغير جديد",
  "EDIT_VARIANT": "تعديل متغير",
  "LINKED": "مرتبط ببيع",
  "UNLINKED": "غير مرتبط ببيع",
  "INSPECTED": "تم الفحص",
  "REQUESTED": "مطلوب",
  "DISPATCHED": "تم الإرسال",
  "PARTIAL": "جزئي",
  "RESOLVED": "تمت التسوية",
  "OPEN": "مفتوح",
  "CLOSED": "مغلق",
  "Search records": "البحث في السجلات",
  "View results": "عرض النتائج",
  "No records found.": "لا توجد سجلات.",
  "sales": "المبيعات",
  "branches": "الفروع",
  "inventory": "المخزون",
  "No data available.": "لا توجد بيانات متاحة."
});
  Object.assign(dictionary,{
    'Override selling price JOD':'سعر البيع الخاص بالمتغير (د.أ)','Override cost price JOD':'سعر التكلفة الخاص بالمتغير (د.أ)',
    'Pending':'قيد الانتظار','Approved':'تمت الموافقة','Rejected':'مرفوض','Verified':'تم التحقق','Processed':'تمت المعالجة','Partially Inspected':'تم الفحص جزئيًا',
    'Add Product':'إضافة منتج','Modify Product':'تعديل منتج','Add Variant':'إضافة متغير','Modify Variant':'تعديل متغير',
    'Requester User Id':'مقدّم الطلب','Rejection Reason':'سبب الرفض','Change Type':'نوع التغيير','Return Item Id':'بند المرتجع','Resalable Qty':'الكمية الصالحة للبيع',
    'Requested By User Id':'مقدّم الطلب','Approved By User Id':'المعتمد','Dispatched By User Id':'مسؤول الإرسال','Received By User Id':'مسؤول الاستلام',
    'Resolved Qty':'الكمية المسوّاة','Returned To Source Qty':'الكمية المعادة للمصدر','Written Off Qty':'الكمية المشطوبة','Events':'سجل الأحداث',
    'Event':'الحدث','Action':'الإجراء','Actor User Id':'المستخدم','At':'التاريخ','Timestamp':'الوقت','Changes':'التغييرات',
    'Period Start':'بداية الفترة','Period End':'نهاية الفترة','History Start':'بداية السجل','History End':'نهاية السجل','Provider':'مزوّد الخدمة','Model Name':'اسم النموذج',
    'Predicted Demand Qty':'الطلب المتوقع','Historical Net Sold Qty':'صافي الكمية المباعة سابقًا','Data Quality Status':'جودة البيانات','Daily Inputs Json':'البيانات اليومية',
    'Supporting Data Json':'البيانات الداعمة','Recommendation Snapshot Json':'التوصية وقت القرار','Decided By User Id':'صاحب القرار','Outcome Id':'معرّف النتيجة',
    'Estimated Value':'القيمة المقدّرة','Actual Value':'القيمة الفعلية','Measurement Start':'بداية القياس','Measurement End':'نهاية القياس',
    'SUFFICIENT':'كافية','INSUFFICIENT':'غير كافية','INSUFFICIENT_DATA':'بيانات غير كافية','GENERATED':'تم الإنشاء','SUCCESS':'نجاح','FAILED':'فشل','PENDING_REVIEW':'بانتظار المراجعة',
    'IN_TRANSIT':'قيد النقل','PARTIALLY_RECEIVED':'تم الاستلام جزئيًا','SHORTAGE':'عجز','RECONCILED':'تمت التسوية','PENDING_APPROVAL':'بانتظار الموافقة','READY':'جاهز',
    'Branch Id':'معرّف الفرع','Branch Name':'اسم الفرع','Minimum Stock Level':'الحد الأدنى للمخزون','Last Login At':'آخر تسجيل دخول','Description':'الوصف',
    'JOD':'د.أ','Too many login attempts. Try again later.':'محاولات دخول كثيرة. حاول مرة أخرى لاحقًا.'
  });
  Object.assign(dictionary,{
    'Product image exceeds 5 MB.':'حجم الصورة يتجاوز ٥ ميغابايت.',
    'Request body is too large.':'حجم الطلب كبير جدًا. اختر صورة لا تتجاوز ٥ ميغابايت.',
    'Invalid product image.':'اختر صورة ثابتة صالحة بصيغة JPG أو PNG أو WebP بدقة لا تزيد عن ٢٥ ميغابكسل.',
    'Invalid product data.':'بيانات المنتج غير صالحة.',
    'The product operation could not be completed.':'تعذّر حفظ المنتج. حاول مرة أخرى.',
    'The request conflicts with the current resource state.':'تعذّر الحفظ. تحقق من رمز المنتج والبيانات الحالية.'
  });
  function tr(en, ar) { return lang === 'ar' ? ar : en; }
  function label(value) { const text = String(value ?? ''); return lang === 'ar' && Object.hasOwn(dictionary, text) ? dictionary[text] : text; }
  function mark(node, en, ar) { node.dataset.en = en; node.dataset.ar = ar; node.textContent = tr(en, ar); return node; }
  function localized(node, value) { const text = String(value ?? ''); return Object.hasOwn(dictionary, text) ? mark(node, text, dictionary[text]) : (delete node.dataset.en, delete node.dataset.ar, node.textContent = text, node); }
  function root() { document.documentElement.lang = lang; document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'; }
  function refresh() {
    root();
    const ltr = document.getElementById('bootstrap-ltr'), rtl = document.getElementById('bootstrap-rtl');
    if (ltr) ltr.disabled = lang === 'ar'; if (rtl) rtl.disabled = lang === 'en';
    document.querySelectorAll('[data-en][data-ar]').forEach(n => { if (!n.children.length) n.textContent = n.dataset[lang]; });
    for (const [suffix, attr] of [['Placeholder','placeholder'],['Aria','aria-label'],['Title','title']]) {
      document.querySelectorAll(`[data-en-${suffix.toLowerCase()}][data-ar-${suffix.toLowerCase()}]`).forEach(n => n.setAttribute(attr, n.dataset[lang+suffix]));
    }
    for (const b of document.querySelectorAll('#language-button,#languageButton,#bw-live-language,#bw-sidebar-language')) {
      b.textContent = tr('العربية','English'); b.setAttribute('aria-label',tr('Switch to Arabic','التبديل إلى الإنجليزية'));
    }
    const drawer = document.getElementById('bw-sidebar-drawer');
    if (drawer) drawer.setAttribute('aria-label', tr('Navigation menu','قائمة التنقل'));
    const opener = document.getElementById('bw-sidebar-toggle');
    if (opener) opener.setAttribute('aria-label', tr('Open navigation menu','فتح قائمة التنقل'));
    if (document.body?.dataset.enTitle) document.title = tr(document.body.dataset.enTitle, document.body.dataset.arTitle);
  }
  function set(next, notify = true) {
    if (!valid(next)) return;
    lang = next; try { localStorage.setItem(storageKey, lang); } catch (_) {}
    refresh(); revealCurrent(); if (notify) for (const fn of callbacks) fn(lang);
  }
  function bind(button, callback = () => {}) {
    callbacks.add(callback); if (button) button.onclick = () => set(lang === 'ar' ? 'en' : 'ar'); refresh();
    return () => lang;
  }
  const links = [
    ['Dashboard','لوحة التحكم','/pages/dashboard.html'],['Products','المنتجات','/pages/products.html'],['Categories & variants','التصنيفات والمتغيرات','/pages/product-variants.html'],['Product details','تفاصيل المنتج','/pages/product-details.html'],['Inventory','المخزون','/pages/inventory-movements.html'],['Point of sale','نقطة البيع','/pages/sales-pos.html'],['Sales history','سجل المبيعات','/pages/sales-history.html'],['Returns','المرتجعات','/pages/returns-inspection.html'],['Product approvals','الموافقات','/pages/product-approval-requests.html'],['Sale approvals','إلغاء المبيعات','/pages/sales-cancellation-approvals.html'],['Branches','الفروع','/pages/branches.html','owner'],['Users','المستخدمون','/pages/users.html','owner'],['Suppliers','الموردون','/pages/suppliers.html','manager'],['Purchases','المشتريات','/pages/purchase-orders.html','manager'],['Receiving','الاستلام','/pages/purchase-receiving.html','manager'],['Transfers','التحويلات','/pages/stock-transfers.html','manager'],['Forecasts','التوقعات','/pages/demand-forecasting.html','manager'],['Recommendations','التوصيات','/pages/replenishment-recommendations.html','manager'],['AI decisions','قرارات الذكاء الاصطناعي','/pages/ai-decision-log.html','manager'],['Assistant','المساعد','/pages/ai-business-assistant.html','manager'],['Reports','التقارير','/pages/reports.html','manager'],['My role','دوري وصلاحياتي','/pages/role-access.html'],['Settings','الإعدادات','/pages/settings.html']
  ];
  const svgNS='http://www.w3.org/2000/svg';
  function svg(tag,attrs,parent){
    const node=document.createElementNS(svgNS,tag);
    for(const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
    if(parent) parent.append(node);
    return node;
  }
  const box='M12 2 2 7v10l10 5 10-5V7L12 2ZM2 7l10 5 10-5M12 12v10M7 4.5l10 5';
  const bars='M3 3v18h18M8 16v-4m5 4V5m5 11V9';
  const sparkle='M10 2Q10 11 1 12Q10 13 10 22Q11 13 20 12Q11 11 10 2ZM19 2v6m-3-3h6';
  const paths={
    dashboard:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
    products:box,'product-variants':'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 17h7m-3.5-3.5v7',
    'product-details':'M4 3h16v18H4ZM8 8h8m-8 4h8m-8 4h4',
    'inventory-movements':'M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
    'sales-pos':'M2 4h3l3 12h11l3-9H6M9 20h1m8 0h1',
    'sales-history':'M3 12a9 9 0 1 1 3 7M3 5v7h6m3-5v6l4 2',
    'returns-inspection':'M9 4 3 10l6 6M3 10h12a5 5 0 0 1 0 10h-3',
    branches:'M4 21V4h11v17m0-12h5v12M2 21h20M8 8h3m-3 4h3m-3 4h3',
    users:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 7 0 0 1 16 0',
    'stock-transfers':'M3 7h18l-5-5m5 15H3l5 5',
    'purchase-orders':'M5 7h14l2 14H3ZM9 9V5a3 3 0 0 1 6 0v4',
    'demand-forecasting':'M2 18l7-7 4 4 9-11m-7 0h7v7',
    reports:bars,'ai-business-assistant':sparkle,'replenishment-recommendations':sparkle,
    settings:'M3 6h5m4 0h9M3 18h11m4 0h3M10 3v6m6 6v6M3 12h18',
    'role-access':'M12 2 3 6v6q0 6 9 10 9-4 9-10V6ZM8 12l3 3 5-6'
  };
  function icon(d){
    const node=svg('svg',{viewBox:'0 0 24 24',class:'icon',fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':true});
    svg('path',{d},node);
    return node;
  }
  function revealCurrent() {
    const link = document.querySelector('#bw-sidebar-drawer[open] a[aria-current="page"]');
    if (!link) return;
    const menu = link.parentElement;
    const item = link.getBoundingClientRect(), bounds = menu.getBoundingClientRect();
    if (item.top < bounds.top + 8) menu.scrollTop += item.top - bounds.top - 8;
    else if (item.bottom > bounds.bottom - 8) menu.scrollTop += item.bottom - bounds.bottom + 8;
  }
  function badge(state){
    const tone=/^(Active|COMPLETED|Completed|RECEIVED|OK|NORMAL|ok|APPROVED)$/.test(state)?'good':
      /^(LOW|low|PENDING|PARTIALLY_RECEIVED)$/.test(state)?'warn':
      /^(OUT|out|REJECTED|Cancelled|CANCELLED)$/.test(state)?'bad':'neutral';
    const span=document.createElement('span');
    span.className='bw-pill '+tone;
    return localized(span,state);
  }
  document.addEventListener('DOMContentLoaded',()=>{
    if(!document.body.classList.contains('bw-green'))return;
    document.querySelectorAll('.stat-icon,.cart-icon,.report-icon,.assistant-icon').forEach((el,i)=>{
      const d=el.matches('.cart-icon')?paths['sales-pos']:el.matches('.assistant-icon')?sparkle:el.matches('.report-icon')?bars:[box,'M3 12l6 6L21 5','M8 5v14M16 5v14'][i%3];
      el.replaceChildren(icon(d));
    });
  });
  function activeNav() {
    const current = location.pathname.split('/').pop();
    document.querySelectorAll('#bw-native-nav a[data-route]').forEach(a => {
      if (a.dataset.route.slice(1) === current) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current');
    });
    revealCurrent();
  }
  function nav(me, api, onError) {
    const host = document.getElementById('bw-native-nav'); if (!host) return;
    host.replaceChildren();
    const wide = window.matchMedia('(min-width: 1024px)');
    host.setAttribute('aria-label', 'BranchWise');
    document.body.classList.add('bw-sidebar-ready');
    const rail = document.createElement('div'); rail.className = 'bw-nav-rail';
    const opener = document.createElement('button'); opener.id = 'bw-sidebar-toggle'; opener.type = 'button';
    opener.setAttribute('aria-controls', 'bw-sidebar-drawer'); opener.setAttribute('aria-expanded', 'false');
    opener.setAttribute('aria-haspopup', 'dialog');
    const hamburger = document.createElement('span'); hamburger.className = 'bw-hamburger'; hamburger.setAttribute('aria-hidden','true');
    for(let i = 0; i < 3; i++) hamburger.append(document.createElement('span'));
    opener.append(hamburger); rail.append(opener);
    const markBrand = document.createElement('a'); markBrand.href = '/pages/dashboard.html'; markBrand.className = 'bw-rail-brand'; markBrand.setAttribute('aria-label','BranchWise'); const railLogo = document.createElement('img'); railLogo.src = '/assets/branchwise-icon.svg'; railLogo.alt = ''; markBrand.append(railLogo); rail.append(markBrand);
    const drawer = document.createElement('dialog'); drawer.id = 'bw-sidebar-drawer'; drawer.className = 'bw-nav-drawer';
    const top = document.createElement('div'); top.className = 'bw-nav-top';
    const brand = document.createElement('a'); brand.href = '/pages/dashboard.html'; brand.className = 'bw-brand'; const brandLogo = document.createElement('img'); brandLogo.src = '/assets/branchwise-icon.svg'; brandLogo.alt = ''; brandLogo.className = 'bw-brand-logo'; brand.append(brandLogo, document.createTextNode('BranchWise')); top.append(brand);
    const close = mark(document.createElement('button'),'Close','إغلاق'); close.type = 'button'; close.className = 'bw-nav-close'; top.append(close);
    const identity = document.createElement('div'); identity.className = 'bw-identity'; identity.append(document.createTextNode(`${me.name} · `), localized(document.createElement('span'), me.role));
    const menu = document.createElement('div'); menu.className = 'bw-nav-menu';
    for (const [en, ar, href, scope] of links) {
      if (scope === 'owner' && me.role !== 'Owner' || scope === 'manager' && me.role === 'Employee') continue;
      const a = document.createElement('a');
      a.append(icon(paths[href.slice(1,-5)] || 'M4 3h16v18H4ZM8 12l3 3 5-6'), mark(document.createElement('span'),en,ar)); a.href = href; a.dataset.route = href;
      a.addEventListener('click', () => { if(drawer.matches(':modal')) drawer.close(); }); menu.append(a);
    }
    const footer = document.createElement('div'); footer.className = 'bw-nav-footer';
    const toggle = document.createElement('button'); toggle.type = 'button'; toggle.id = 'bw-sidebar-language';
    // Use shared setter so page-specific translations and language preference still update.
    toggle.onclick = () => set(lang === 'ar' ? 'en' : 'ar'); footer.append(toggle);
    const out = mark(document.createElement('button'),'Sign out','تسجيل الخروج'); out.type = 'button'; out.onclick = async () => { try { await api.auth.logout(); location.replace('/index.html'); } catch (e) { if (drawer.matches(':modal')) drawer.close(); onError(e); } }; footer.append(out);
    drawer.append(top,identity,menu,footer); host.append(rail,drawer);
    const preference = 'branchwise.sidebar.collapsed';
    let collapsed = false;
    try { collapsed = sessionStorage.getItem(preference) === '1'; } catch (_) {}
    function layout() {
      const pinned = wide.matches && !collapsed;
      if (drawer.matches(':modal')) drawer.close();
      document.body.classList.toggle('bw-sidebar-pinned', pinned);
      // Opening without showModal keeps the page interactive and avoids stealing focus.
      drawer.open = pinned;
      opener.setAttribute('aria-expanded', String(pinned));
      if (pinned) revealCurrent();
    }
    function setCollapsed(value) {
      collapsed = value;
      try { sessionStorage.setItem(preference, value ? '1' : '0'); } catch (_) {}
      layout();
      (value ? opener : close).focus({preventScroll:true});
    }
    opener.onclick = () => {
      if (wide.matches) return setCollapsed(false);
      if (drawer.open) return;
      drawer.showModal();
      opener.setAttribute('aria-expanded','true');
      close.focus({preventScroll:true});
      revealCurrent();
    };
    close.onclick = () => wide.matches ? setCollapsed(true) : drawer.close();
    drawer.addEventListener('close', () => {
      if (drawer.open) return;
      opener.setAttribute('aria-expanded','false');
      opener.focus({preventScroll:true});
    });
    wide.addEventListener('change', layout);
    new ResizeObserver(revealCurrent).observe(menu);
    layout();
    drawer.addEventListener('click', e => { if(e.target !== drawer) return; const r = drawer.getBoundingClientRect(); if(e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) drawer.close(); });
    refresh(); activeNav();
  }
  root();
  document.addEventListener('DOMContentLoaded',refresh);
  window.addEventListener('hashchange',activeNav);
  window.addEventListener('pageshow', () => { try { const v = localStorage.getItem(storageKey); if (valid(v) && v !== lang) set(v); } catch (_) {} });
  window.addEventListener('storage', e => { if (e.key === storageKey && valid(e.newValue) && e.newValue !== lang) set(e.newValue); });
  return {get:()=>lang,tr,label,mark,localized,refresh,set,bind,icon,svg,badge,onChange:fn=>callbacks.add(fn),dictionary,nav};
})();
