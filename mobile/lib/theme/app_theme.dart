import 'package:flutter/material.dart';

class AppTheme {
  static const Color novaPrimary = Color(0xFF2563EB);
  static const Color novaIndigo = Color(0xFF4F46E5);
  static const Color novaViolet = Color(0xFF8B5CF6);
  static const Color novaCyan = Color(0xFF06B6D4);
  static const Color novaObsidian = Color(0xFF0B0F22);
  static const Color novaSurface = Color(0xFF111827);
  static const Color novaBgLight = Color(0xFFF1F5F9);
  static const Color novaTextLight = Color(0xFF0F172A);
  static const Color novaTextDark = Color(0xFFF1F5F9);
  static const Color novaTextSecondaryLight = Color(0xFF475569);
  static const Color novaTextSecondaryDark = Color(0xFF94A3B8);
  static const Color novaBorderLight = Color(0xFFE2E8F0);
  static const Color novaBorderDark = Color(0xFF334155);

  static ThemeData lightTheme = ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: novaBgLight,
    primaryColor: novaPrimary,
    colorScheme: const ColorScheme.light(
      primary: novaPrimary,
      secondary: novaIndigo,
      surface: Colors.white,
      background: novaBgLight,
      onPrimary: Colors.white,
      onSurface: novaTextLight,
    ),
    cardTheme: const CardTheme(
      elevation: 1,
      shadowColor: Color(0x1A000000),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(16))),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: novaBorderLight)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: novaBorderLight)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: novaPrimary, width: 2)),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: novaPrimary,
        foregroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        padding: const EdgeInsets.symmetric(vertical: 14),
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      elevation: 0,
      centerTitle: false,
    ),
  );

  static ThemeData darkTheme = ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: novaObsidian,
    primaryColor: novaPrimary,
    colorScheme: const ColorScheme.dark(
      primary: novaPrimary,
      secondary: novaViolet,
      surface: novaSurface,
      background: novaObsidian,
      onPrimary: Colors.white,
      onSurface: novaTextDark,
    ),
    cardTheme: const CardTheme(
      elevation: 2,
      shadowColor: Color(0x40000000),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(16))),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: novaSurface,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: novaBorderDark)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: novaBorderDark)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: novaPrimary, width: 2)),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: novaPrimary,
        foregroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        padding: const EdgeInsets.symmetric(vertical: 14),
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: novaSurface,
      elevation: 0,
      centerTitle: false,
    ),
  );
}
