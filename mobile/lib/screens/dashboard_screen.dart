import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/services/api_service.dart';
import 'package:nova_ai/theme/app_theme.dart';
import 'package:intl/intl.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  int _credits = 0;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final auth = context.read<AuthProvider>();
    try {
      final res = await ApiService.wallet(auth.token!);
      setState(() => _credits = int.tryParse('${res['total_credits'] ?? res['credits'] ?? 0}') ?? 0);
    } catch (_) {}
    setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('Dashboard'), actions: [
        IconButton(icon: const Icon(Icons.logout), onPressed: () async { await auth.logout(); if (mounted) Navigator.pushReplacementNamed(context, '/login'); }),
      ]),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Welcome back, ${auth.user?.fullName ?? 'there'}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Text('${auth.user?.email ?? ''}  •  Role: ${auth.user?.role ?? 'user'}', style: TextStyle(color: Colors.grey.shade600)),
                  const SizedBox(height: 30),
                  _statCard('Credits', '$_credits', Icons.credit_card, AppTheme.novaPrimary),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(child: _statCard('Plan', '${auth.user?.role?.toUpperCase() ?? 'FREE'}', Icons.work, AppTheme.novaIndigo)),
                      const SizedBox(width: 12),
                      Expanded(child: _statCard('AI Requests', '0', Icons.smart_toy, AppTheme.novaViolet)),
                    ],
                  ),
                  const SizedBox(height: 30),
                  const Text('Quick Actions', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 14),
                  _action('Start AI Chat', Icons.chat, '/chat'),
                  _action('Generate Image', Icons.image, '/chat'),
                  _action('Buy Credits', Icons.attach_money, '/billing'),
                  _action('Subscription', Icons.subscriptions, '/billing'),
                ],
              ),
            ),
      ),
    );
  }

  Widget _statCard(String label, String value, IconData icon, Color color) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [Icon(icon, color: color), const Spacer(), Text(DateFormat.yMMMd().format(DateTime.now()), style: const TextStyle(fontSize: 12, color: Colors.grey))]),
            const SizedBox(height: 12),
            Text(label, style: TextStyle(fontSize: 13, color: Colors.grey.shade600, fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Text(value, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),
          ],
        ),
      ),
    );
  }

  Widget _action(String title, IconData icon, String route) {
    return ListTile(
      leading: CircleAvatar(backgroundColor: AppTheme.novaPrimary.withOpacity(0.1), child: Icon(icon, color: AppTheme.novaPrimary)),
      title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => Navigator.pushNamed(context, route),
    );
  }
}
