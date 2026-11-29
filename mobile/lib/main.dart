import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:nova_ai/theme/app_theme.dart';
import 'package:nova_ai/router.dart';
import 'package:nova_ai/models/user.dart';
import 'package:nova_ai/services/api_service.dart';

class AuthModel extends ChangeNotifier {
  User? _user;
  String? _token;
  bool _isLoading = true;
  String? _error;
  late final File _tokenFile;

  User? get user => _user;
  String? get token => _token;
  bool get isAuthenticated => _token != null && _user != null;
  bool get isLoading => _isLoading;
  String? get error => _error;

  AuthModel() : _tokenFile = File('${Directory.current.path}/nova_token.txt') {
    _load();
  }

  Future<void> _load() async {
    _isLoading = true;
    notifyListeners();
    try {
      if (await _tokenFile.exists()) {
        _token = (await _tokenFile.readAsString()).trim();
      }
      final u = File('${Directory.current.path}/nova_user.txt');
      if (_token != null && await u.exists()) {
        _user = User.fromJson(jsonDecode(await u.readAsString()));
      }
    } catch (_) {}
    _isLoading = false;
    notifyListeners();
  }

  Future<bool> _apply(Map<String, dynamic> res) async {
    final token = res['access_token'] ?? res['token'];
    final u = res['user'] ?? res;
    if (token == null) throw Exception('No token returned');
    final user = User.fromJson(Map<String, dynamic>.from(u));
    _user = user;
    _token = token.toString();
    await _tokenFile.writeAsString(_token!);
    await File('${Directory.current.path}/nova_user.txt').writeAsString(jsonEncode(user.toJson()));
    notifyListeners();
    return true;
  }

  Future<bool> register(String fullName, String email, String password) async {
    _isLoading = true;
    _error = null;
    notifyListeners();
    try {
      final res = await ApiService.register({'full_name': fullName, 'email': email, 'password': password});
      return await _apply(res);
    } catch (e) {
      _error = e.toString();
      _isLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<bool> login(String email, String password) async {
    _isLoading = true;
    _error = null;
    notifyListeners();
    try {
      final res = await ApiService.login({'email': email, 'password': password});
      return await _apply(res);
    } catch (e) {
      _error = e.toString();
      _isLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<void> logout() async {
    _token = null;
    _user = null;
    try {
      if (await _tokenFile.exists()) await _tokenFile.delete();
      if (await File('${Directory.current.path}/nova_user.txt').exists()) await File('${Directory.current.path}/nova_user.txt').delete();
    } catch (_) {}
    _isLoading = false;
    _error = null;
    notifyListeners();
  }

  void clearError() {
    _error = null;
    notifyListeners();
  }
}

class ThemeModel extends ChangeNotifier {
  bool _isDark = false;
  bool get isDark => _isDark;
  ThemeMode get mode => _isDark ? ThemeMode.dark : ThemeMode.light;
  void toggle() { _isDark = !_isDark; notifyListeners(); }
}

class AppProvider extends StatefulWidget {
  const AppProvider({super.key});

  static _AppProviderState of(BuildContext context) {
    final state = context.findAncestorStateOfType<_AppProviderState>();
    if (state == null) throw StateError('AppProvider not found');
    return state;
  }

  @override
  State<AppProvider> createState() => _AppProviderState();
}

class _AppProviderState extends State<AppProvider> {
  late final AuthModel auth;
  late final ThemeModel theme;

  @override
  void initState() {
    super.initState();
    auth = AuthModel();
    theme = ThemeModel();
    auth.addListener(() => setState(() {}));
    theme.addListener(() => setState(() {}));
  }

  @override
  Widget build(BuildContext context) {
    return _NovaAIApp(auth: auth, theme: theme);
  }
}

class _NovaAIApp extends StatelessWidget {
  final AuthModel auth;
  final ThemeModel theme;
  const _NovaAIApp({required this.auth, required this.theme});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'NOVA AI',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      darkTheme: AppTheme.darkTheme,
      themeMode: theme.mode,
      initialRoute: '/',
      onGenerateRoute: RouteGenerator.generate,
    );
  }
}

void main() {
  runApp(const AppProvider());
}
