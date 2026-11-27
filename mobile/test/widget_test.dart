import 'package:flutter_test/flutter_test.dart';
import 'package:nova_ai/main.dart';

void main() {
  testWidgets('NOVA AI app smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const NovaAIApp());
    expect(find.text('NOVA AI'), findsOneWidget);
  });
}
