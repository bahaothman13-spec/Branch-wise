# BranchWise

مشروع إدارة الفروع والمخزون والمبيعات. البداية الأساسية هي `frontend/index.html`.
الواجهة والـAPI يعملان من نفس عنوان Flask.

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
│   ├── requirements.txt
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

يتطلب Python 3.11 أو أحدث وMySQL محليًا. يحتاج فحص JavaScript إلى Node.js.
نفّذ من جذر المشروع:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

عدّل `backend/.env` ببيانات MySQL المحلية. الإعدادات المدعومة حاليًا:
`DB_NAME=branchwise` و`APP_ENV=development`. ولّد قيمة `SECRET_KEY` وضعها في الملف:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

ملف SQL مخصص لقاعدة جديدة فارغة؛ راجع [ملاحظات قاعدة البيانات](database/README.md)
قبل استيراده. ثم شغّل:

```powershell
.\.venv\Scripts\python.exe backend\run.py
```

أو افتح `RUN_WEB.cmd`، ثم افتح <http://127.0.0.1:5000/>.
افتح الواجهة من Flask، لأن الطلبات والجلسات تعتمد على عنوان الباك نفسه.
المسارات الأساسية هي `/index.html` و`/pages/dashboard.html` وغيرها.
الروابط القديمة مثل `/dashboard.html` و`/api/ui/dashboard.html` تتحول للمسار الجديد.

## التحقق قبل الرفع

```powershell
.\.venv\Scripts\python.exe scripts\check_project.py
# بعد ضبط backend/.env، فحص اتصال قراءة فقط:
.\.venv\Scripts\python.exe scripts\check_project.py --database
```

ترتيب المصدر وفحوص الربط مكتملة. **نسخة الإنتاج تحتاج أعمالًا إضافية قبل الرفع**؛
راجع [حالة الجاهزية](docs/READINESS.md) و[شرح الربط](docs/ARCHITECTURE.md).
ملفات `.env` وبيئة Python وصور المنتجات الخاصة مستثناة من Git.

