import 'package:flutter/material.dart';
import 'package:nova_ai/theme/app_theme.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});
  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> {
  @override
  void initState() {
    super.initState();
    Future.delayed(const Duration(seconds: 2), () {
      if (mounted) Navigator.pushReplacementNamed(context, '/login');
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.novaObsidian,
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Image.asset('assets/nova_logo.png', width: 120, height: 120),
            const SizedBox(height: 24),
            const Text('NOVA AI', style: TextStyle(fontSize: 32, fontWeight: FontWeight.w800, letterSpacing: 2, color: Colors.white)),
            const SizedBox(height: 8),
            const Text('Ultimate AI Business Platform', style: TextStyle(fontSize: 16, color: Color(0xFF94A3B8))),
            const SizedBox(height: 32),
            const SizedBox(width: 28, height: 28, child: CircularProgressIndicator(color: AppTheme.novaPrimary, strokeWidth: 3)),
          ],
        ),
      ),
    );
  }
}
