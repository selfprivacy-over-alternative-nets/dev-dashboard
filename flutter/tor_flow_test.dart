// Automated flow (dashboard-owned) — THE SECOND WAY IN, AS THE APP SHOWS IT (req 214; verify item 30, req 227).
// What this fork changed in the app, for `./dash record`'s app recordings: the developers see it, not only upstream's screens.
// The server's ways in are TOR_WAYS (record.py reads them from the server's install line); the address the app is built for is
// the one ./dash app gets (HTTPS_DOMAIN [+ HTTPS_APEX], or ONION_DOMAIN for a server whose one way in is Tor):
//
// TOR_WAYS=both — a name AND an onion address: the app starts on the name, over the internet. Once it has learnt the onion address
//                 FROM THE SERVER, the globe shows top right; the sheet names both ways; Tor chosen → the icon is a lock, the
//                 server's details come over Tor, Nextcloud's page shows its own onion link; Server ▸ Settings ▸ Onion service (Tor):
//                 on, the address; switching it off while this device goes over Tor asks first (cancelled); back to Internet.
// TOR_WAYS=only — Tor is the only way in (the app is built for the onion address): no globe (there is no second way); the
//                 Onion service switch is on and says it stays on.
// TOR_WAYS=off  — no Tor on the server (--no-tor): no globe; the Onion service switch is there, off.
//
// Nothing is changed on the server: the one switch it touches is answered Cancel. With both, it ends on Internet again (the choice
// is kept for the next start, and the flows after it go over the internet).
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
import 'package:selfprivacy/ui/pages/server/settings/server_settings.dart';
import 'package:selfprivacy/ui/pages/services/service.dart';
import 'package:selfprivacy/ui/pages/services/services.dart';

// the values the app was built with (--dart-define-from-file): the same in this test
const String httpsDomain = String.fromEnvironment('HTTPS_DOMAIN');
const bool httpsApex = bool.hasEnvironment('HTTPS_APEX');
const String onionDomain = String.fromEnvironment('ONION_DOMAIN');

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

Future<bool> pumpUntilGone(
  WidgetTester tester,
  Finder finder, {
  Duration timeout = const Duration(seconds: 10),
}) async {
  final deadline = DateTime.now().add(timeout);
  while (DateTime.now().isBefore(deadline)) {
    await tester.pump(const Duration(milliseconds: 300));
    if (finder.evaluate().isEmpty) return true;
  }
  return false;
}

