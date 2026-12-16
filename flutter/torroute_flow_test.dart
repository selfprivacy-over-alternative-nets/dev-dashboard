// Automated L3 flow (dashboard-owned) — THE SECOND WAY IN, CHOSEN IN THE APP (req 214).
// Against a server with a public name AND Tor on: the app is built for its name (HTTPS_DOMAIN + API_TOKEN).
//
// TORROUTE_PHASE=choose   — the name answers. The app connects over https, learns the server's onion address FROM THE
//                           SERVER (system.settings.tor), and only then shows the one icon top right; the sheet names
//                           both ways (api.<domain> and the onion, EXPECT_ONION); "Tor" takes this device over Tor; the
//                           Nextcloud page then shows Nextcloud's own onion link (EXPECT_NC_ONION).
// TORROUTE_PHASE=tor-only — run after `choose`, with the same app data (XDG_DATA_HOME) and the public name made to lead
//                           nowhere (the runner points it at an unroutable address): the app starts on the way it kept,
//                           Tor, and real server details load — over Tor alone.
//
// See providers_flow_test.dart for the hard-won notes (no pumpAndSettle; default frame policy;
// restore ErrorWidget.builder; ffmpeg x11grab screenshots).

import 'dart:io';

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import 'package:selfprivacy/main.dart' as app;
import 'package:selfprivacy/ui/pages/providers/providers.dart';
import 'package:selfprivacy/ui/pages/server/server_details.dart';
import 'package:selfprivacy/ui/pages/services/service.dart';
import 'package:selfprivacy/ui/pages/services/services.dart';

Future<bool> pumpUntil(
  WidgetTester tester,
  Finder finder, {
  Duration timeout = const Duration(seconds: 30),
  Duration step = const Duration(milliseconds: 400),
}) async {
  final deadline = DateTime.now().add(timeout);
  while (DateTime.now().isBefore(deadline)) {
    await tester.pump(step);
    if (finder.evaluate().isNotEmpty) return true;
  }
  return false;
}

