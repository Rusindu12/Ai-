import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/theme/app_theme.dart';

class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _pass = TextEditingController();
  bool _loading = false;

  Future<void> _submit() async {
    final auth = context.read<AuthProvider>();
    setState(() => _loading = true);
    final ok = await auth.register(_name.text.trim(), _email.text.trim(), _pass.text.trim());
    setState(() => _loading = false);
    if (!ok && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(auth.error ?? 'Registration failed')));
    } else if (mounted) {
      Navigator.pushReplacementNamed(context, '/dashboard');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Image.asset('assets/nova_logo.png', width: 96, height: 96),
              const SizedBox(height: 16),
              const Text('NOVA AI', style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: AppTheme.novaPrimary, letterSpacing: 1)),
              const Text('Create your account', style: TextStyle(fontSize: 16, color: Colors.grey)),
              const SizedBox(height: 32),
              _input('Full Name', Icons.person_outline, _name, false),
              const SizedBox(height: 16),
              _input('Email', Icons.email_outlined, _email, false),
              const SizedBox(height: 16),
              _input('Password', Icons.lock_outline, _pass, true),
              const SizedBox(height: 26),
              SizedBox(
                width: double.infinity,
                height: 52,
                child: ElevatedButton(
                  onPressed: _loading ? null : _submit,
                  child: _loading ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)) : const Text('Create account', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                ),
              ),
              const SizedBox(height: 20),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Text('Already have an account? ', style: TextStyle(color: Colors.grey)),
                  TextButton(onPressed: () => Navigator.pop(context), child: const Text('Sign in', style: TextStyle(color: AppTheme.novaPrimary, fontWeight: FontWeight.bold))),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _input(String label, IconData icon, TextEditingController c, bool secret) {
    return TextField(
      controller: c,
      obscureText: secret,
      decoration: InputDecoration(
        labelText: label,
        prefixIcon: Icon(icon, color: Colors.grey),
        filled: true,
        fillColor: Theme.of(context).brightness == Brightness.dark ? const Color(0xFF111827) : Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      ),
    );
  }
}
