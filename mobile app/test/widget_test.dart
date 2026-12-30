import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:branchwise_mobile/main.dart';

void main() {
  testWidgets(
    'Arabic login validates required fields and switches to registration',
    (tester) async {
      await tester.pumpWidget(const BranchWiseApp());
      await tester.pumpAndSettle();
      expect(find.text('BranchWise'), findsOneWidget);
      await tester.tap(find.widgetWithText(FilledButton, 'تسجيل الدخول'));
      await tester.pumpAndSettle();
      expect(find.text('هذا الحقل مطلوب'), findsNWidgets(2));
      await tester.tap(find.text('ليس لديك حساب؟ إنشاء حساب'));
      await tester.pumpAndSettle();
      expect(find.text('اسم النشاط التجاري'), findsOneWidget);
      expect(find.text('اسم المالك'), findsOneWidget);
    },
  );
}
