import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:footpath_cebu/core/di/providers.dart';
import 'package:footpath_cebu/data/repositories/mock_growth_repository.dart';
import 'package:footpath_cebu/data/repositories/mock_match_repository.dart';
import 'package:footpath_cebu/domain/entities/age_tier.dart';
import 'package:footpath_cebu/domain/entities/player.dart';
import 'package:footpath_cebu/domain/entities/player_position.dart';
import 'package:footpath_cebu/presentation/screens/match_statistics_screen.dart';
import 'package:footpath_cebu/presentation/screens/progress_screen.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';
import 'package:footpath_cebu/presentation/widgets/performance_trend_chart.dart';

const _linkedPlayer = Player(
  id: 'p1',
  name: 'Linked Player',
  age: 15,
  classYear: 'Class of 2028',
  ageTier: AgeTier.development,
  position: PlayerPosition.centralMidfielder,
  ratings: PlayerRatings(
    pace: 70,
    shooting: 70,
    passing: 70,
    dribbling: 70,
    defending: 70,
    physical: 70,
  ),
  eligibility: EligibilityStatus.eligible,
);

Widget _app(String playerId, {TextScaler? textScaler}) => ProviderScope(
  overrides: [matchRepositoryProvider.overrideWithValue(MockMatchRepository())],
  child: MaterialApp(
    builder: textScaler == null
        ? null
        : (context, child) => MediaQuery(
            data: MediaQuery.of(context).copyWith(textScaler: textScaler),
            child: child!,
          ),
    home: Scaffold(body: PlayerMatchStatisticsView(playerId: playerId)),
  ),
);

void main() {
  testWidgets('shows player totals, trend, and match history', (tester) async {
    tester.view.physicalSize = const Size(1000, 2200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(_app('p1'));
    await tester.pumpAndSettle();

    expect(find.text('All Matches Summary'), findsOneWidget);
    expect(find.text('All Matches'), findsOneWidget);
    expect(find.text('Regular Matches'), findsOneWidget);
    expect(find.text('Tournaments'), findsOneWidget);
    expect(find.text('Your Performance Over Time'), findsOneWidget);
    expect(
      find.text(
        'See how your match rating and skills have changed from earlier matches to your most recent matches.',
      ),
      findsOneWidget,
    );
    expect(find.text('MATCHES'), findsOneWidget);
    expect(find.byType(PerformanceTrendChart), findsOneWidget);
    expect(find.textContaining('Cebu United'), findsOneWidget);

    await tester.tapAt(tester.getCenter(find.byType(PerformanceTrendChart)));
    await tester.pump();
    expect(find.byKey(const Key('trendTooltip')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('matchFilter-tournaments')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Lapu-Lapu Academy'), findsOneWidget);
    expect(find.textContaining('Cebu United'), findsNothing);
  });

  testWidgets('shows a clear empty state before coach data exists', (
    tester,
  ) async {
    await tester.pumpWidget(_app('new-player'));
    await tester.pumpAndSettle();

    expect(find.text('No match statistics recorded yet.'), findsOneWidget);
  });

  testWidgets('match history remains readable on a compact phone', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 568);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(_app('p1', textScaler: const TextScaler.linear(2)));
    await tester.pumpAndSettle();

    expect(find.text('Match History'), findsOneWidget);
    expect(tester.takeException(), isNull);

    await tester.scrollUntilVisible(
      find.textContaining('Cebu United'),
      300,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.textContaining('Cebu United'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('guardian progress includes the linked player match tab', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1000, 2200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          matchRepositoryProvider.overrideWithValue(MockMatchRepository()),
          growthRepositoryProvider.overrideWithValue(MockGrowthRepository()),
        ],
        child: MaterialApp(
          theme: AppTheme.light(),
          home: const ProgressScreen(player: _linkedPlayer, isGuardian: true),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final tabBar = tester.widget<TabBar>(find.byType(TabBar));
    expect(tabBar.labelColor, AppColors.teal);
    expect(tabBar.unselectedLabelColor, AppColors.muted);
    expect(tabBar.indicatorColor, AppColors.teal);
    for (final color in [tabBar.labelColor!, tabBar.unselectedLabelColor!]) {
      expect(
        1.05 / (color.computeLuminance() + 0.05),
        greaterThanOrEqualTo(4.5),
      );
    }
    expect(find.text('Matches'), findsOneWidget);
    expect(find.text('Training Feedback'), findsOneWidget);
    expect(find.text('Growth'), findsOneWidget);
    expect(tabBar.tabs.length, 3);
    expect(find.byTooltip('Player Growth'), findsNothing);
    expect(find.text('All Matches Summary'), findsOneWidget);

    await tester.tap(find.text('Training Feedback'));
    await tester.pumpAndSettle();

    expect(find.text('Matches'), findsOneWidget);
    expect(find.text('Training Feedback'), findsOneWidget);

    await tester.tap(find.text('Growth'));
    await tester.pumpAndSettle();
    expect(find.text('Overall growth summary'), findsOneWidget);
    expect(find.text('Then vs. Now'), findsOneWidget);
    expect(find.text('Actionable training recommendations'), findsOneWidget);
  });
}
