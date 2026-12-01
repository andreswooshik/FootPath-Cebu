import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/player_privacy_pin.dart';
import 'package:footpath_cebu/presentation/providers/player_privacy_pin_providers.dart';
import 'package:footpath_cebu/presentation/screens/guardian_dashboard_screen.dart';
import 'package:footpath_cebu/presentation/screens/portal_shell_screen.dart';
import 'package:footpath_cebu/presentation/widgets/guardian_player_tile.dart';
import 'package:footpath_cebu/presentation/widgets/player_card.dart';

void main() {
  testWidgets('Player privacy gate fits a compact enlarged-text phone', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 568);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(2)),
            child: child!,
          ),
          home: const PlayerPortalScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Create your privacy PIN'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('Guardian selection fits a compact enlarged-text phone', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 568);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(2)),
            child: child!,
          ),
          home: const GuardianDashboardScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('My Players'), findsOneWidget);
    expect(find.byType(GuardianPlayerTile), findsWidgets);
    expect(tester.takeException(), isNull);
  });

  testWidgets('Player must create a privacy PIN before seeing the dashboard', (
    tester,
  ) async {
    await tester.pumpWidget(
      const ProviderScope(child: MaterialApp(home: PlayerPortalScreen())),
    );

    expect(find.byType(MotionSkeleton), findsWidgets);
    await tester.pumpAndSettle();
    expect(find.text('Create your privacy PIN'), findsOneWidget);
    expect(find.byType(PlayerCard), findsNothing);
    final pinFields = find.byType(TextField);
    await tester.enterText(pinFields.at(0), '1234');
    await tester.enterText(pinFields.at(1), '1234');
    await tester.tap(find.text('Create PIN and continue'));
    await tester.pumpAndSettle();

    // Attendance loads on a second delayed timer, started once the dashboard
    // sections build. Drain it so none is left pending at teardown.
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();

    expect(find.text('My Profile'), findsOneWidget);
    expect(find.byType(PlayerCard), findsOneWidget);
    expect(find.byType(SvgPicture), findsOneWidget);
    // The shared portal shell's four tabs.
    expect(find.text('Dashboard'), findsOneWidget);
    expect(find.text('Schedule'), findsOneWidget);
    expect(find.text('Progress'), findsOneWidget);
    expect(find.text('Profile'), findsOneWidget);

    // The attendance section sits below the fold — scroll it into view.
    await tester.scrollUntilVisible(
      find.text('Recent Attendance'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    expect(find.text('Recent Attendance'), findsOneWidget);
    expect(find.text('View Full History'), findsOneWidget);
  });

  testWidgets('Guardian dashboard shows the linked child selector', (
    tester,
  ) async {
    await tester.pumpWidget(
      const ProviderScope(child: MaterialApp(home: GuardianDashboardScreen())),
    );

    expect(find.byType(MotionSkeleton), findsWidgets);
    await tester.pumpAndSettle();
    // The dashboard loads in two phases: linked children first, then that
    // child's attendance (a second delayed timer, started once the child's
    // sections build). Drain the attendance timer so none is left pending at
    // teardown.
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();

    expect(find.text('My Players'), findsOneWidget);
    // No child-scoped information is shown until the guardian chooses a
    // player explicitly.
    expect(find.byType(PlayerCard), findsNothing);
    expect(find.byType(GuardianPlayerTile), findsWidgets);

    await tester.tap(find.text('Ralf Andre Messi'));
    await tester.pumpAndSettle();
    expect(find.byType(PlayerCard), findsOneWidget);

    // The attendance section sits below the fold — scroll it into view.
    await tester.scrollUntilVisible(
      find.text('Recent Attendance'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    expect(find.text('Recent Attendance'), findsOneWidget);
    expect(find.text('View Full History'), findsOneWidget);

    expect(find.byTooltip('Sign out'), findsNothing);
    await tester.tap(find.byTooltip('Exit player profile'));
    await tester.pumpAndSettle();
    expect(find.text('Choose a player'), findsOneWidget);
    expect(find.byTooltip('Sign out'), findsOneWidget);
    expect(find.text('Unlock profile'), findsNothing);
    expect(find.byType(GuardianPlayerTile), findsWidgets);
    expect(find.byType(PlayerCard), findsNothing);
  });

  testWidgets('Guardian can leave a PIN prompt and return to the picker', (
    tester,
  ) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          playerPrivacyPinStatusProvider.overrideWith(
            (ref, playerId) async =>
                const PlayerPrivacyPinStatus(hasPin: true, locked: false),
          ),
        ],
        child: const MaterialApp(home: GuardianPortalScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Ralf Andre Messi'));
    await tester.pumpAndSettle();
    expect(find.text('Unlock profile'), findsOneWidget);
    expect(find.byType(PlayerCard), findsNothing);

    await tester.enterText(find.byType(TextField), '2468');
    expect(find.byTooltip('Sign out'), findsNothing);
    await tester.tap(find.byTooltip('Exit player profile'));
    await tester.pumpAndSettle();
    expect(find.text('Choose a player'), findsOneWidget);
    expect(find.byTooltip('Sign out'), findsOneWidget);
    expect(find.text('Unlock profile'), findsNothing);

    await tester.tap(find.text('Ralf Andre Messi'));
    await tester.pumpAndSettle();
    expect(
      tester.widget<TextField>(find.byType(TextField)).controller!.text,
      isEmpty,
    );
    expect(find.byType(PlayerCard), findsNothing);
  });

  testWidgets('Guardian notification route selects a safe default schedule', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(
          home: GuardianPortalScreen(
            initialTabIndex: 1,
            selectDefaultPlayer: true,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.byType(NavigationBar), findsOneWidget);
    expect(
      tester.widget<NavigationBar>(find.byType(NavigationBar)).selectedIndex,
      1,
    );
    expect(find.text('Schedule'), findsWidgets);
  });
}
