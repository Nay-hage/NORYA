import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:multimedia_ai/core/theme/norya_motion.dart';

void main() {
  testWidgets('reduced-motion preferences disable decorative transitions', (
    tester,
  ) async {
    late Duration fast;
    late Duration standard;
    late Duration emphasized;

    await tester.pumpWidget(
      MaterialApp(
        home: MediaQuery(
          data: const MediaQueryData(disableAnimations: true),
          child: Builder(
            builder: (context) {
              fast = NoryaMotion.fast(context);
              standard = NoryaMotion.standard(context);
              emphasized = NoryaMotion.emphasized(context);
              return const SizedBox();
            },
          ),
        ),
      ),
    );

    expect(fast, Duration.zero);
    expect(standard, Duration.zero);
    expect(emphasized, Duration.zero);
  });
}
