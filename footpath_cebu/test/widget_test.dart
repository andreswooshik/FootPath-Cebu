// Smoke test for the login screen. Pumps LoginScreen directly (no Firebase
// initialization is needed until the sign-in button is pressed). The screen
// reads its controller through Riverpod, so it must sit inside a
// ProviderScope; the repository providers default to the in-memory mocks in
// a debug/test environment (see core/di/providers.dart).

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:footpath_cebu/core/di/providers.dart';
import 'package:footpath_cebu/domain/entities/user_profile.dart';
import 'package:footpath_cebu/domain/usecases/restore_session.dart';
import 'package:footpath_cebu/presentation/screens/login_screen.dart';
import 'package:footpath_cebu/presentation/screens/session_bootstrap_screen.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';

class _FailedRestore implements RestoreSession {
  @override
  Future<UserProfile?> call() async =>
      throw Exception('Connection unavailable');
}

void main() {
  testWidgets('session recovery reaches sign-in on a short screen at 2x text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(568, 320);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [restoreSessionProvider.overrideWithValue(_FailedRestore())],
        child: MaterialApp(
          theme: AppTheme.light(),
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(2)),
            child: child!,
          ),
          home: const SessionBootstrapScreen(),
        ),
      ),
    );
    expect(find.text('Restoring your session...'), findsOneWidget);
    await tester.pumpAndSettle();
    expect(find.text('We could not restore your session.'), findsOneWidget);
    final action = find.text('Continue to sign in');
    await tester.ensureVisible(action);
    await tester.pumpAndSettle();
    await tester.tap(action);
    await tester.pumpAndSettle();
    expect(find.byType(LoginScreen), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('Login screen renders email/password fields and button', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(theme: AppTheme.light(), home: const LoginScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('FootPath Cebu'), findsOneWidget);
    expect(find.byType(TextField), findsNWidgets(2));
    expect(find.text('Email'), findsOneWidget);
    expect(find.text('Password'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Sign In'), findsOneWidget);

    final fields = tester
        .widgetList<TextField>(find.byType(TextField))
        .toList();
    expect(fields.first.textInputAction, TextInputAction.next);
    expect(fields.first.autofillHints, contains(AutofillHints.email));
    expect(fields.last.textInputAction, TextInputAction.done);
    expect(fields.last.autofillHints, contains(AutofillHints.password));
    expect(find.byTooltip('Show password'), findsOneWidget);
  });

  testWidgets('Login screen supports a compact phone at enlarged text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 568);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light(),
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(2)),
            child: child!,
          ),
          home: const LoginScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('FootPath Cebu'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Sign In'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'wide sign-in keeps reset guidance and password controls reachable',
    (tester) async {
      tester.view.physicalSize = const Size(1180, 740);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(
        ProviderScope(
          child: MaterialApp(
            theme: AppTheme.light(),
            home: const LoginScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        tester.getSize(find.byType(TextField).first).width,
        lessThanOrEqualTo(396),
      );
      await tester.tap(find.byTooltip('Show password'));
      await tester.pumpAndSettle();
      expect(
        tester.widget<TextField>(find.byType(TextField).last).obscureText,
        isFalse,
      );
      await tester.tap(find.text('Forgot password?'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Enter your email'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}
