import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/providers/theme_provider.dart';
import 'package:nova_ai/theme/app_theme.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  @override
  Widget build(BuildContext context) {
    final theme = context.watch<ThemeProvider>();
    final auth = context.watch<AuthProvider>();
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('Settings')),
      body: ListView(
        children: [
          const SizedBox(height: 10),
          _section('Appearance'),
          ListTile(
            leading: const Icon(Icons.dark_mode),
            title: const Text('Dark mode'),
            trailing: Switch(value: theme.isDark, onChanged: (_) => theme.toggle()),
          ),
          const Divider(height: 1),
          _section('Account'),
          ListTile(
            leading: const Icon(Icons.person),
            title: const Text('Profile'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.pushNamed(context, '/profile'),
          ),
          const Divider(height: 1),
          ListTile(
            leading: const Icon(Icons.security),
            title: const Text('Security / MFA'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () {},
          ),
          const Divider(height: 1),
          _section('Sync'),
          ListTile(
            leading: const Icon(Icons.sync),
            title: const Text('Sync across devices'),
            subtitle: const Text('Chat, credits & subscription sync with Web'),
            trailing: const Icon(Icons.cloud_sync, color: AppTheme.novaPrimary),
          ),
          const Divider(height: 1),
          _section('About'),
          ListTile(
            leading: const Icon(Icons.info),
            title: const Text('Version'),
            trailing: const Text('1.0.0'),
          ),
          const Divider(height: 1),
          const SizedBox(height: 20),
          Padding(
            padding: const EdgeInsets.all(20),
            child: SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                style: ElevatedButton.styleFrom(backgroundColor: Colors.red.shade50, foregroundColor: Colors.red),
                onPressed: () async { await auth.logout(); if (mounted) Navigator.pushReplacementNamed(context, '/login'); },
                child: const Text('Sign out'),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _section(String title) {
    return Padding(padding: const EdgeInsets.fromLTRB(20, 16, 20, 8), child: Text(title, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Colors.grey.shade500)));
  }
}
