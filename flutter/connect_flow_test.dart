// Automated L3 flow (dashboard-owned) — CONNECT TO SERVER.
// Injected by dash.run_l3_flutter(flow='connect'), then the Manager repo is restored byte-for-byte.
//
// Flow: launch → the app auto-configures the server+token from the --dart-defines → it connects over
//       the transport → open the SERVER DETAILS page and wait for real SERVER information to load
//       (the ServerTextDetailsCard shows "General information" once the backend answered; it shows
//       "No data" if the app never reached the server). This exercises the server/system endpoints —
//       distinct from the `services` flow (which loads the service list) — so a green here is honest
//       proof the app connected to the *server* over the transport.
//
// See providers_flow_test.dart for the hard-won notes (no pumpAndSettle; default frame policy;
// restore ErrorWidget.builder; ffmpeg x11grab screenshots).

import 'dart:io';

import 'package:flutter/gestures.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import 'package:selfprivacy/main.dart' as app;
import 'package:selfprivacy/ui/pages/providers/providers.dart';
import 'package:selfprivacy/ui/pages/server/server_details.dart';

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

/// As [pumpUntil], and between two looks the mouse wheel is turned over [page]: a list builds no widget for what is far
/// below the window, and since a server has its monitoring on from the install (req 218) the usage charts are above the
/// card this flow waits for. Once it is there it is brought into the window (what is filmed shows it).
Future<bool> wheelUntil(
  WidgetTester tester,
  Finder finder, {
  required Finder page,
  Duration timeout = const Duration(seconds: 30),
  Duration step = const Duration(milliseconds: 400),
}) async {
  final TestPointer wheel = TestPointer(7, PointerDeviceKind.mouse);
  final deadline = DateTime.now().add(timeout);
  while (DateTime.now().isBefore(deadline)) {
    await tester.pump(step);
    if (finder.evaluate().isNotEmpty) {
      await tester.ensureVisible(finder.first);
      await tester.pump(const Duration(milliseconds: 800));
      return true;
    }
    if (page.evaluate().isNotEmpty) {
      final Offset at = tester.getCenter(page.first);
      await tester.sendEventToBinding(wheel.hover(at));
      await tester.sendEventToBinding(wheel.scroll(const Offset(0, 160)));
    }
  }
  return false;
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
    final label = '${(++shotSeq).toString().padLeft(2, '0')}-$name';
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

  testWidgets('Connect to server over the transport (automated)', (tester) async {
    try {
      app.main();
      await tester.pump(const Duration(seconds: 3)); // boot; do NOT settle (animates while connecting)
      await shot(tester, 'launch');

      final onProviders = await pumpUntil(tester, find.byType(ProvidersPage),
          timeout: const Duration(seconds: 180));
      await shot(tester, 'providers');
      expect(onProviders, isTrue,
          reason: 'App never reached the Providers screen — it could not connect to the backend '
              'over the transport within 180s.');

      // Open the Server details page (tap the "Server" card on Providers).
      expect(find.text('Server'), findsWidgets, reason: 'no Server card on the Providers page');
      await tester.tap(find.text('Server').first);
      expect(await pumpUntil(tester, find.byType(ServerDetailsPage), timeout: const Duration(seconds: 30)),
          isTrue,
          reason: 'Server details page did not open');

      // Honest proof of connection to the SERVER: real server information loads over the transport.
      // ServerTextDetailsCard shows "General information" once server details arrive (else "No data").
      final serverInfo = await wheelUntil(tester, find.text('General information'),
          page: find.byType(ServerDetailsPage), timeout: const Duration(seconds: 90));
      await shot(tester, 'server-details');
      expect(serverInfo, isTrue,
          reason: 'Server details never loaded ("General information" absent) within 90s — the app '
              'reached the UI but did not actually connect to the server over the transport.');
    } finally {
      ErrorWidget.builder = defaultErrorBuilder;
    }
  });
}
