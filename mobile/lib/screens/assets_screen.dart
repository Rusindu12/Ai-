import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/services/api_service.dart';
import 'package:nova_ai/theme/app_theme.dart';

class AssetsScreen extends StatefulWidget {
  const AssetsScreen({super.key});

  @override
  State<AssetsScreen> createState() => _AssetsScreenState();
}

class _AssetsScreenState extends State<AssetsScreen> {
  List _assets = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final auth = context.read<AuthProvider>();
    try {
      final res = await ApiService.assets(auth.token!);
      setState(() => _assets = (res['assets'] ?? res ?? <Map>[]) as List);
    } catch (_) {}
    setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('My Assets')),
      body: _assets.isEmpty
          ? const Center(child: Text('No generated assets yet.'))
          : GridView.builder(
              padding: const EdgeInsets.all(12),
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(crossAxisCount: 2, childAspectRatio: 1.1, crossAxisSpacing: 10, mainAxisSpacing: 10),
              itemCount: _assets.length,
              itemBuilder: (_, i) {
                final a = _assets[i];
                return Card(
                  child: Column(
                    children: [
                      Expanded(child: Image.network(a['download_url'] ?? '', fit: BoxFit.cover, width: double.infinity, errorBuilder: (_,__,___) => const Icon(Icons.image))),
                      Padding(padding: const EdgeInsets.all(8), child: Text(a['filename'] ?? 'Asset', maxLines: 1, overflow: TextOverflow.ellipsis)),
                    ],
                  ),
                );
              },
            ),
    );
  }
}
