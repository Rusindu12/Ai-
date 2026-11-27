import 'package:flutter/material.dart';
import 'package:nova_ai/screens/splash_screen.dart';
import 'package:nova_ai/screens/login_screen.dart';
import 'package:nova_ai/screens/register_screen.dart';
import 'package:nova_ai/screens/dashboard_screen.dart';
import 'package:nova_ai/screens/chat_screen.dart';
import 'package:nova_ai/screens/billing_screen.dart';
import 'package:nova_ai/screens/assets_screen.dart';
import 'package:nova_ai/screens/admin_screen.dart';
import 'package:nova_ai/screens/profile_screen.dart';
import 'package:nova_ai/screens/settings_screen.dart';

class RouteGenerator {
  static Route<dynamic> generate(RouteSettings settings) {
    switch (settings.name) {
      case '/':
        return MaterialPageRoute(builder: (_) => const SplashScreen());
      case '/login':
        return MaterialPageRoute(builder: (_) => const LoginScreen());
      case '/register':
        return MaterialPageRoute(builder: (_) => const RegisterScreen());
      case '/dashboard':
        return MaterialPageRoute(builder: (_) => const DashboardScreen());
      case '/chat':
        return MaterialPageRoute(builder: (_) => const ChatScreen());
      case '/billing':
        return MaterialPageRoute(builder: (_) => const BillingScreen());
      case '/assets':
        return MaterialPageRoute(builder: (_) => const AssetsScreen());
      case '/admin':
        return MaterialPageRoute(builder: (_) => const AdminScreen());
      case '/profile':
        return MaterialPageRoute(builder: (_) => const ProfileScreen());
      case '/settings':
        return MaterialPageRoute(builder: (_) => const SettingsScreen());
      default:
        return MaterialPageRoute(builder: (_) => const SplashScreen());
    }
  }
}
