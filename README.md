# BranchWise

مشروع إدارة الفروع والمخزون والمبيعات. البداية الأساسية هي `frontend/index.html`.
الفرونت يعمل مستقلًا على Vercel، والـAPI على Render، وقاعدة MySQL على Aiven.
Vercel يمرّر `/api` إلى Render حتى تبقى الجلسات وCSRF متوافقة في المتصفح.

## هيكل المشروع

```text
Branch-wise/
├── frontend/
│   ├── index.html               # صفحة البداية وتسجيل الدخول
│   ├── login.html               # توافق مع رابط الدخول القديم
│   ├── pages/                   # 24 صفحة مستقلة لوحدات النظام
│   └── assets/
│       ├── css/core/            # تنسيق مشترك
│       ├── css/pages/           # تنسيق الصفحات
│       ├── js/core/             # عميل API واللغة والأدوات المشتركة
│       ├── js/pages/            # ملف سلوك لكل صفحة
│       └── branchwise-icon.svg
├── backend/
│   ├── run.py                   # أمر التشغيل الأساسي
│   ├── wsgi.py                  # تشغيل API على Render
│   ├── requirements.txt
│   ├── requirements-production.txt
│   ├── .env.example
│   ├── dev/                     # أوامر التطوير السابقة
│   └── src/
│       ├── application.py       # تجميع التطبيق الكامل
│       ├── app.py               # إنشاء API وإعدادات الأمان
│       ├── integrations.py      # تركيب مستودعات MySQL والوحدات
│       ├── web.py               # تقديم الواجهة والملفات العامة
│       ├── api/
│       │   ├── routes/          # مسارات المصادقة والفروع والمنتجات وغيرها
│       │   └── mysql/           # مسارات العمليات والتقارير الخاصة بـMySQL
│       ├── config/              # اتصال قاعدة البيانات وتحميل الإعدادات
│       ├── core/                # الجلسات والصلاحيات والتحقق والاستجابات
│       ├── rules/               # قواعد الأعمال
│       ├── repositories/
│       │   ├── contracts.py     # عقود التخزين
│       │   └── mysql/           # محولات التخزين الفعلية
│       ├── services/            # خدمات مثل حفظ صور المنتجات
│       └── modules/             # الشراء والتوقعات والتقارير والذكاء الاصطناعي
├── database/                    # مخطط SQL وملاحظات الاستيراد
├── docs/                        # البنية وحالة الجاهزية
├── scripts/check_project.py     # فحص المشروع
├── tests/                       # فحوص الربط والصفحات والجلسات
├── pytest.ini
└── RUN_WEB.cmd
```

## التشغيل المحلي

يتطلب Python 3.11 أو أحدث وMySQL. يحتاج فحص JavaScript إلى Node.js.
نفّذ من جذر المشروع:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

عدّل `backend/.env` ببيانات MySQL واسم قاعدة البيانات الفعلي، مع
`APP_ENV=development` و`SESSION_COOKIE_SECURE=False` محليًا.
ولّد قيمة `SECRET_KEY` وضعها في الملف:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

ملف SQL مخصص لقاعدة جديدة فارغة؛ راجع [ملاحظات قاعدة البيانات](database/README.md)
قبل استيراده. ثم شغّل:

```powershell
.\.venv\Scripts\python.exe backend\run.py
```

هذا يشغّل الـAPI فقط: <http://127.0.0.1:5000/api/health>.
في نافذة ثانية شغّل الفرونت:

```powershell
.\.venv\Scripts\python.exe scripts\serve_frontend.py
```

افتح <http://127.0.0.1:5500/>. الطلبات تمر من `/api` إلى الباك على 5000.
لا يكفي Live Server لطلبات API لأنه لا يقدم هذا الـproxy.

## التحقق قبل الرفع

```powershell
.\.venv\Scripts\python.exe scripts\check_project.py
# بعد ضبط backend/.env، فحص اتصال قراءة فقط:
.\.venv\Scripts\python.exe scripts\check_project.py --database
# تدقيق SQL قراءة فقط عبر EXPLAIN:
.\.venv\Scripts\python.exe scripts\audit_database.py
```

راجع [خطوات النشر المنفصل](docs/DEPLOYMENT.md) و[تقرير تدقيق قاعدة البيانات](docs/DATABASE_AUDIT.md).
يلزم وضع رابط Render الفعلي في `frontend/vercel.json`؛ الوجهة الحالية `.invalid` مؤقتة.
لم يتم رفع أو استيراد شيء على خدماتك الخارجية.
ملفات `.env` وبيئة Python وصور المنتجات الخاصة مستثناة من Git.

