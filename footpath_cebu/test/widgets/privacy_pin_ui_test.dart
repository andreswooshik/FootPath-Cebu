import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:footpath_cebu/presentation/widgets/privacy_pin_ui.dart';

void main() {
  testWidgets('PIN slots mask input and expand for a six-digit PIN', (
    tester,
  ) async {
    final controller = TextEditingController();
    addTearDown(controller.dispose);
    String? submitted;

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: PrivacyPinField(
            controller: controller,
            label: 'Privacy PIN',
            textInputAction: TextInputAction.done,
            onSubmitted: (pin) => submitted = pin,
          ),
        ),
      ),
    );

    expect(
      find.byWidgetPredicate((widget) => widget is Text && widget.data == ''),
      findsNWidgets(4),
    );
    await tester.enterText(find.byType(TextField), '12x34567');
    await tester.pump();
    expect(controller.text, '123456');
    expect(find.text('\u2022'), findsNWidgets(6));
    expect(
      tester.widget<TextField>(find.byType(TextField)).obscureText,
      isTrue,
    );

    await tester.tap(find.text('Show PIN'));
    await tester.pump();
    expect(find.text('6'), findsOneWidget);
    await tester.tap(find.text('Hide PIN'));
    await tester.pump();
    expect(find.text('6'), findsNothing);

    expect(
      tester.widget<TextField>(find.byType(TextField)).focusNode!.hasFocus,
      isTrue,
    );
    await tester.testTextInput.receiveAction(TextInputAction.done);
    expect(submitted, '123456');
  });
}
