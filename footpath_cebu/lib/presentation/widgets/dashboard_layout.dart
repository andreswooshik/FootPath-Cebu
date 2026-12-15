import 'package:flutter/material.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';
import 'package:footpath_cebu/presentation/widgets/adaptive_inline_layout.dart';

/// Keep summary information above records on phones and alongside them
/// when both columns can be read comfortably.
class DashboardColumns extends StatelessWidget {
  const DashboardColumns({
    super.key,
    required this.summary,
    required this.details,
    this.summaryWidth,
    this.gap = AppLayout.gutter,
  });
  final Widget summary;
  final Widget details;
  final double? summaryWidth;
  final double gap;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      if (AdaptiveLayoutPolicy.shouldStack(
        context,
        box.maxWidth,
        widthBreakpoint: 680,
      )) {
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            summary,
            SizedBox(height: gap),
            details,
          ],
        );
      }
      return Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (summaryWidth != null)
            SizedBox(width: summaryWidth, child: summary)
          else
            Expanded(child: summary),
          const SizedBox(width: AppLayout.section),
          Expanded(child: details),
        ],
      );
    },
  );
}

/// A low-contrast pitch marking distinguishes the primary summary from lists.
class PitchPanel extends StatelessWidget {
  const PitchPanel({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ColoredBox(
      color: AppColors.forest,
      child: CustomPaint(
        painter: const _PitchLines(),
        child: Theme(
          data: theme.copyWith(
            textTheme: theme.textTheme.apply(
              bodyColor: Colors.white,
              displayColor: Colors.white,
            ),
          ),
          child: Padding(padding: const EdgeInsets.all(20), child: child),
        ),
      ),
    );
  }
}

class _PitchLines extends CustomPainter {
  const _PitchLines();
  @override
  void paint(Canvas canvas, Size size) {
    final brush = Paint()
      ..color = const Color(0x1AFFFFFF)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2;
    canvas.save();
    canvas.clipRect(Offset.zero & size);
    canvas.translate(size.width - 40, size.height * 0.5);
    canvas.rotate(-0.28);
    canvas.drawLine(const Offset(0, -500), const Offset(0, 500), brush);
    canvas.drawCircle(Offset.zero, 62, brush);
    canvas.drawCircle(Offset.zero, 4, brush..style = PaintingStyle.fill);
    canvas.restore();
  }

  @override
  bool shouldRepaint(_PitchLines oldDelegate) => false;
}
