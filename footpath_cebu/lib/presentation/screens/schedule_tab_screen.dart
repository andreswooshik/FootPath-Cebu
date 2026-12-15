import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:footpath_cebu/presentation/widgets/schedule_controls.dart';
import 'package:footpath_cebu/presentation/widgets/responsive_content.dart';
import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/age_tier.dart';
import 'package:footpath_cebu/domain/entities/player.dart';
import 'package:footpath_cebu/domain/repositories/training_repository.dart';
import 'package:footpath_cebu/presentation/providers/error_text.dart';
import 'package:footpath_cebu/presentation/providers/training_schedule_providers.dart';
import 'package:footpath_cebu/presentation/widgets/dashboard_states.dart';
import 'package:footpath_cebu/presentation/widgets/player_privacy_gate.dart';
import 'package:footpath_cebu/presentation/widgets/training_session_card.dart';
import 'package:footpath_cebu/presentation/screens/tournament_schedule_screen.dart';

/// Schedule tab — upcoming/past training sessions. Shared by the Player and
/// Guardian portals (unlike the Coach's Training Schedule screen, there's no
/// "Schedule New Session" action here). This view is read-only: the Coach
/// records attendance through the separate attendance workflow.
class ScheduleTabScreen extends ConsumerStatefulWidget {
  const ScheduleTabScreen({
    super.key,
    required this.player,
    this.isGuardian = false,
  });

  final Player player;
  final bool isGuardian;

  /// Creates the mutable state used by this view.
  @override
  ConsumerState<ScheduleTabScreen> createState() => _ScheduleTabScreenState();
}

class _ScheduleTabScreenState extends ConsumerState<ScheduleTabScreen> {
  bool _showPast = false;

  /// Builds the schedule tab screen view.
  @override
  Widget build(BuildContext context) {
    final period = _showPast
        ? TrainingSessionPeriod.past
        : TrainingSessionPeriod.upcoming;
    final sessionsAsync = ref.watch(trainingSessionPageProvider(period));
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: const Text('Schedule'),
        actions: [
          IconButton(
            tooltip: 'Tournament schedule',
            icon: const Icon(Icons.emoji_events_outlined),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => const TournamentScheduleScreen(),
              ),
            ),
          ),
        ],
      ),
      body: PlayerPrivacyGate(
        player: widget.player,
        isGuardian: widget.isGuardian,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
              child: ScheduleTabs(
                showPast: _showPast,
                onChanged: (past) => setState(() => _showPast = past),
              ),
            ),
            Expanded(
              child: sessionsAsync.when(
                loading: () => const DashboardLoadingState(compact: true),
                error: (e, _) => DashboardErrorState(
                  message: friendlyErrorMessage(
                    e,
                    'Something went wrong loading the schedule.',
                  ),
                  onRetry: () => ref
                      .read(trainingSessionPageProvider(period).notifier)
                      .refresh(),
                ),
                data: (page) {
                  final sessions = page.items
                      .where(
                        (session) =>
                            session.includesTier(widget.player.ageTier),
                      )
                      .toList(growable: false);
                  return RefreshIndicator(
                    onRefresh: () => ref
                        .read(trainingSessionPageProvider(period).notifier)
                        .refresh(),
                    child: ListView.builder(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 8,
                      ),
                      itemCount: sessions.length + 1,
                      itemBuilder: (context, i) {
                        if (i == sessions.length) {
                          if (sessions.isEmpty && !page.hasMore) {
                            return DashboardEmptyState(
                              icon: Icons.event_available_outlined,
                              title: _showPast
                                  ? 'No past sessions for ${widget.player.ageTier.label}.'
                                  : 'No upcoming sessions for ${widget.player.ageTier.label}.',
                              message: _showPast
                                  ? 'Completed sessions will appear here.'
                                  : 'Pull down to refresh the schedule.',
                              compact: true,
                            );
                          }
                          return LoadMoreSessions(period: period, page: page);
                        }
                        return TrainingSessionCard(
                          session: sessions[i],
                          showPlayerDetails: true,
                        ).animateListItem(
                          key: ValueKey(sessions[i].id),
                          index: i,
                        );
                      },
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ).inReadingColumn(),
    ).animateScreenEntrance();
  }
}
