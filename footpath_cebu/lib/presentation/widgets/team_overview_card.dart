import 'package:flutter/material.dart';
import 'package:footpath_cebu/presentation/widgets/dashboard_layout.dart';

import 'package:footpath_cebu/presentation/providers/coach_overview_providers.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';
import 'package:footpath_cebu/presentation/widgets/adaptive_inline_layout.dart';

/// The Coach Dashboard's "Team Overview" combines the next session with the
/// alerts needing attention. School clubs also receive academic clearance;
/// independent clubs do not see school-only eligibility concepts.
class TeamOverviewCard extends StatelessWidget {
  const TeamOverviewCard({super.key, required this.overview});

  final TeamOverview overview;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final summary = PitchPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.groups_outlined, color: AppColors.lime),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Team Overview',
                  style: theme.textTheme.titleMedium?.copyWith(
                    color: Colors.white,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          if (overview.academicEligibilityApplicable)
            AdaptiveInlineLayout(
              spacing: 18,
              widthBreakpoint: 280,
              leading: Align(
                alignment: Alignment.centerLeft,
                child: _ReadyGauge(percent: overview.readyPercent),
              ),
              trailing: _NextSession(overview: overview),
            )
          else
            _NextSession(overview: overview),
        ],
      ),
    );
    if (overview.alerts.isEmpty) return Card(child: summary);
    final alerts = Padding(
      padding: const EdgeInsets.fromLTRB(18, 16, 18, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Needs attention',
            style: theme.textTheme.labelLarge?.copyWith(
              fontWeight: FontWeight.w800,
              color: AppColors.ink,
            ),
          ),
          const SizedBox(height: 8),
          for (final alert in overview.alerts) _AlertRow(alert: alert),
        ],
      ),
    );
    return LayoutBuilder(
      builder: (context, box) {
        if (AdaptiveLayoutPolicy.shouldStack(
          context,
          box.maxWidth,
          widthBreakpoint: 740,
        )) {
          return Card(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [summary, alerts],
            ),
          );
        }
        return Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(child: Card(child: summary)),
            const SizedBox(width: AppLayout.gutter),
            Expanded(child: Card(child: alerts)),
          ],
        );
      },
    );
  }
}

class _ReadyGauge extends StatelessWidget {
  const _ReadyGauge({required this.percent});

  final int percent;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final reduceMotion =
        MediaQuery.maybeOf(context)?.disableAnimations ?? false;
    return SizedBox(
      width: 92,
      height: 92,
      child: Stack(
        alignment: Alignment.center,
        children: [
          SizedBox.expand(
            child: TweenAnimationBuilder<double>(
              duration: reduceMotion
                  ? Duration.zero
                  : const Duration(milliseconds: 700),
              curve: Curves.easeOutCubic,
              tween: Tween(begin: 0, end: percent / 100),
              builder: (context, v, _) => CircularProgressIndicator(
                value: v,
                strokeWidth: 9,
                strokeCap: StrokeCap.round,
                backgroundColor: const Color(0x33FFFFFF),
                valueColor: const AlwaysStoppedAnimation(AppColors.lime),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(14),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    '$percent%',
                    style: theme.textTheme.titleLarge?.copyWith(
                      fontWeight: FontWeight.w900,
                      height: 1,
                    ),
                  ),
                  Text(
                    'ready',
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: const Color(0xFFD2E8E0),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _NextSession extends StatelessWidget {
  const _NextSession({required this.overview});

  final TeamOverview overview;

  static const _months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final session = overview.nextSession;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          overview.academicEligibilityApplicable
              ? '${overview.readyCount} of ${overview.squadSize} cleared to play'
              : '${overview.squadSize} player'
                    '${overview.squadSize == 1 ? '' : 's'} in this squad',
          style: theme.textTheme.bodyMedium?.copyWith(
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            const Icon(Icons.event, size: 16, color: AppColors.lime),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                session == null
                    ? 'No sessions scheduled'
                    : 'Next: ${session.title}',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.bodySmall?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ],
        ),
        if (session != null) ...[
          const SizedBox(height: 2),
          Text(
            '${_months[session.date.month - 1]} ${session.date.day}'
            ' · ${session.startTime}',
            style: theme.textTheme.bodySmall?.copyWith(
              color: const Color(0xFFD2E8E0),
            ),
          ),
        ],
      ],
    );
  }
}

class _AlertRow extends StatelessWidget {
  const _AlertRow({required this.alert});

  final TeamAlert alert;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final (color, icon) = switch (alert.severity) {
      AlertSeverity.critical => (AppColors.danger, Icons.error_outline),
      AlertSeverity.warning => (AppColors.coral, Icons.warning_amber_rounded),
      AlertSeverity.info => (AppColors.teal, Icons.info_outline),
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: color),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  alert.title,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
                Text(
                  alert.detail,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
