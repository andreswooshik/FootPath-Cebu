import 'package:flutter/material.dart';

import 'package:footpath_cebu/core/theme/app_motion.dart';

/// Neutral surfaces keep colour reserved for actions, identity and status.
abstract final class AppColors {
  static const ink = Color(0xFF142C29);
  static const muted = Color(0xFF506561);
  static const line = Color(0xFFD9E3DF);
  static const canvas = Color(0xFFF3F7F5);
  static const forest = Color(0xFF073D35);
  static const teal = Color(0xFF006C54);
  static const tealLight = Color(0xFFDDF5E9);
  static const tealDark = Color(0xFF04513F);
  static const lime = Color(0xFFCEFA76);
  static const coral = Color(0xFFAC4122);
  static const coralLight = Color(0xFFFFEDE4);
  static const danger = Color(0xFFAF2337);
  static const warning = Color(0xFF834400);
  static const info = Color(0xFF15589A);

  /// FUT-style card tiers — literal medal colours, not brand identity, so
  /// these stay bronze/silver/gold regardless of the brand palette.
  static const bronze = Color(0xFFCD7F32);
  static const silver = Color(0xFFBFC7CF);
  static const gold = Color(0xFFE7C86A);
}

abstract final class AppLayout {
  static const gutter = 16.0;
  static const section = 24.0;
  static const railBreakpoint = 720.0;
  static const formWidth = 640.0;
  static const readingWidth = 760.0;
  static const panel = RoundedRectangleBorder(
    borderRadius: BorderRadius.all(Radius.circular(14)),
    side: BorderSide(color: AppColors.line),
  );
  static const control = RoundedRectangleBorder(
    borderRadius: BorderRadius.all(Radius.circular(10)),
  );
}

