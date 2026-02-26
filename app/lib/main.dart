import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:rive/rive.dart' as rive;
import 'package:shared_preferences/shared_preferences.dart';

import 'app.dart';
import 'core/providers.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Loads the native Rive runtime; MascotView falls back to emoji if this fails.
  await rive.RiveNative.init();
  final prefs = await SharedPreferences.getInstance();
  runApp(
    ProviderScope(
      overrides: [authStoreProvider.overrideWithValue(AuthStore(prefs))],
      child: const ReadQuestApp(),
    ),
  );
}