/// [pumpUntil] on a page longer than the window, as the server's details page is once the server has monitoring (its
/// resource charts come first): the page's list moves down a little at each step, and back to the top at its end, so
/// a card below the charts is built and seen while its data is still on the way.
Future<bool> scrollPageUntil(
  WidgetTester tester,
  Finder page,
  Finder finder, {
  Duration timeout = const Duration(seconds: 30),
}) async {
  final deadline = DateTime.now().add(timeout);
  while (DateTime.now().isBefore(deadline)) {
    await tester.pump(const Duration(milliseconds: 400));
    if (finder.evaluate().isNotEmpty) return true;
    final Finder list = find.descendant(of: page, matching: find.byType(Scrollable));
    if (list.evaluate().isEmpty) continue;
    final ScrollPosition at = tester.state<ScrollableState>(list.first).position;
    at.jumpTo(at.pixels >= at.maxScrollExtent ? 0 : (at.pixels + 200).clamp(0.0, at.maxScrollExtent));
  }
  return finder.evaluate().isNotEmpty;
}

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  // ./dash record (FR198): every pointer event the flow sends — a tap's press and release, a drag's moves, the mouse wheel —, with
  // the wall clock's time and its place in the window's pixels. The flow's taps move no mouse on the filmed screen; the recorder
  // draws one from these (tools/rec_render.py parts --pointer). Not set (dash's L3 runs): nothing is printed.
  if (Platform.environment['SP_REC_POINTER'] == '1') {
    GestureBinding.instance.pointerRouter.addGlobalRoute((PointerEvent e) {
      final String? kind = e is PointerDownEvent ? 'down'
          : e is PointerUpEvent ? 'up'
          : e is PointerMoveEvent ? 'move'
          : e is PointerHoverEvent ? 'hover'
          : e is PointerScrollEvent ? 'scroll'
          : null;
      if (kind == null) return;
      final double dpr = binding.platformDispatcher.implicitView?.devicePixelRatio ?? 1.0;
      // ignore: avoid_print
      print('@@pointer ${(DateTime.now().microsecondsSinceEpoch / 1e6).toStringAsFixed(6)} $kind '
          '${(e.position.dx * dpr).toStringAsFixed(1)} ${(e.position.dy * dpr).toStringAsFixed(1)}');
    });
  }
  if (Platform.environment['FRAME_POLICY_LIVE'] == '1') {
    binding.framePolicy = LiveTestWidgetsFlutterBindingFramePolicy.fullyLive;
  }

  final ErrorWidgetBuilder defaultErrorBuilder = ErrorWidget.builder;

  final String phase = Platform.environment['TORROUTE_PHASE'] ?? '';
  final String onion = Platform.environment['EXPECT_ONION'] ?? '';
  final String ncOnion = Platform.environment['EXPECT_NC_ONION'] ?? '';
  final String? shotDir = Platform.environment['SHOT_DIR'];
  final String display = Platform.environment['DISPLAY'] ?? ':99';
  final String shotSize = Platform.environment['SHOT_SIZE'] ?? '1280x800';
  int shotSeq = 0;
  // When the app's screen is filmed (./dash record, req 219), a screen worth a picture stays this long: a flow goes on
  // the moment its check holds, too fast to watch. Not set (dash's L3 runs): no wait.
  final int shotHoldMs = int.tryParse(Platform.environment['SHOT_HOLD_MS'] ?? '') ?? 0;

  Future<void> shot(WidgetTester tester, String name) async {
    for (var i = 0; i < 4; i++) {
      await tester.pump(const Duration(milliseconds: 120));
    }
    if (shotHoldMs > 0) {
      await tester.pump(Duration(milliseconds: shotHoldMs));
    }
    if (shotDir == null) return;
    final label = '$phase-${(++shotSeq).toString().padLeft(2, '0')}-$name';
    final path = '$shotDir/$label.png';
    try {
      final r = await Process.run('ffmpeg', <String>[
        '-y', '-f', 'x11grab', '-video_size', shotSize, '-i', display,
        '-frames:v', '1', path,
      ]);
      // ignore: avoid_print
      print(r.exitCode == 0
          ? '[shot] $label -> $path'
          : '[shot] $label FAILED (ffmpeg ${r.exitCode}): ${r.stderr}');
    } catch (e) {
      // ignore: avoid_print
      print('[shot] $label errored: $e');
    }
  }

  final Finder routeButton = find.byKey(const ValueKey('routeChoice'));

  Future<void> toProviders(WidgetTester tester) async {
    app.main();
    await tester.pump(const Duration(seconds: 3)); // boot; do NOT settle (animates while connecting)
    final onProviders = await pumpUntil(tester, find.byType(ProvidersPage),
        timeout: const Duration(seconds: 180));
    await shot(tester, 'providers');
    expect(onProviders, isTrue, reason: 'the app never reached the Providers page within 180 s');
  }

  Future<void> nextcloudShowsItsOnion(WidgetTester tester) async {
    await tester.tap(find.text('Services').first);
    expect(await pumpUntil(tester, find.byType(ServicesPage)), isTrue, reason: 'Services did not open');
    final tile = find.text('Nextcloud');
    expect(await pumpUntil(tester, tile, timeout: const Duration(seconds: 120)), isTrue,
        reason: 'the service list never loaded (no Nextcloud tile within 120 s)');
    await tester.tap(tile.first);
    expect(await pumpUntil(tester, find.byType(ServicePage)), isTrue, reason: "Nextcloud's page did not open");
    final link = await pumpUntil(tester, find.text(ncOnion), timeout: const Duration(seconds: 30));
    await shot(tester, 'nextcloud');
    expect(link, isTrue,
        reason: "over Tor, Nextcloud's page shows its own onion link ($ncOnion) — not found");
  }

  testWidgets('The second way in, chosen in the app — phase $phase', (tester) async {
    expect(phase, anyOf('choose', 'tor-only'), reason: 'TORROUTE_PHASE=choose|tor-only');
    expect(onion.endsWith('.onion') && ncOnion.endsWith('.onion') && onion != ncOnion, isTrue,
        reason: "EXPECT_ONION and EXPECT_NC_ONION: the API's and Nextcloud's onion addresses (two different ones)");
    try {
      await toProviders(tester);

      if (phase == 'choose') {
        // the icon comes only once the app has learnt the onion address from the server
        final learnt = await pumpUntil(tester, routeButton, timeout: const Duration(seconds: 120));
        await shot(tester, 'icon');
        expect(learnt, isTrue, reason: 'no icon top right within 120 s: the app did not learn the onion address');
        expect(find.byTooltip('This server is reached over the internet'), findsWidgets);

        await tester.tap(routeButton.first);
        expect(await pumpUntil(tester, find.text('Reach this server over')), isTrue, reason: 'the sheet did not open');
        expect(find.text('api.example.org'), findsOneWidget, reason: 'the sheet names the public way');
        expect(find.text(onion), findsOneWidget, reason: 'the sheet names the onion address the server told');
        await tester.tap(find.byKey(const ValueKey('routeTor')));
        await tester.pump(const Duration(seconds: 1));
        await shot(tester, 'sheet-tor');
        await tester.tapAt(const Offset(8, 8)); // outside the sheet: it closes
        expect(await pumpUntil(tester, find.byTooltip('This server is reached over Tor')), isTrue,
            reason: 'after choosing Tor the icon does not say Tor');

        await nextcloudShowsItsOnion(tester);
      } else {
        // the public name leads nowhere now: everything below comes over Tor
        expect(await pumpUntil(tester, find.byTooltip('This server is reached over Tor')), isTrue,
            reason: 'the app did not keep the way it was given (Tor)');
        await tester.tap(find.text('Server').first);
        expect(await pumpUntil(tester, find.byType(ServerDetailsPage)), isTrue, reason: 'Server details did not open');
        final info = await scrollPageUntil(tester, find.byType(ServerDetailsPage), find.text('General information'),
            timeout: const Duration(seconds: 120));
        await shot(tester, 'server-details');
        expect(info, isTrue, reason: 'server details never loaded over Tor within 120 s');
      }
    } finally {
      ErrorWidget.builder = defaultErrorBuilder;
    }
  });
}
