import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/theme/app_theme.dart';

enum AppStatusTone { info, pending, success, warning, danger, neutral }

/// Shared semantic status treatment. The label and optional icon ensure that
/// status meaning never depends on colour alone.
class AppStatusChip extends StatelessWidget {
  const AppStatusChip({
    super.key,
    required this.label,
    required this.tone,
    this.icon,
    this.compact = true,
  });

  final String label;
  final AppStatusTone tone;
  final IconData? icon;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final (foreground, background) = switch (tone) {
      AppStatusTone.info => (AppColors.info, const Color(0xFFE8F3FF)),
      AppStatusTone.pending => (AppColors.warning, const Color(0xFFFFF4D5)),
      AppStatusTone.success => (AppColors.tealDark, AppColors.tealLight),
      AppStatusTone.warning => (AppColors.coral, AppColors.coralLight),
      AppStatusTone.danger => (AppColors.danger, const Color(0xFFFFEAED)),
      AppStatusTone.neutral => (AppColors.muted, AppColors.canvas),
    };

    return Chip(
      avatar: icon == null ? null : Icon(icon, color: foreground, size: 18),
      label: Text(label),
      labelStyle: TextStyle(color: foreground, fontWeight: FontWeight.w600),
      backgroundColor: background,
      side: BorderSide(color: foreground.withValues(alpha: 0.18)),
      visualDensity: compact ? VisualDensity.compact : null,
    );
  }
}
