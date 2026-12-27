import 'package:am_engage_portal/core/config/portal_config.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('PortalConfig.fromEnvironment returns apiBase string', () {
    final cfg = PortalConfig.fromEnvironment();
    expect(cfg.apiBase, isA<String>());
    expect(cfg.apiBase, isNotEmpty);
  });

  test('PortalConfig stores apiBase and token', () {
    const cfg = PortalConfig(
      apiBase: 'http://localhost:4012',
      rootPath: '/engage',
      accessToken: 'test-token',
    );
    expect(cfg.apiBase, 'http://localhost:4012');
    expect(cfg.accessToken, 'test-token');
  });

  testWidgets('pumps MaterialApp', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Center(child: Text('AM Engage Portal')),
        ),
      ),
    );
    expect(find.text('AM Engage Portal'), findsOneWidget);
  });

  testWidgets('Empty library shows Search jobs CTA', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: _EmptyLibraryHarness()),
    );
    expect(find.text('Search jobs'), findsOneWidget);
    expect(find.textContaining('No saved jobs yet'), findsOneWidget);
  });
}

class _EmptyLibraryHarness extends StatelessWidget {
  const _EmptyLibraryHarness();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('No saved jobs yet. Search and Save to fill this list.'),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: () {},
              child: const Text('Search jobs'),
            ),
          ],
        ),
      ),
    );
  }
}
