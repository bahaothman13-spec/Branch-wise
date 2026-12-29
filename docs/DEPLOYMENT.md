# النشر المنفصل: Vercel + Render + Aiven

لم يتم النشر إلى أي حساب. أدخل عناوين خدماتك وبيانات الاتصال قبل النشر.

## Aiven — MySQL

استخدم قاعدة فارغة، مثل `defaultdb`، واحصل من Aiven على المضيف والمنفذ
والمستخدم وكلمة المرور واسم القاعدة وشهادة `ca.pem`.
المخطط لا يفرض اسم قاعدة ولا ينفذ `CREATE DATABASE` أو `USE`.

اتصل بالقاعدة المطلوبة عبر MySQL CLI:

```powershell
mysql --host=YOUR_AIVEN_HOST --port=YOUR_AIVEN_PORT --user=YOUR_USER --password --ssl-mode=VERIFY_IDENTITY --ssl-ca=C:/path/to/ca.pem defaultdb
```

ثم داخل عميل MySQL:

```sql
source C:/path/to/Branch-wise/database/BranchWise_Database.sql;
SHOW TABLES;
```

الملف الكامل لإنشاء قاعدة جديدة فارغة فقط: 37 جدولًا و8 triggers.
لا تعد استيراده فوق بيانات موجودة. لقاعدة أنشئت بالمخطط السابق، راجع نسختها
وأضف فقط `database/migrations/001_login_rate_limits.sql` مرة واحدة.
حساب الاستيراد يحتاج صلاحيات إنشاء الجداول والعلاقات والـtriggers. استخدم
بعد الاستيراد مستخدم تطبيق بصلاحيات قراءة وكتابة مناسبة دون إدارة المخطط.

## Render — API فقط

استخدم `render.yaml` من جذر المستودع، أو أنشئ Web Service يدويًا:

| الإعداد | القيمة |
|---|---|
| Root Directory | `backend` |
| Runtime | Python |
| Build Command | `pip install -r requirements-production.txt` |
| Start Command | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 2 --timeout 90` |
| Health Check | `/api/health` |

متغيرات البيئة:

```dotenv
APP_ENV=production
FLASK_DEBUG=False
SESSION_COOKIE_SECURE=True
SECRET_KEY=YOUR_RANDOM_SECRET_AT_LEAST_32_BYTES
DB_HOST=YOUR_AIVEN_HOST
DB_PORT=YOUR_AIVEN_PORT
DB_USER=YOUR_APPLICATION_USER
DB_PASSWORD=YOUR_DATABASE_PASSWORD
DB_NAME=defaultdb
DB_SSL_CA=/etc/secrets/ca.pem
UPLOAD_ROOT=/var/data/products
```

أضف شهادة Aiven باسم `ca.pem` كـSecret File في Render. التحقق من الشهادة
واسم المضيف إلزامي في الإنتاج. لا ينشئ التطبيق جداول عند تشغيله.
`DATABASE_URL` يأخذ الأولوية على `DB_*` إن كان مضبوطًا؛ احذف أي URL قديم لا تستخدمه.

صور المنتجات تحتاج تخزينًا مستمرًا. `render.yaml` يعرّف قرصًا على `/var/data`،
وهذا يحتاج خطة تدعم الأقراص المستمرة. احتفظ بالأسرار والشهادات خارج Git والفرونت.

`/api/health` يفحص حياة التطبيق فقط؛ تدقيق قاعدة البيانات أو الدخول التجريبي
بعد النشر مطلوب للتحقق من إعدادات Aiven الفعلية.

## Vercel — الفرونت فقط

أنشئ مشروعًا مستقلًا من المستودع نفسه:

| الإعداد | القيمة |
|---|---|
| Root Directory | `frontend` |
| Framework Preset | Other |
| Build Command | فارغ |
| Output Directory | `.` |

عدّل الوجهة الوحيدة في `frontend/vercel.json` إلى رابط خدمتك الحقيقي من Render:

```json
"destination": "https://YOUR-ACTUAL-RENDER-SERVICE.onrender.com/api/:path*"
```

أبقِ `/api/:path*` كما هي. الوجهة الحالية `.invalid` مؤقتة ولا تتصل بخدمة فعلية.
لا تضع أسرار MySQL أو AI أو `SECRET_KEY` في Vercel أو ملفات JavaScript.

Vercel يقدم الواجهة ويمرر `/api` إلى Render دون نقل المتصفح إلى دومين آخر.
كوكي الجلسة يبقى HttpOnly، ويقرأ الفرونت كوكي CSRF من دومينه ويرسلها في
`X-CSRF-Token`. إعدادات التخزين المؤقت للـAPI هي `no-store`.

بعد النشر: افحص `/api/health` من رابط Vercel، ثم جرّب التسجيل والدخول وإنشاء
فرع وطلب حفظ. هذا يؤكد عناوين الخدمات والشهادة والـproxy فعليًا.

## المصادر الرسمية

- [Render: نشر Flask باستخدام Gunicorn](https://render.com/docs/deploy-flask)
- [Vercel: تمرير الطلبات لخدمة خارجية](https://vercel.com/docs/routing/rewrites)
- [Aiven: شهادات TLS والتحقق من المضيف](https://aiven.io/docs/platform/concepts/tls-ssl-certificates)
- [Aiven: صلاحيات مستخدمي MySQL](https://aiven.io/docs/products/mysql/howto/manage-service-users)
- [MySQL Connector/Python: إعدادات الاتصال وSSL](https://dev.mysql.com/doc/connector-python/en/connector-python-connectargs.html)
