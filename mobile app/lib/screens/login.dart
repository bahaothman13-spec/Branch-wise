import 'package:flutter/material.dart';
import '../services/api.dart';

class LoginScreen extends StatefulWidget {
  final Api api;
  final ValueChanged<Map<String, dynamic>> onLogin;
  const LoginScreen({super.key, required this.api, required this.onLogin});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final form = GlobalKey<FormState>();
  final email = TextEditingController(), password = TextEditingController();
  final name = TextEditingController(), business = TextEditingController();
  bool register = false, busy = false, hidden = true;
  String? error;
  @override
  void dispose() {
    for (final c in [email, password, name, business]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> submit() async {
    if (!form.currentState!.validate()) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (register) {
        await widget.api.post('/auth/register', {
          'owner_name': name.text.trim(),
          'business_name': business.text.trim(),
          'email': email.text.trim(),
          'password': password.text,
        });
      }
      await widget.api.post('/auth/login', {
        'email': email.text.trim(),
        'password': password.text,
      });
      final result = await widget.api.get('/users/me');
      if (mounted) widget.onLogin(Map<String, dynamic>.from(result['data']));
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget field(
    TextEditingController c,
    String label, {
    bool secret = false,
    bool mail = false,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: TextFormField(
      controller: c,
      enabled: !busy,
      obscureText: secret && hidden,
      keyboardType: mail ? TextInputType.emailAddress : TextInputType.text,
      autocorrect: !secret && !mail,
      decoration: InputDecoration(
        labelText: label,
        suffixIcon: secret
            ? IconButton(
                tooltip: 'إظهار أو إخفاء كلمة المرور',
                onPressed: () => setState(() => hidden = !hidden),
                icon: Icon(
                  hidden
                      ? Icons.visibility_outlined
                      : Icons.visibility_off_outlined,
                ),
              )
            : null,
      ),
      validator: (v) {
        if (v == null || v.trim().isEmpty) return 'هذا الحقل مطلوب';
        if (mail && !RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(v.trim())) {
          return 'أدخل بريدًا صالحًا';
        }
        if (secret && register && v.length < 8) {
          return 'استخدم 8 أحرف على الأقل';
        }
        return null;
      },
    ),
  );
  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: Form(
              key: form,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Image.asset(
                    'assets/branchwise-icon.png',
                    height: 80,
                    semanticLabel: 'BranchWise',
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'BranchWise',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: 32,
                      fontWeight: FontWeight.bold,
                      color: Color(0xFF397C78),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    register
                        ? 'أنشئ حسابك وابدأ إدارة نشاطك'
                        : 'أهلًا بك، سجّل الدخول لإدارة فروعك',
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 32),
                  if (register) ...[
                    field(name, 'اسم المالك'),
                    field(business, 'اسم النشاط التجاري'),
                  ],
                  field(email, 'البريد الإلكتروني', mail: true),
                  field(password, 'كلمة المرور', secret: true),
                  if (error != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 16),
                      child: Text(
                        error!,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  FilledButton(
                    onPressed: busy ? null : submit,
                    child: busy
                        ? const SizedBox(
                            width: 22,
                            height: 22,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Text(
                            register ? 'إنشاء الحساب والدخول' : 'تسجيل الدخول',
                          ),
                  ),
                  TextButton(
                    onPressed: busy
                        ? null
                        : () => setState(() {
                            register = !register;
                            error = null;
                          }),
                    child: Text(
                      register
                          ? 'لديك حساب؟ تسجيل الدخول'
                          : 'ليس لديك حساب؟ إنشاء حساب',
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
