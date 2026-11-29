import 'package:flutter/material.dart';
import 'package:nova_ai/theme/app_theme.dart';
import 'package:nova_ai/main.dart';
import 'package:nova_ai/services/api_service.dart';
import 'package:nova_ai/router.dart';

class AdminScreen extends StatefulWidget {
  const AdminScreen({super.key});
  @override
  State<AdminScreen> createState() => _AdminScreenState();
}

class _AdminScreenState extends State<AdminScreen> {
  Map? _dashboard;
  List _users = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final auth = AppProvider.of(context).auth;
    try {
      final [dash, us] = await Future.wait([
        ApiService.get('/admin/finance/dashboard', token: auth.token),
        ApiService.get('/admin/users', token: auth.token),
      ]);
      setState(() {
        _dashboard = dash;
        _users = (us['users'] ?? us ?? <Map>[]) as List;
      });
    } catch (_) {}
    setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('Admin Dashboard')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Platform Overview', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 12),
            Row(
              children: [
                _stat('Users', '${_dashboard?['total_users'] ?? _users.length}', Icons.people),
                const SizedBox(width: 12),
                _stat('Revenue (mo)', 'LKR ${_dashboard?['monthly_revenue'] ?? 0}', Icons.trending_up),
                const SizedBox(width: 12),
                _stat('Net Profit', 'LKR ${_dashboard?['net_profit'] ?? 0}', Icons.attach_money),
              ],
            ),
            const SizedBox(height: 26),
            const Text('Users', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 10),
            ..._users.map((u) => ListTile(
              leading: const CircleAvatar(child: Icon(Icons.person)),
              title: Text(u['full_name'] ?? u['email'] ?? 'User'),
              subtitle: Text(u['email'] ?? ''),
              trailing: Text((u['role'] ?? 'user').toUpperCase()),
            )),
          ],
        ),
      ),
    );
  }

  Widget _stat(String label, String value, IconData icon) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: Theme.of(context).cardColor, borderRadius: BorderRadius.circular(14), border: Border.all(color: Colors.grey.shade300)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [Icon(icon, color: AppTheme.novaPrimary), const Spacer()]),
            const SizedBox(height: 10),
            Text(label, style: TextStyle(fontSize: 13, color: Colors.grey.shade600)),
            const SizedBox(height: 6),
            Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          ],
        ),
      ),
    );
  }
}
