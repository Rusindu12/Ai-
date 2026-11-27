import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/theme/app_theme.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final u = auth.user;
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('Profile')),
      body: Center(
        child: Column(
          children: [
            const SizedBox(height: 40),
            CircleAvatar(radius: 48, backgroundColor: AppTheme.novaPrimary, child: Text((u?.fullName.isNotEmpty == true ? u!.fullName[0] : 'U').toUpperCase(), style: const TextStyle(fontSize: 34, color: Colors.white))),
            const SizedBox(height: 16),
            Text(u?.fullName ?? 'User', style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text(u?.email ?? '', style: TextStyle(color: Colors.grey.shade600)),
            const SizedBox(height: 24),
            _row(Icons.credit_card, 'Credits', '${u?.credits ?? 0}'),
            _row(Icons.work, 'Role', (u?.role ?? 'user').toUpperCase()),
            _row(Icons.info, 'Status', u?.isActive == true ? 'Active' : 'Inactive'),
            const SizedBox(height: 30),
            SizedBox(width: double.infinity - 40, child: ElevatedButton(onPressed: () {}, child: const Text('Edit Profile'))),
          ],
        ),
      ),
    );
  }

  Widget _row(IconData icon, String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 10),
      child: Row(
        children: [
          Icon(icon, color: AppTheme.novaPrimary, size: 20),
          const SizedBox(width: 12),
          Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
          const Spacer(),
          Text(value),
        ],
      ),
    );
  }
}
