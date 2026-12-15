import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:footpath_cebu/domain/entities/injury_record.dart';
import 'package:footpath_cebu/presentation/screens/injury_history_screen.dart';
import 'package:footpath_cebu/presentation/widgets/injury_attachment.dart';

void main() {
  /// Repository providers default to the in-memory mocks in a test
  /// environment; the mock seeds two confirmed injuries for player p1.
  Future<void> pump(
    WidgetTester tester, {
    bool readOnly = false,
    PickInjuryFile? picker,
  }) async {
    await tester.binding.setSurfaceSize(const Size(520, 1600));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          if (picker != null) pickInjuryFileProvider.overrideWithValue(picker),
        ],
        child: MaterialApp(
          home: InjuryHistoryScreen(
            playerId: 'p1',
            playerName: 'Rhobert Ronaldo',
            readOnly: readOnly,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('lists the player\'s injuries with status chips', (tester) async {
    await pump(tester);

    expect(find.text('Injuries - Rhobert Ronaldo'), findsOneWidget);
    expect(find.text('Sprained ankle'), findsOneWidget);
    expect(find.text('Bruised knee'), findsOneWidget);
    expect(find.text('Recovering'), findsOneWidget);
    expect(find.text('Recovered'), findsOneWidget);
    expect(find.text('Confirmed'), findsNWidgets(2));
  });

  testWidgets('a player with no records sees the empty state', (tester) async {
    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(
          home: InjuryHistoryScreen(
            playerId: 'p2',
            playerName: 'Ralf Andre Messi',
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.text('No injury reports. Tap "Report Injury" to submit one.'),
      findsOneWidget,
    );
  });

  testWidgets('the player can add an injury end-to-end', (tester) async {
    await pump(tester);

    await tester.tap(find.text('Report Injury'));
    await tester.pumpAndSettle();

    expect(find.text('Type'), findsOneWidget);
    expect(find.text('Severity'), findsOneWidget);
    expect(find.text('Notes'), findsOneWidget);
    expect(find.text('Submit'), findsOneWidget);
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'What happened? *'),
      'Hamstring strain',
    );
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    await tester.pumpAndSettle();
    expect(find.text('Review and submit'), findsOneWidget);
    await tester.tap(find.widgetWithText(FilledButton, 'Submit report'));
    await tester.pumpAndSettle();

    expect(
      find.text('Injury report submitted for confirmation.'),
      findsOneWidget,
    );
    expect(find.text('Hamstring strain'), findsOneWidget);
    expect(find.text('Pending confirmation'), findsOneWidget);
  });

  testWidgets(
    'reports show the limit, support replacement and keep the selected PDF through review',
    (tester) async {
      var selections = 0;
      await pump(
        tester,
        picker: ({required bool gallery}) async {
          if (++selections == 1) {
            throw const FormatException('File must not exceed 50 MB.');
          }
          return InjuryUpload(
            bytes: Uint8List(2048),
            contentType: gallery ? 'image/jpeg' : 'application/pdf',
            name: gallery ? 'ankle.jpg' : 'certificate.pdf',
          );
        },
      );
      Future<void> tap(String text) async {
        final target = find.text(text);
        await tester.ensureVisible(target);
        await tester.tap(target);
        await tester.pumpAndSettle();
      }

      await tap('Report Injury');
      await tap('Continue');
      await tap('Continue');
      expect(find.text('PDF, JPG or PNG, max 50 MB.'), findsOneWidget);
      await tap('Attach file');
      expect(find.text('File must not exceed 50 MB.'), findsOneWidget);
      await tap('Photo library');
      expect(find.textContaining('ankle.jpg'), findsOneWidget);
      await tap('Remove file');
      expect(find.textContaining('ankle.jpg'), findsNothing);
      await tap('Photo library');
      await tap('Replace file');
      await tester.enterText(
        find.widgetWithText(TextField, 'What happened? *'),
        'Foot strain',
      );
      await tap('Continue');
      expect(find.textContaining('certificate.pdf'), findsOneWidget);
      expect(find.textContaining('2 KB'), findsOneWidget);
      await tap('Submit report');
      await tap('Save attached PDF');
      expect(find.text('Save private PDF?'), findsOneWidget);
      await tap('Cancel');
      await tap('Foot strain');
      await tap('Continue');
      await tap('Continue');
      await tap('Remove file');
      await tap('Continue');
      expect(find.text('Remove on save'), findsOneWidget);
      await tap('Save changes');
      expect(find.text('Save attached PDF'), findsNothing);
    },
  );

  testWidgets('an empty description blocks the save', (tester) async {
    await pump(tester);

    await tester.tap(find.text('Report Injury'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    await tester.pumpAndSettle();

    expect(
      find.text('Describe what happened before continuing.'),
      findsOneWidget,
    );
    // The sheet stayed open — nothing was saved.
    expect(find.widgetWithText(FilledButton, 'Continue'), findsOneWidget);
  });

  testWidgets('confirmed injuries use the recovery approval workflow', (
    tester,
  ) async {
    await pump(tester);

    await tester.tap(find.text('Sprained ankle'));
    await tester.pumpAndSettle();

    expect(find.text('Request Recovery Update'), findsOneWidget);
    expect(
      find.text('The Coordinator must approve this change.'),
      findsOneWidget,
    );
    expect(find.text('Submit Update'), findsOneWidget);
  });

  testWidgets('read-only mode hides the FAB and blocks editing', (
    tester,
  ) async {
    await pump(tester, readOnly: true);

    expect(find.text('Report Injury'), findsNothing);
    expect(find.byType(FloatingActionButton), findsNothing);

    await tester.tap(find.text('Sprained ankle'));
    await tester.pumpAndSettle();
    expect(find.text('Request Recovery Update'), findsNothing);
  });
}
