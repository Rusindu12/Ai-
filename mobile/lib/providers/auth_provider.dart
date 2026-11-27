import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:nova_ai/services/api_service.dart';

class User {
  final String id;
  final String email;
  final String fullName;
  final String role;
  final bool isActive;
  final int credits;
  User({
    required this.id,
    required this.email,
    required this.fullName,
    required this.role,
    this.isActive = true,
    this.credits = 0,
  });
  factory User.fromJson(Map<String, dynamic> j) => User(
        id: j['id'] ?? '',
        email: j['email'] ?? '',
        fullName: j['full_name'] ?? j['fullName'] ?? '',
        role: j['role'] ?? 'user',
        isActive: j['is_active'] ?? true,
        credits: (j['credits'] ?? 0) is int ? j['credits'] : int.tryParse('${j['credits'] ?? 0}') ?? 0,
      );
  Map<String, dynamic> toJson() => {
        'id': id, 'email': email, 'full_name': fullName, 'role': role,
        'is_active': isActive, 'credits': credits,
      };
}

class AuthProvider extends ChangeNotifier {
  final _storage = const FlutterSecureStorage();
  User? _user;
  String? _token;
  bool _isLoading = true;
  String? _error;

  User? get user => _user;
  String? get token => _token;
  bool get isAuthenticated => _token != null && _user != null;
  bool get isLoading => _isLoading;
  String? get error => _error;

  AuthProvider() {
    _load();
  }

  Future<void> _load() async {
    _isLoading = true;
    notifyListeners();
    try {
      _token = await _storage.read(key: 'nova_token');
      final u = await _storage.read(key: 'nova_user');
      if (_token != null && u != null) {
        _user = User.fromJson(jsonDecode(u));
      }
    } catch (_) {}
    _isLoading = false;
    notifyListeners();
  }

  Future<bool> register(String fullName, String email, String password) async {
    _isLoading = true; _error = null; notifyListeners();
    try {
      final res = await ApiService.register({'full_name': fullName, 'email': email, 'password': password});
      return await _setSession(res);
    } catch (e) {
      _error = e.toString(); _isLoading = false; notifyListeners(); return false;
    }
  }

  Future<bool> login(String email, String password) async {
    _isLoading = true; _error = null; notifyListeners();
    try {
      final res = await ApiService.login({'email': email, 'password': password});
      return await _setSession(res);
    } catch (e) {
      _error = e.toString(); _isLoading = false; notifyListeners(); return false;
    }
  }

  Future<bool> _setSession(Map<String, dynamic> res) async {
    final token = res['access_token'] ?? res['token'];
    final u = res['user'] ?? res;
    if (token == null) throw Exception('No token returned');
    _token = token.toString();
    _user = User.fromJson(Map<String, dynamic>.from(u));
    await _storage.write(key: 'nova_token', value: _token);
    await _storage.write(key: 'nova_user', value: jsonEncode(_user!.toJson()));
    _isLoading = false;
    notifyListeners();
    return true;
  }

  Map<String, dynamic> toJson() => {
        'id': _user?.id, 'email': _user?.email, 'full_name': _user?.fullName,
        'role': _user?.role, 'is_active': _user?.isActive, 'credits': _user?.credits,
      };

  Future<void> logout() async {
    _token = null; _user = null;
    await _storage.delete(key: 'nova_token');
    await _storage.delete(key: 'nova_user');
    _isLoading = false; _error = null;
    notifyListeners();
  }

  void clearError() { _error = null; notifyListeners(); }
}