abstract final class AppTheme {
  static ThemeData light() {
    final scheme = ColorScheme.fromSeed(
      seedColor: AppColors.teal,
      primary: AppColors.teal,
      onPrimary: Colors.white,
      primaryContainer: AppColors.tealLight,
      onPrimaryContainer: AppColors.tealDark,
      secondary: AppColors.forest,
      onSecondary: Colors.white,
      secondaryContainer: const Color(0xFFE1EFEE),
      onSecondaryContainer: AppColors.forest,
      tertiary: AppColors.coral,
      onTertiary: Colors.white,
      tertiaryContainer: AppColors.coralLight,
      onTertiaryContainer: AppColors.coral,
      error: AppColors.danger,
      errorContainer: const Color(0xFFFFEAED),
      surface: Colors.white,
      onSurface: AppColors.ink,
      onSurfaceVariant: AppColors.muted,
      surfaceContainerLowest: Colors.white,
      surfaceContainerLow: AppColors.canvas,
      surfaceContainer: const Color(0xFFEDF3F0),
      surfaceContainerHigh: const Color(0xFFE6EFEB),
      surfaceContainerHighest: const Color(0xFFDEE9E4),
      outlineVariant: AppColors.line,
      outline: const Color(0xFF788B85),
      inverseSurface: AppColors.ink,
      onInverseSurface: Colors.white,
      inversePrimary: AppColors.lime,
    );

    final base = ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: AppColors.canvas,
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: AppPageTransitionsBuilder(),
          TargetPlatform.fuchsia: AppPageTransitionsBuilder(),
          TargetPlatform.iOS: AppPageTransitionsBuilder(),
          TargetPlatform.linux: AppPageTransitionsBuilder(),
          TargetPlatform.macOS: AppPageTransitionsBuilder(),
          TargetPlatform.windows: AppPageTransitionsBuilder(),
        },
      ),
    );

    final type = base.textTheme;
    final textTheme = type.copyWith(
      headlineLarge: type.headlineLarge?.copyWith(
        fontWeight: FontWeight.w800,
        letterSpacing: -0.8,
      ),
      headlineMedium: type.headlineMedium?.copyWith(
        fontSize: 26,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.6,
      ),
      headlineSmall: type.headlineSmall?.copyWith(
        fontSize: 22,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.4,
      ),
      titleLarge: type.titleLarge?.copyWith(
        fontSize: 20,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.35,
      ),
      titleMedium: type.titleMedium?.copyWith(
        fontWeight: FontWeight.w700,
        letterSpacing: -0.15,
      ),
      titleSmall: type.titleSmall?.copyWith(fontWeight: FontWeight.w600),
      bodySmall: type.bodySmall?.copyWith(
        color: AppColors.muted,
        letterSpacing: 0.1,
      ),
      labelLarge: type.labelLarge?.copyWith(
        fontWeight: FontWeight.w600,
        letterSpacing: 0,
      ),
    );
    const field = OutlineInputBorder(
      borderRadius: BorderRadius.all(Radius.circular(10)),
    );
    const action = TextStyle(
      fontSize: 15,
      fontWeight: FontWeight.w700,
      letterSpacing: 0,
    );
    const target = Size(64, 48);
    return base.copyWith(
      textTheme: textTheme,
      dividerTheme: const DividerThemeData(color: AppColors.line, thickness: 1),
      appBarTheme: AppBarThemeData(
        backgroundColor: Colors.white,
        foregroundColor: AppColors.ink,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        shape: const Border(bottom: BorderSide(color: AppColors.line)),
        titleTextStyle: textTheme.titleLarge,
        actionsIconTheme: const IconThemeData(color: AppColors.forest),
      ),
      cardTheme: const CardThemeData(
        color: Colors.white,
        elevation: 0,
        shape: AppLayout.panel,
        clipBehavior: Clip.antiAlias,
        margin: EdgeInsets.symmetric(vertical: 4),
      ),
      listTileTheme: ListTileThemeData(
        titleTextStyle: textTheme.titleMedium?.copyWith(fontSize: 15),
        subtitleTextStyle: textTheme.bodyMedium?.copyWith(
          color: AppColors.muted,
        ),
        horizontalTitleGap: 12,
      ),
      inputDecorationTheme: InputDecorationThemeData(
        filled: true,
        fillColor: Colors.white,
        border: field,
        enabledBorder: field.copyWith(
          borderSide: BorderSide(color: scheme.outline),
        ),
        focusedBorder: field.copyWith(
          borderSide: const BorderSide(color: AppColors.teal, width: 2),
        ),
        errorBorder: field.copyWith(
          borderSide: BorderSide(color: scheme.error),
        ),
        focusedErrorBorder: field.copyWith(
          borderSide: BorderSide(color: scheme.error, width: 2),
        ),
        labelStyle: const TextStyle(color: AppColors.muted),
        hintStyle: const TextStyle(color: AppColors.muted),
        errorMaxLines: 4,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          shape: AppLayout.control,
          minimumSize: target,
          textStyle: action,
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          shape: AppLayout.control,
          minimumSize: target,
          textStyle: action,
          elevation: 0,
          backgroundColor: AppColors.teal,
          foregroundColor: Colors.white,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          shape: AppLayout.control,
          minimumSize: target,
          textStyle: action,
          foregroundColor: AppColors.tealDark,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(shape: AppLayout.control),
      ),
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
        elevation: 2,
        backgroundColor: AppColors.teal,
        foregroundColor: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.all(Radius.circular(16)),
        ),
      ),
      dialogTheme: const DialogThemeData(
        backgroundColor: Colors.white,
        shape: AppLayout.panel,
      ),
      bottomSheetTheme: const BottomSheetThemeData(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
        ),
      ),
      popupMenuTheme: const PopupMenuThemeData(
        shape: AppLayout.panel,
        color: Colors.white,
        elevation: 3,
      ),
      dropdownMenuTheme: const DropdownMenuThemeData(
        menuStyle: MenuStyle(shape: WidgetStatePropertyAll(AppLayout.panel)),
      ),
      snackBarTheme: const SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        shape: AppLayout.control,
        backgroundColor: AppColors.ink,
        actionTextColor: AppColors.lime,
      ),
      tabBarTheme: TabBarThemeData(
        labelStyle: textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
        labelColor: AppColors.teal,
        unselectedLabelColor: AppColors.muted,
        indicatorColor: AppColors.teal,
        indicatorSize: TabBarIndicatorSize.tab,
      ),
      chipTheme: base.chipTheme.copyWith(
        shape: AppLayout.control,
        backgroundColor: Colors.white,
        selectedColor: AppColors.tealLight,
        checkmarkColor: AppColors.tealDark,
      ),
    );
  }
}
