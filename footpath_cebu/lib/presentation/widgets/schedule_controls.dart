import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:footpath_cebu/domain/repositories/training_repository.dart';
import 'package:footpath_cebu/presentation/providers/training_schedule_providers.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';

/// A single filter for all roles. The screen retains its own period and query.
class ScheduleTabs extends StatelessWidget {
  const ScheduleTabs({
    super.key,
    required this.showPast,
    required this.onChanged,
  });
  final bool showPast;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) => Material(
    color: Theme.of(context).colorScheme.surfaceContainerHighest,
    shape: AppLayout.control,
    child: Padding(
      padding: const EdgeInsets.all(4),
      child: Row(
        children: [
          for (final past in [false, true])
            Expanded(
              child: Semantics(
                button: true,
                selected: past == showPast,
                child: Material(
                  color: past == showPast ? Colors.white : Colors.transparent,
                  shape: AppLayout.control,
                  clipBehavior: Clip.antiAlias,
                  animationDuration: MediaQuery.disableAnimationsOf(context)
                      ? Duration.zero
                      : const Duration(milliseconds: 160),
                  child: InkWell(
                    onTap: () => onChanged(past),
                    child: Container(
                      alignment: Alignment.center,
                      constraints: const BoxConstraints(minHeight: 48),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 6,
                        vertical: 6,
                      ),
                      child: Text(
                        past ? 'Past Sessions' : 'Upcoming',
                        textAlign: TextAlign.center,
                        style: Theme.of(context).textTheme.labelLarge?.copyWith(
                          color: past == showPast
                              ? AppColors.tealDark
                              : AppColors.muted,
                          fontWeight: past == showPast
                              ? FontWeight.w700
                              : FontWeight.w500,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    ),
  );
}

class LoadMoreSessions extends ConsumerWidget {
  const LoadMoreSessions({super.key, required this.period, required this.page});

  final TrainingSessionPeriod period;
  final TrainingSessionPageState page;

  /// Builds the load more sessions view.
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (page.isLoadingMore) {
      return const Padding(
        padding: EdgeInsets.all(20),
        child: Center(child: CircularProgressIndicator()),
      );
    }
    if (page.loadMoreError != null) {
      return Column(
        children: [
          const Text('Could not load more sessions.'),
          TextButton(
            onPressed: () => ref
                .read(trainingSessionPageProvider(period).notifier)
                .loadMore(),
            child: const Text('Try again'),
          ),
        ],
      );
    }
    if (!page.hasMore) return const SizedBox.shrink();
    return Center(
      child: OutlinedButton(
        onPressed: () =>
            ref.read(trainingSessionPageProvider(period).notifier).loadMore(),
        child: const Text('Load more'),
      ),
    );
  }
}
