import 'package:flutter/material.dart';
import 'package:footpath_cebu/presentation/widgets/schedule_controls.dart';
import 'package:footpath_cebu/presentation/widgets/responsive_content.dart';
import 'package:footpath_cebu/presentation/widgets/attendance_sync_button.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/attendance.dart';
import 'package:footpath_cebu/domain/entities/training_session.dart';
import 'package:footpath_cebu/domain/entities/user_profile.dart';
import 'package:footpath_cebu/domain/repositories/training_repository.dart';
import 'package:footpath_cebu/presentation/providers/attendance_log_providers.dart';
import 'package:footpath_cebu/presentation/providers/error_text.dart';
import 'package:footpath_cebu/presentation/providers/training_schedule_providers.dart';
import 'package:footpath_cebu/presentation/screens/log_attendance_screen.dart';
import 'package:footpath_cebu/presentation/screens/schedule_session_screen.dart';
import 'package:footpath_cebu/presentation/screens/tournament_schedule_screen.dart';
import 'package:footpath_cebu/presentation/widgets/dashboard_states.dart';
import 'package:footpath_cebu/presentation/widgets/notification_bell.dart';
import 'package:footpath_cebu/presentation/widgets/training_session_card.dart';

/// Coach Portal — the Training Schedule.
///
/// A thin View over the schedule providers: it lets the coach switch between
/// Upcoming and Past sessions or open the scheduling form. Scheduling a new
/// session invalidates the schedule provider, so the list refreshes without
/// this screen doing anything.
class TrainingScheduleScreen extends ConsumerStatefulWidget {
  const TrainingScheduleScreen({super.key, required this.profile});

  /// The signed-in coach, forwarded to the shared bottom navigation.
  final UserProfile profile;

  /// Creates the mutable state used by this view.
  @override
  ConsumerState<TrainingScheduleScreen> createState() =>
      _TrainingScheduleScreenState();
}

class _TrainingScheduleScreenState
    extends ConsumerState<TrainingScheduleScreen> {
  bool _showPast = false;
  final Set<String> _openingSessionIds = {};

  /// Opens the form for a new training session.
  void _openScheduleForm() {
    final upcoming = ref
        .read(trainingSessionPageProvider(TrainingSessionPeriod.upcoming))
        .value
        ?.items;
    final past = ref
        .read(trainingSessionPageProvider(TrainingSessionPeriod.past))
        .value
        ?.items;
    Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) =>
            ScheduleSessionScreen(recentSessions: [...?upcoming, ...?past]),
      ),
    );
  }

  /// Opens the schedule form with the selected session for editing.
  void _editSession(TrainingSession session) {
    Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => ScheduleSessionScreen(existing: session),
      ),
    );
  }

  /// Confirms and requests cancellation of the selected training session.
  Future<void> _cancelSession(TrainingSession session) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Cancel this session?'),
        content: Text(
          '"${session.title}" will be removed from the schedule and players '
          'and guardians will be notified. Recorded attendance is kept.',
        ),
        actions: [
          const AttendanceSyncButton(),
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Keep session'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Cancel session'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    final ok = await ref
        .read(scheduleSessionControllerProvider.notifier)
        .cancel(session.id);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          ok
              ? '"${session.title}" cancelled.'
              : friendlyErrorMessage(
                  ref.read(scheduleSessionControllerProvider).error,
                  'Could not cancel the session. Please try again.',
                ),
        ),
      ),
    );
  }

  /// Opens attendance logging for the selected training session.
  Future<void> _logAttendance(TrainingSession session) async {
    if (_openingSessionIds.contains(session.id)) return;
    setState(() => _openingSessionIds.add(session.id));

    List<Attendance> existing;
    try {
      existing = await ref.read(sessionAttendanceProvider(session.id).future);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            friendlyErrorMessage(
              error,
              'Could not load the saved attendance. Please try again.',
            ),
          ),
        ),
      );
      return;
    } finally {
      if (mounted) setState(() => _openingSessionIds.remove(session.id));
    }

    if (!mounted) return;
    await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => LogAttendanceScreen(
          session: session,
          profile: widget.profile,
          initialAttendance: existing,
        ),
      ),
    );
  }

  /// Builds the training schedule screen view.
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: const Text('Training'),
        actions: [
          IconButton(
            tooltip: 'Tournament schedule',
            icon: const Icon(Icons.emoji_events_outlined),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) =>
                    const TournamentScheduleScreen(canManageRosters: true),
              ),
            ),
          ),
          const NotificationBell(),
        ],
      ),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (MediaQuery.sizeOf(context).height >= 480 &&
                    MediaQuery.textScalerOf(context).scale(1) <= 1.4) ...[
                  Text(
                    'Training Schedule',
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  const SizedBox(height: 12),
                ],
                ScheduleTabs(
                  showPast: _showPast,
                  onChanged: (past) => setState(() => _showPast = past),
                ),
              ],
            ),
          ),
          Expanded(child: _buildBody()),
        ],
      ).inReadingColumn(),
      floatingActionButton: FloatingActionButton(
        onPressed: _openScheduleForm,
        tooltip: 'Schedule new session',
        child: const Icon(Icons.add),
      ),
    ).animateScreenEntrance();
  }

  /// Builds the body section for this view.
  Widget _buildBody() {
    final period = _showPast
        ? TrainingSessionPeriod.past
        : TrainingSessionPeriod.upcoming;
    final sessions = ref.watch(trainingSessionPageProvider(period));
    return sessions.when(
      loading: () => const DashboardLoadingState(),
      error: (e, _) => DashboardErrorState(
        message: friendlyErrorMessage(
          e,
          'Something went wrong loading the schedule.',
        ),
        onRetry: () =>
            ref.read(trainingSessionPageProvider(period).notifier).refresh(),
      ),
      data: (page) {
        final list = page.items;
        return RefreshIndicator(
          onRefresh: () =>
              ref.read(trainingSessionPageProvider(period).notifier).refresh(),
          child: ListView.builder(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
            itemCount: list.length + 1,
            itemBuilder: (context, i) {
              if (i == list.length) {
                if (list.isEmpty && !page.hasMore) {
                  return DashboardEmptyState(
                    icon: Icons.event_available_outlined,
                    title: _showPast
                        ? 'No past sessions yet.'
                        : 'No upcoming sessions. Schedule one to get started.',
                    message: _showPast
                        ? 'Completed sessions will appear here.'
                        : 'Pull down to refresh the schedule.',
                    compact: true,
                  );
                }
                return LoadMoreSessions(period: period, page: page);
              }
              final session = list[i];
              // A visible card warms its saved-attendance request before the
              // coach taps it. The route still awaits and passes the snapshot,
              // so even a very fast tap cannot paint a false blank roll call.
              ref.watch(sessionAttendanceProvider(session.id));
              return TrainingSessionCard(
                session: session,
                isLoading: _openingSessionIds.contains(session.id),
                onTap: session.isCancelled
                    ? null
                    : () => _logAttendance(session),
                onLogAttendance: session.isCancelled
                    ? null
                    : () => _logAttendance(session),
                // Completed sessions are historical records. Keep attendance
                // access where its grace window allows it, but only future and
                // today's sessions may be changed or cancelled.
                onEdit: _showPast || session.isCancelled
                    ? null
                    : () => _editSession(session),
                onCancelSession: _showPast || session.isCancelled
                    ? null
                    : () => _cancelSession(session),
              ).animateListItem(key: ValueKey(session.id), index: i);
            },
          ),
        );
      },
    );
  }
}
