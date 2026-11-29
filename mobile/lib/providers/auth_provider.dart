import 'dart:convert';
import 'dart:io';
import 'package:flutter/foundation.dart';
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

/// File-backed secure session storage (no external packages).
/// Token and user profile are persisted as plain files in the app working dir.
class _SessionStore {
  static final _tokenFile = File('${Directory.current.path}/nova_token');
  static final _userFile = File('${Directory.current.path}/nova_user');

  static Future<String?> readToken() async {
    try {
      if (await _tokenFile.exists()) return await _tokenFile.readAsString();
    } catch (_) {}
    return null;
  }

  static Future<String?> readUser() async {
    try {
      if (await _userFile.exists()) return await _userFile.readAsString();
    } catch (_) {}
    return null;
  }

  static Future<void> write(String token, String userJson) async {
    try {
      await _tokenFile.writeAsString(token);
      await _userFile.writeAsString(userJson);
    } catch (_) {}
  }

  static Future<void> clear() async {
    try {
      if (await _tokenFile.exists()) await _tokenFile.delete();
      if (await _userFile.exists()) await _userFile.delete();
    } catch (_) {}
  }
}

class AuthProvider extends ChangeNotifier {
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
      _token = await _SessionStore.readToken();
      final u = await _SessionStore.readUser();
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
    await _SessionStore.write(_token, jsonEncode(_user!.toJson()));
    _isLoading = false; notifyListeners();
    return true;
  }

  Future<void> logout() async {
    _token = null; _user = null;
    await _SessionStore.clear();
    _isLoading = false; _error = null;
    notifyListeners();
  }

  void clearError() { _error = null; notifyListeners(); }
}
