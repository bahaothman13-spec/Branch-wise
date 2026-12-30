import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'services/api.dart';
import 'screens/home.dart';
import 'screens/login.dart';

void main() => runApp(const BranchWiseApp());

class BranchWiseApp extends StatefulWidget {
  const BranchWiseApp({super.key});
  @override
  State<BranchWiseApp> createState() => _BranchWiseAppState();
}

class _BranchWiseAppState extends State<BranchWiseApp> {
  final api = Api();
  Map<String, dynamic>? me;
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'BranchWise',
    debugShowCheckedModeBanner: false,
    locale: const Locale('ar'),
    supportedLocales: const [Locale('ar'), Locale('en')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF397C78)),
      scaffoldBackgroundColor: const Color(0xFFF7F7F2),
      appBarTheme: const AppBarTheme(backgroundColor: Color(0xFFF7F7F2)),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: const Color(0xFF397C78),
          minimumSize: const Size(0, 50),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      cardTheme: CardThemeData(
        color: Colors.white,
        elevation: 0,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    home: me == null
        ? LoginScreen(api: api, onLogin: (user) => setState(() => me = user))
        : HomeScreen(
            api: api,
            me: me!,
            onLogout: () {
              api.clearSession();
              setState(() => me = null);
            },
          ),
  );
}
