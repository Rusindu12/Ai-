import 'dart:convert';
import 'dart:io';

class ApiService {
  // Android emulator uses 10.0.2.2 to reach the host machine. For a physical
  // device replace with the backend host/IP (e.g. http://192.168.1.50:8000).
  static const String baseUrl = 'http://10.0.2.2:8000';
  static String get api => '$baseUrl/api';

  static Future<Map<String, dynamic>> _request(
    String method, String path, {
    Map<String, dynamic>? body,
    String? token,
  }) async {
    final uri = Uri.parse('$api$path');
    final req = HttpClientRequest(await _client(), method, uri.host, uri.port);
    req.headers.contentType = ContentType.json;
    req.headers.addAll(uri.queryParameters.isEmpty ? {} : {});
    if (token != null) req.headers.add('Authorization', 'Bearer $token');
    if (body != null) req.add(utf8.encode(jsonEncode(body)));
    final res = await req.close();
    final bodyStr = await res.transform(utf8.decoder).join();
    if (res.statusCode >= 400) {
      try {
        final decoded = jsonDecode(bodyStr);
        throw Exception(decoded['detail'] ?? decoded['message'] ?? 'Request failed (${res.statusCode})');
      } catch (_) {
        throw Exception('Request failed (${res.statusCode})');
      }
    }
    if (bodyStr.isEmpty) return <String, dynamic>{};
    return Map<String, dynamic>.from(jsonDecode(bodyStr));
  }

  static HttpClient _client() {
    final c = HttpClient();
    c.badCertificateCallback = ((cert, host, port) => true);
    return c;
  }

  static Future<Map<String, dynamic>> get(String path, {String? token}) =>
      _request('GET', path, token: token);

  static Future<Map<String, dynamic>> post(String path,
      {Map<String, dynamic>? body, String? token}) =>
      _request('POST', path, body: body, token: token);

  static Future<Map<String, dynamic>> register(Map<String, dynamic> b) =>
      post('/auth/register', body: b);
  static Future<Map<String, dynamic>> login(Map<String, dynamic> b) =>
      post('/auth/login', body: b);
  static Future<Map<String, dynamic>> me(String token) => get('/auth/me', token: token);

  static Future<Map<String, dynamic>> catalog() => get('/billing/catalog');
  static Future<Map<String, dynamic>> checkout(String token, Map<String, dynamic> b) =>
      post('/billing/checkout', body: b, token: token);
  static Future<Map<String, dynamic>> sandboxComplete(String token, Map<String, dynamic> b) =>
      post('/billing/sandbox/complete-hosted', body: b, token: token);
  static Future<Map<String, dynamic>> wallet(String token) => get('/wallet', token: token);
  static Future<Map<String, dynamic>> subscription(String token) => get('/subscription', token: token);
  static Future<Map<String, dynamic>> payments(String token) => get('/payments', token: token);
  static Future<Map<String, dynamic>> notifications(String token) => get('/notifications', token: token);

  static Future<Map<String, dynamic>> aiCatalog() => get('/ai/catalog');
  static Future<Map<String, dynamic>> aiChat(String token, Map<String, dynamic> b) =>
      post('/ai/chat', body: b, token: token);
  static Future<Map<String, dynamic>> image(String token, Map<String, dynamic> b) =>
      post('/ai/image', body: b, token: token);
  static Future<Map<String, dynamic>> video(String token, Map<String, dynamic> b) =>
      post('/ai/video', body: b, token: token);
  static Future<Map<String, dynamic>> voice(String token, Map<String, dynamic> b) =>
      post('/ai/voice-assistant', body: b, token: token);
  static Future<Map<String, dynamic>> webSearch(String token, Map<String, dynamic> b) =>
      post('/ai/web-search', body: b, token: token);
  static Future<Map<String, dynamic>> coding(String token, Map<String, dynamic> b) =>
      post('/ai/coding', body: b, token: token);
  static Future<Map<String, dynamic>> multiModel(String token, Map<String, dynamic> b) =>
      post('/ai/multi-model', body: b, token: token);
  static Future<Map<String, dynamic>> summarize(String token, Map<String, dynamic> b) =>
      post('/ai/summarize', body: b, token: token);
  static Future<Map<String, dynamic>> translate(String token, Map<String, dynamic> b) =>
      post('/ai/translate', body: b, token: token);
  static Future<Map<String, dynamic>> document(String token, Map<String, dynamic> b) =>
      post('/ai/document', body: b, token: token);
  static Future<Map<String, dynamic>> tts(String token, Map<String, dynamic> b) =>
      post('/ai/text-to-speech', body: b, token: token);
  static Future<Map<String, dynamic>> research(String token, Map<String, dynamic> b) =>
      post('/ai/research', body: b, token: token);
  static Future<Map<String, dynamic>> assets(String token) => get('/assets', token: token);
  static Future<Map<String, dynamic>> usage(String token) => get('/ai/usage', token: token);
}
