# ربط الواجهة بالباك

`/` و`/index.html` يعرضان `frontend/index.html` مباشرة. بقية صفحات الميزات
داخل `frontend/pages/` وتُعرض عبر `/pages/<name>.html`.
تستخدم الصفحات `../assets`، وتستخدم صفحة البداية `assets`.
عميل API المشترك في `assets/js/core/api-client.js` يطلب `/api` من المضيف نفسه.
ملفات CSS وJavaScript المشتركة في `assets/css/core` و`assets/js/core`، وملفات
كل صفحة في `assets/css/pages` و`assets/js/pages`.

`backend/run.py` و`backend/wsgi.py` يستدعيان المصنع في `src/application.py`، ثم:

1. ينشئ API وإعدادات الأمان عبر `src/app.py`.
2. يربط التخزين ومسارات الميزات عبر `src/integrations.py`.
3. يبقى API فقط افتراضيًا؛ تقديم الواجهة عبر `src/web.py` خيار صريح للفحوص والتوافق المحلي.

Vercel ينشر `frontend` فقط، وRender ينشر `backend` فقط. طلبات المتصفح إلى
`/api/...` تُمرّر إلى Render بنفس المسار. للتطوير، `scripts/serve_frontend.py`
يقدم نفس الفصل والـproxy على منفذ 5500. كوكي الجلسة تُستخدم على دومين الفرونت
عبر هذا الـproxy، فلا نعتمد على كوكيز طرف ثالث أو فتح CORS لدومينات عشوائية.

`src/api/routes` يفحص الهوية والصلاحيات والمدخلات. `src/rules` يحفظ قواعد
الأعمال. `src/repositories/mysql` ينفذ التخزين وفق العقود في `contracts.py`.
المسارات الخاصة بعمليات MySQL موجودة في `src/api/mysql`، والخدمات الإضافية
للشراء والتوقعات والتقارير موجودة في `src/modules`.
جميع الاستيرادات الداخلية تستخدم حزمة `src` بدل تعديل مسار Python وقت التشغيل.

كوكي الجلسة يبقى `HttpOnly` ومساره `/api`. كوكي CSRF المقروء مساره `/` حتى
تقرأه الصفحات؛ تسجيل الدخول والخروج يمسحان النطاق القديم `/api` لتفادي التعارض.
طلبات API تحتفظ بسياسة CSP المشددة، بينما HTML يأخذ سياسة تسمح بموارد الواجهة.

المسارات العامة تعرض صفحات الواجهة وموارد `frontend/assets` فقط. لا تعرض SQL
أو إعدادات الباك أو `.env`. حماية البيانات والصلاحيات تُنفّذ على API.

ملفات `backend/dev` تحفظ أوامر التطوير القديمة؛ يمكن تشغيلها من `backend`
باستخدام `python -m dev.run_web_dev`. الأمر الأساسي من الجذر هو `python backend/run.py`.

