import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:footpath_cebu/domain/entities/user_profile.dart';
import 'package:footpath_cebu/presentation/screens/portal_shell_screen.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';

void main() {
  for (final (size, scale) in [
    (const Size(390, 844), 1.0),
    (const Size(320, 568), 2.0),
  ]) {
    for (final role in ['COACH', 'COORDINATOR']) {
      testWidgets(
        '$role destinations remain usable after resizing the portal at ${scale}x text',
        (tester) async {
          final profile = UserProfile(
            id: '1',
            email: 'staff@example.com',
            firstName: 'Club',
            lastName: 'Staff',
            role: role,
            roleDisplay: role,
          );
          final coach = role == 'COACH';
          tester.view.devicePixelRatio = 1;
          tester.view.physicalSize = size;
          addTearDown(tester.view.reset);
          await tester.pumpWidget(
            ProviderScope(
              child: MaterialApp(
                theme: AppTheme.light(),
                builder: (context, child) => MediaQuery(
                  data: MediaQuery.of(
                    context,
                  ).copyWith(textScaler: TextScaler.linear(scale)),
                  child: child!,
                ),
                home: coach
                    ? CoachPortalScreen(profile: profile)
                    : CoordinatorPortalScreen(profile: profile),
              ),
            ),
          );
          await tester.pumpAndSettle();
          final bar = find.byType(NavigationBar);
          final destinations = tester
              .widget<NavigationBar>(bar)
              .destinations
              .length;
          expect(destinations, coach ? 4 : 5);
          for (var i = 0; i < destinations; i++) {
            await tester.tap(find.byType(NavigationDestination).at(i));
            await tester.pumpAndSettle();
            expect(tester.widget<NavigationBar>(bar).selectedIndex, i);
            expect(tester.takeException(), isNull);
          }
          await tester.tap(
            find.byType(NavigationDestination).at(coach ? 0 : 1),
          );
          await tester.pumpAndSettle();
          final query = find.byType(TextField).first;
          await tester.enterText(query, 'searchterm');
          await tester.pumpAndSettle();
          tester.view.physicalSize = const Size(1152, 680);
          await tester.pumpAndSettle();
          final rail = tester.widget<NavigationRail>(
            find.byType(NavigationRail),
          );
          expect(rail.extended, isTrue);
          expect(rail.selectedIndex, coach ? 0 : 1);
          expect(
            tester.widget<TextField>(query).controller!.text,
            'searchterm',
          );
          await tester.tap(find.byTooltip('Clear search'));
          await tester.pumpAndSettle();
          expect(tester.widget<TextField>(query).controller!.text, isEmpty);
          tester.view.physicalSize = const Size(800, 320);
          await tester.pumpAndSettle();
          expect(
            tester
                .widget<NavigationRail>(find.byType(NavigationRail))
                .scrollable,
            isTrue,
          );
          expect(tester.takeException(), isNull);
        },
      );
    }
  }
}
