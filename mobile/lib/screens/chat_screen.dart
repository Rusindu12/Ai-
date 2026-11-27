import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';
import 'package:nova_ai/providers/auth_provider.dart';
import 'package:nova_ai/services/api_service.dart';
import 'package:nova_ai/theme/app_theme.dart';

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
  File? _pickedImage;

  Future<void> _send() async {
    final text = _ctrl.text.trim();
    if (text.isEmpty && _pickedImage == null) return;
    final auth = context.read<AuthProvider>();
    setState(() {
      _messages.add({'role': 'user', 'text': text, 'image': _pickedImage?.path ?? ''});
      _loading = true;
    });
    _ctrl.clear();
    _pickedImage = null;
    _scrollToBottom();

    try {
      // Build multipart request if image present
      if (_messages.last['image'] != null && _messages.last['image']!.isNotEmpty) {
        final req = http.MultipartRequest('POST', Uri.parse('${ApiService.baseUrl}/api/ai/image-understanding'))
          ..headers['Authorization'] = 'Bearer ${auth.token}'
          ..fields['question'] = text
          ..files.add(await http.MultipartFile.fromPath('file', _messages.last['image']!));
        final res = await req.send();
        final body = await res.stream.bytesToString();
        final decoded = jsonDecode(body);
        _assistant(decoded['result']?['text'] ?? 'Image analyzed.');
      } else {
        final res = await ApiService.aiChat(auth.token!, {'message': text, 'model_key': 'qwen2.5-7b'});
        _assistant(res['result']?['text'] ?? res['text'] ?? 'No response');
      }
    } catch (e) {
      _assistant('Error: $e');
    } finally {
      setState(() => _loading = false);
      _scrollToBottom();
    }
  }

  void _assistant(String text) {
    setState(() => _messages.add({'role': 'assistant', 'text': text, 'image': ''}));
  }

  void _scrollToBottom() {
    Future.delayed(const Duration(milliseconds: 100), () {
      if (_scroll.hasClients) _scroll.animateTo(_scroll.position.maxScrollExtent, duration: const Duration(milliseconds: 300), curve: Curves.easeOut);
    });
  }

  Future<void> _pickImage() async {
    final picker = ImagePicker();
    final picked = await picker.pickImage(source: ImageSource.gallery);
    if (picked != null) setState(() => _pickedImage = File(picked.path));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: const Text('AI Chat'), actions: [
        IconButton(icon: const Icon(Icons.image), onPressed: _pickImage),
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
                if (_pickedImage != null)
                  Stack(
                    children: [
                      ClipRRect(borderRadius: BorderRadius.circular(8), child: Image.file(_pickedImage!, width: 56, height: 56, fit: BoxFit.cover)),
                      Positioned(right: 0, top: 0, child: GestureDetector(onTap: () => setState(() => _pickedImage = null), child: const CircleAvatar(radius: 12, backgroundColor: Colors.red, child: Icon(Icons.close, size: 14, color: Colors.white)))),
                    ],
                  ),
                const SizedBox(width: 10),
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
