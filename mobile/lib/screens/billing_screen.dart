import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/services/api_service.dart';
import 'package:nova_ai/theme/app_theme.dart';

class BillingScreen extends StatefulWidget {
  const BillingScreen({super.key});

  @override
  State<BillingScreen> createState() => _BillingScreenState();
}

class _BillingScreenState extends State<BillingScreen> {
  Map? _catalog;
  Map? _wallet;
  Map? _subscription;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final auth = context.read<AuthProvider>();
    try {
      final cat = await ApiService.catalog();
      final wal = await ApiService.wallet(auth.token!);
      final sub = await ApiService.subscription(auth.token!);
      setState(() { _catalog = cat; _wallet = wal; _subscription = sub; });
    } catch (_) {}
    setState(() => _loading = false);
  }

  Future<void> _buyCredits(String packId) async {
    final auth = context.read<AuthProvider>();
    try {
      final chk = await ApiService.checkout(auth.token!, {'purpose': 'credit_package', 'target_id': packId, 'provider': 'sandbox', 'currency': 'LKR'});
      final done = await ApiService.sandboxComplete(auth.token!, {'checkout_token': chk['checkout_token'], 'outcome': 'succeeded', 'card_brand': 'Visa', 'tokenized_method_id': 'tok_visa_4242'});
      if (done['status'] == 'succeeded') {
        await _load();
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Credits purchased!')));
      }
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Purchase failed: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    if (_loading) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    final packs = (_catalog?['credit_packages'] ?? <Map>[]) as List;
    final plans = (_catalog?['subscription_plans'] ?? <Map>[]) as List;
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('Billing & Credits')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Your Balance', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Text('${_wallet?['total_credits'] ?? _wallet?['credits'] ?? 0} credits', style: const TextStyle(fontSize: 32, fontWeight: FontWeight.bold, color: AppTheme.novaPrimary)),
            const SizedBox(height: 24),
            const Text('Buy Credits', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 12),
            SizedBox(
              height: 170,
              child: ListView.builder(
                scrollDirection: Axis.horizontal,
                itemCount: packs.length,
                itemBuilder: (_, i) {
                  final p = packs[i];
                  return Container(
                    width: 210,
                    margin: const EdgeInsets.only(right: 12),
                    decoration: BoxDecoration(color: Theme.of(context).cardColor, borderRadius: BorderRadius.circular(16), border: Border.all(color: Colors.grey.shade300)),
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(p['name'] ?? 'Pack', style: const TextStyle(fontWeight: FontWeight.bold)),
                          const SizedBox(height: 6),
                          Text('${p['credits']} credits', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                          const SizedBox(height: 8),
                          Text('LKR ${p['price_lkr'] ?? p['price']}', style: TextStyle(color: Colors.grey.shade600)),
                          const Spacer(),
                          SizedBox(width: double.infinity, child: ElevatedButton(onPressed: () => _buyCredits(p['id']), child: const Text('Buy'))),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 26),
            const Text('Subscription Plans', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 12),
            ...plans.map((p) => ListTile(
              title: Text(p['name'] ?? 'Plan'),
              subtitle: Text('${p['credits_included']} credits • ${p['billing_cycle']}'),
              trailing: Text('LKR ${p['price_lkr'] ?? p['price']}'),
              onTap: () async {
                final auth = context.read<AuthProvider>();
                try {
                  final chk = await ApiService.checkout(auth.token!, {'purpose': 'subscription', 'target_id': p['id'], 'provider': 'sandbox', 'currency': 'LKR'});
                  final done = await ApiService.sandboxComplete(auth.token!, {'checkout_token': chk['checkout_token'], 'outcome': 'succeeded', 'card_brand': 'Visa', 'tokenized_method_id': 'tok_visa_4242'});
                  if (done['status'] == 'succeeded') { await _load(); if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Subscribed!'))); }
                } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Failed: $e'))); }
              },
            )),
          ],
        ),
      ),
    );
  }
}