/// [pumpUntil] on a page longer than the window (the server's details page shows its resource charts first, since the server has
/// monitoring from the install): the page's list moves down a little at each step, and back to the top at its end, so a part below
/// is built and seen while its data is still on the way. Once it is there it is brought into the window (what is filmed shows it).
Future<bool> scrollPageUntil(
  WidgetTester tester,
  Finder page,
  Finder finder, {
  Duration timeout = const Duration(seconds: 30),
}) async {
  final deadline = DateTime.now().add(timeout);
  while (DateTime.now().isBefore(deadline)) {
    await tester.pump(const Duration(milliseconds: 400));
    if (finder.evaluate().isNotEmpty) {
      await tester.ensureVisible(finder.first);
      await tester.pump(const Duration(milliseconds: 600));
      return true;
    }
    final Finder list = find.descendant(of: page, matching: find.byType(Scrollable));
    if (list.evaluate().isEmpty) continue;
    final ScrollPosition at = tester.state<ScrollableState>(list.first).position;
    at.jumpTo(at.pixels >= at.maxScrollExtent ? 0 : (at.pixels + 200).clamp(0.0, at.maxScrollExtent));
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

  final String ways = Platform.environment['TOR_WAYS'] ?? '';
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
    final label = 'tor-$ways-${(++shotSeq).toString().padLeft(2, '0')}-$name';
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

  // the app's own words (assets/translations/en.json: tor_route.*, server.tor.*)
  const String nowInternet = 'This server is reached over the internet';
  const String nowTor = 'This server is reached over Tor';
  const String torTitle = 'Onion service (Tor)';
  final Finder routeButton = find.byKey(const ValueKey('routeChoice'));
  final Finder onionText = find.textContaining(RegExp(r'^[a-z2-7]{56}\.onion$'));
  final Finder torTile = find.ancestor(of: find.text(torTitle), matching: find.byType(SwitchListTile));
  final String internetHost = httpsApex ? httpsDomain : 'api.$httpsDomain';

  /// Over a place with the mouse: what a hover shows there (a tooltip) is on the screen, and the drawn pointer goes there.
  Future<void> hoverOver(WidgetTester tester, TestGesture mouse, Finder what) async {
    await mouse.moveTo(tester.getCenter(what.first));
    await tester.pump(const Duration(milliseconds: 900));
  }

  /// The globe's sheet: the way chosen, the sheet closed again, the icon saying so.
  Future<void> choose(WidgetTester tester, {required bool tor}) async {
    await tester.tap(routeButton.first);
    expect(await pumpUntil(tester, find.text('Reach this server over')), isTrue, reason: 'the sheet did not open');
    await tester.tap(find.byKey(ValueKey(tor ? 'routeTor' : 'routeInternet')));
    await tester.pump(const Duration(seconds: 1));
    await shot(tester, tor ? 'sheet-tor' : 'sheet-internet');
    await tester.tapAt(const Offset(640, 40)); // above the sheet: it closes
    expect(await pumpUntil(tester, find.byTooltip(tor ? nowTor : nowInternet)), isTrue,
        reason: 'after choosing ${tor ? 'Tor' : 'Internet'} the icon top right does not say so');
  }

  /// Providers ▸ Server: its details, loaded from the server the way this device goes now.
  Future<void> serverDetails(WidgetTester tester, String name) async {
    await tester.tap(find.text('Server').first);
    expect(await pumpUntil(tester, find.byType(ServerDetailsPage)), isTrue, reason: 'Server details did not open');
    final bool info = await scrollPageUntil(tester, find.byType(ServerDetailsPage), find.text('General information'),
        timeout: const Duration(seconds: 120));
    await shot(tester, name);
    expect(info, isTrue, reason: "the server's details never loaded within 120 s");
  }

  /// Server ▸ Settings ▸ Onion service (Tor), on the screen: the switch on or off, as [on] says it is on this server.
  Future<void> torSetting(WidgetTester tester, {required bool on}) async {
    expect(await scrollPageUntil(tester, find.byType(ServerDetailsPage), find.text('Server settings')), isTrue,
        reason: 'no Server settings on the server page');
    await tester.tap(find.text('Server settings').first);
    expect(await pumpUntil(tester, find.byType(ServerSettingsPage)), isTrue, reason: 'Server settings did not open');
    expect(await scrollPageUntil(tester, find.byType(ServerSettingsPage), torTile, timeout: const Duration(seconds: 90)), isTrue,
        reason: 'no "$torTitle" switch in Server ▸ Settings within 90 s (an API without Tor shows none)');
    // the switch shows what the server says once its settings came (before that: no data)
    expect(await pumpUntil(tester, find.descendant(of: torTile, matching: on ? onionText : find.text('Also reachable over Tor, at an onion address of its own')),
            timeout: const Duration(seconds: 60)), isTrue,
        reason: on ? 'the switch does not show the onion address' : 'the switch does not show its hint');
    expect(tester.widget<SwitchListTile>(torTile.first).value, on, reason: 'the Onion service switch is ${on ? 'off' : 'on'} — the server says ${on ? 'on' : 'off'}');
    await tester.ensureVisible(torTile.first);
    await tester.pump(const Duration(milliseconds: 600));
  }

  testWidgets('The second way in, as the app shows it — TOR_WAYS=$ways', (tester) async {
    expect(ways, anyOf('both', 'only', 'off'), reason: 'TOR_WAYS=both|only|off (./dash record sets it from the server\'s install line)');
    expect(ways == 'only' ? onionDomain.endsWith('.onion') : httpsDomain.isNotEmpty, isTrue,
        reason: ways == 'only' ? 'a server with Tor as its only way in: the app is built for its onion address (ONION_DOMAIN)'
            : 'the app is built for the server\'s name (HTTPS_DOMAIN), not its onion address');
    try {
      app.main();
      await tester.pump(const Duration(seconds: 3)); // boot; do NOT settle (animates while connecting)
      final onProviders = await pumpUntil(tester, find.byType(ProvidersPage), timeout: const Duration(seconds: 180));
      await shot(tester, 'providers');
      expect(onProviders, isTrue, reason: 'the app never reached the Providers page within 180 s');
      final TestGesture mouse = await tester.createGesture(kind: PointerDeviceKind.mouse);
      await mouse.addPointer(location: const Offset(640, 360));

      if (ways == 'both') {
        // the globe comes only once the app has learnt the onion address from the server (system.settings.tor): it starts on the name
        final bool learnt = await pumpUntil(tester, routeButton, timeout: const Duration(seconds: 120));
        expect(learnt, isTrue, reason: 'no globe top right within 120 s: the app did not learn the onion address');
        expect(find.byTooltip(nowInternet), findsWidgets, reason: 'the app starts on the internet, at the name — not over Tor');
        await hoverOver(tester, mouse, routeButton);
        await shot(tester, 'globe');

        await tester.tap(routeButton.first);
        expect(await pumpUntil(tester, find.text('Reach this server over')), isTrue, reason: 'the sheet did not open');
        expect(find.descendant(of: find.byKey(const ValueKey('routeInternet')), matching: find.text(internetHost)), findsOneWidget,
            reason: 'the sheet names the way over the internet ($internetHost)');
        expect(find.descendant(of: find.byKey(const ValueKey('routeTor')), matching: onionText), findsOneWidget,
            reason: 'the sheet names the onion address the server told');
        expect(await pumpUntil(tester, find.text('Tor is running on this device'), timeout: const Duration(seconds: 10)), isTrue,
            reason: 'the sheet does not find Tor on this computer (127.0.0.1:9050)');
        await shot(tester, 'sheet');
        await tester.tapAt(const Offset(640, 40)); // closed: the same choice again, as anyone makes it
        await tester.pump(const Duration(milliseconds: 800));
        await choose(tester, tor: true);
        await hoverOver(tester, mouse, routeButton);
        await shot(tester, 'lock');

        // everything below comes over Tor now
        await tester.tap(find.text('Services').first);
        expect(await pumpUntil(tester, find.byType(ServicesPage)), isTrue, reason: 'Services did not open');
        final Finder nc = find.text('Nextcloud');
        expect(await pumpUntil(tester, nc, timeout: const Duration(seconds: 120)), isTrue,
            reason: 'the service list never loaded over Tor (no Nextcloud within 120 s)');
        await tester.tap(nc.first);
        expect(await pumpUntil(tester, find.byType(ServicePage)), isTrue, reason: "Nextcloud's page did not open");
        final bool link = await pumpUntil(tester, find.descendant(of: find.byType(ServicePage), matching: find.textContaining('.onion')),
            timeout: const Duration(seconds: 30));
        await shot(tester, 'nextcloud-onion');
        expect(link, isTrue, reason: "over Tor, Nextcloud's page shows its own onion link");

        await tester.tap(find.text('Providers').first);
        expect(await pumpUntil(tester, find.byType(ProvidersPage)), isTrue, reason: 'Providers did not open again');
        await serverDetails(tester, 'server-over-tor');
        await torSetting(tester, on: true);
        await shot(tester, 'onion-service');

        // switching Tor off while this device goes over Tor asks first — answered Cancel: nothing changes on the server
        await tester.tap(find.descendant(of: torTile, matching: find.text(torTitle)));
        expect(await pumpUntil(tester, find.text('Switch Tor off?')), isTrue,
            reason: 'switching Tor off while this device goes over Tor did not ask first');
        await shot(tester, 'asks-first');
        await tester.tap(find.text('Cancel').last);
        expect(await pumpUntilGone(tester, find.text('Switch Tor off?')), isTrue, reason: 'the question did not close on Cancel');
        await tester.pump(const Duration(seconds: 1));
        expect(tester.widget<SwitchListTile>(torTile.first).value, isTrue, reason: 'Cancel left the switch on');

        // and back to the internet: the way the next start (and the next flow) takes
        await choose(tester, tor: false);
        await hoverOver(tester, mouse, routeButton);
        await shot(tester, 'internet-again');
      } else {
        // one way in only: nothing top right, whatever the app has learnt by the time the server's details are there
        await serverDetails(tester, 'server');
        expect(routeButton, findsNothing, reason: 'a globe top right on a server with one way in');
        await torSetting(tester, on: ways == 'only');
        if (ways == 'only') {
          expect(find.descendant(of: torTile, matching: find.text("Tor is this server's only way in: it stays on.")), findsOneWidget,
              reason: "the switch does not say Tor is this server's only way in");
          expect(tester.widget<SwitchListTile>(torTile.first).onChanged, isNull, reason: 'the only way in can be switched off');
        }
        await hoverOver(tester, mouse, torTile);
        await shot(tester, 'onion-service');
        expect(routeButton, findsNothing, reason: 'a globe top right on a server with one way in');
      }
      await mouse.removePointer();
    } finally {
      ErrorWidget.builder = defaultErrorBuilder;
    }
  });
}
