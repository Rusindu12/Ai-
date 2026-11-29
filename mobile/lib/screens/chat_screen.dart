import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:nova_ai/theme/app_theme.dart';
import 'package:nova_ai/main.dart';
import 'package:nova_ai/services/api_service.dart';
import 'package:nova_ai/router.dart';

class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key});
  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _ctrl = TextEditingController();
  final _messages = <Map<String, String>>[];
  bool _loading = false;
  final _scroll = ScrollController();

  Future<void> _send() async {
    final text = _ctrl.text.trim();
    if (text.isEmpty) return;
    final auth = AppProvider.of(context).auth;
    setState(() {
      _messages.add({'role': 'user', 'text': text});
      _loading = true;
    });
    _ctrl.clear();
    _scrollToBottom();

    try {
      final res = await ApiService.aiChat(auth.token!, {'message': text, 'model_key': 'qwen2.5-7b'});
      final reply = res['result']?['text'] ?? res['text'] ?? res['response'] ?? 'No response';
      setState(() => _messages.add({'role': 'assistant', 'text': reply}));
    } catch (e) {
      setState(() => _messages.add({'role': 'assistant', 'text': 'Error: $e'}));
    } finally {
      setState(() => _loading = false);
      _scrollToBottom();
    }
  }

  void _scrollToBottom() {
    Future.delayed(const Duration(milliseconds: 100), () {
      if (_scroll.hasClients) {
        _scroll.animateTo(_scroll.position.maxScrollExtent, duration: const Duration(milliseconds: 300), curve: Curves.easeOut);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('AI Chat'), actions: [
        IconButton(icon: const Icon(Icons.refresh), onPressed: () => setState(() => _messages.clear())),
      ]),
      body: Column(
        children: [
          Expanded(
            child: ListView.builder(
              controller: _scroll,
              padding: const EdgeInsets.all(12),
              itemCount: _messages.length,
              itemBuilder: (_, i) {
                final m = _messages[i];
                final isUser = m['role'] == 'user';
                return Align(
                  alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                  child: Container(
                    margin: const EdgeInsets.symmetric(vertical: 6),
                    padding: const EdgeInsets.all(12),
                    constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.82),
                    decoration: BoxDecoration(
                      color: isUser ? AppTheme.novaPrimary : (Theme.of(context).brightness == Brightness.dark ? const Color(0xFF1E293B) : Colors.white),
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: isUser ? AppTheme.novaPrimary : Colors.grey.shade300),
                    ),
                    child: Text(m['text'] ?? '', style: TextStyle(color: isUser ? Colors.white : Colors.black87)),
                  ),
                );
              },
            ),
          ),
          if (_loading) const Padding(padding: EdgeInsets.all(8), child: CircularProgressIndicator(strokeWidth: 2)),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(color: Theme.of(context).cardColor, border: Border(top: BorderSide(color: Colors.grey.shade300))),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _ctrl,
                    decoration: const InputDecoration(hintText: 'Ask NOVA AI...', border: InputBorder.none, isDense: true),
                    onSubmitted: (_) => _send(),
                  ),
                ),
                const SizedBox(width: 8),
                CircleAvatar(backgroundColor: AppTheme.novaPrimary, child: IconButton(icon: const Icon(Icons.send, color: Colors.white), onPressed: _send)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
