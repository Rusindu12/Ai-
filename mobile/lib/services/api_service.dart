import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;

class ApiService {
  static const String baseUrl = 'http://10.0.2.2:8000'; // Android emulator localhost
  // For physical device, replace with the backend host IP.
  static String get api => '$baseUrl/api';

  static Map<String, String> _headers({String? token}) {
    final h = <String, String>{'Content-Type': 'application/json', 'Accept': 'application/json'};
    if (token != null) h['Authorization'] = 'Bearer $token';
    return h;
  }

  static Future<Map<String, dynamic>> _decode(http.Response res) {
    final body = res.body;
    final decoded = body.isNotEmpty ? jsonDecode(body) : <String, dynamic>{};
    if (res.statusCode >= 400) {
      throw Exception(decoded['detail'] ?? decoded['message'] ?? 'Request failed (${res.statusCode})');
    }
    return Future.value(Map<String, dynamic>.from(decoded));
  }

  static Future<Map<String, dynamic>> get(String path, {String? token}) async {
    final res = await http.get(Uri.parse('$api$path'), headers: _headers(token: token));
    return _decode(res);
  }

  static Future<Map<String, dynamic>> post(String path, {Map<String, dynamic>? body, String? token}) async {
    final res = await http.post(Uri.parse('$api$path'), headers: _headers(token: token), body: body == null ? null : jsonEncode(body));
    return _decode(res);
  }

  // Auth
  static Future<Map<String, dynamic>> register(Map<String, dynamic> body) => post('/auth/register', body: body);
  static Future<Map<String, dynamic>> login(Map<String, dynamic> body) => post('/auth/login', body: body);
  static Future<Map<String, dynamic>> me(String token) => get('/auth/me', token: token);

  // Billing
  static Future<Map<String, dynamic>> catalog() => get('/billing/catalog');
  static Future<Map<String, dynamic>> checkout(String token, Map<String, dynamic> body) => post('/billing/checkout', body: body, token: token);
  static Future<Map<String, dynamic>> sandboxComplete(String token, Map<String, dynamic> body) => post('/billing/sandbox/complete-hosted', body: body, token: token);
  static Future<Map<String, dynamic>> wallet(String token) => get('/wallet', token: token);
  static Future<Map<String, dynamic>> subscription(String token) => get('/subscription', token: token);
  static Future<Map<String, dynamic>> payments(String token) => get('/payments', token: token);
  static Future<Map<String, dynamic>> notifications(String token) => get('/notifications', token: token);

  // AI
  static Future<Map<String, dynamic>> aiCatalog() => get('/ai/catalog');
  static Future<Map<String, dynamic>> aiChat(String token, Map<String, dynamic> body) => post('/ai/chat', body: body, token: token);
  static Future<Map<String, dynamic>> image(String token, Map<String, dynamic> body) => post('/ai/image', body: body, token: token);
  static Future<Map<String, dynamic>> video(String token, Map<String, dynamic> body) => post('/ai/video', body: body, token: token);
  static Future<Map<String, dynamic>> voice(String token, Map<String, dynamic> body) => post('/ai/voice-assistant', body: body, token: token);
  static Future<Map<String, dynamic>> webSearch(String token, Map<String, dynamic> body) => post('/ai/web-search', body: body, token: token);
  static Future<Map<String, dynamic>> coding(String token, Map<String, dynamic> body) => post('/ai/coding', body: body, token: token);
  static Future<Map<String, dynamic>> multiModel(String token, Map<String, dynamic> body) => post('/ai/multi-model', body: body, token: token);
  static Future<Map<String, dynamic>> summarize(String token, Map<String, dynamic> body) => post('/ai/summarize', body: body, token: token);
  static Future<Map<String, dynamic>> translate(String token, Map<String, dynamic> body) => post('/ai/translate', body: body, token: token);
  static Future<Map<String, dynamic>> document(String token, Map<String, dynamic> body) => post('/ai/document', body: body, token: token);
  static Future<Map<String, dynamic>> tts(String token, Map<String, dynamic> body) => post('/ai/text-to-speech', body: body, token: token);
  static Future<Map<String, dynamic>> research(String token, Map<String, dynamic> body) => post('/ai/research', body: body, token: token);
  static Future<Map<String, dynamic>> assets(String token) => get('/assets', token: token);
  static Future<Map<String, dynamic>> usage(String token) => get('/ai/usage', token: token);
}
