import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/theme/app_theme.dart';

/// Keeps portal content readable on tablets while preserving a full-width
/// scaffold and navigation surface.
class ResponsiveContent extends StatelessWidget {
  const ResponsiveContent({
    super.key,
    required this.child,
    this.maxWidth = AppLayout.readingWidth,
  });

  final Widget child;
  final double maxWidth;

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.topCenter,
    child: ConstrainedBox(
      constraints: BoxConstraints(maxWidth: maxWidth),
      child: child,
    ),
  );
}

/// Limit line lengths independently of app bars and system insets.
extension ContentColumn on Widget {
  Widget inFormColumn() =>
      ResponsiveContent(maxWidth: AppLayout.formWidth, child: this);
  Widget inReadingColumn() => ResponsiveContent(child: this);

  /// A scaffold footer must measure its child instead of filling the screen.
  Widget inActionBar() => Material(
    color: Colors.white,
    shape: const Border(top: BorderSide(color: AppColors.line)),
    child: Align(
      heightFactor: 1,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: AppLayout.readingWidth),
        child: SizedBox(width: double.infinity, child: this),
      ),
    ),
  );
}
