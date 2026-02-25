import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../audio/utterance_recorder.dart';
import 'api_client.dart';
import 'events.dart';
import 'models.dart';

/// Persists the guardian's access token. Also a [Listenable] so the router
/// can redirect to /login when it changes.
class AuthStore extends ChangeNotifier {
  AuthStore(this._prefs) : _token = _prefs.getString(_key);

  static const _key = 'readquest.token';
  final SharedPreferences _prefs;
  String? _token;

  String? get token => _token;
  bool get isSignedIn => _token != null;

  Future<void> signIn(String token) async {
    _token = token;
    await _prefs.setString(_key, token);
    notifyListeners();
  }

  Future<void> signOut() async {
    _token = null;
    await _prefs.remove(_key);
    notifyListeners();
  }
}

/// Overridden in main() once SharedPreferences has loaded.
final authStoreProvider = Provider<AuthStore>((ref) => throw UnimplementedError('override in main'));

final apiProvider = Provider<ReadQuestApi>((ref) {
  final auth = ref.watch(authStoreProvider);
  return HttpReadQuestApi(token: () => auth.token);
});

final eventLoggerProvider = Provider<EventLogger>((ref) {
  final logger = EventLogger(ref.watch(apiProvider));
  ref.onDispose(logger.dispose);
  return logger;
});

/// A factory so each reading screen owns (and disposes) its own recorder.
final utteranceSourceFactoryProvider =
    Provider<UtteranceSource Function()>((ref) => MicUtteranceSource.new);

final childrenProvider = FutureProvider<List<Child>>((ref) => ref.watch(apiProvider).listChildren());

class SelectedChild extends Notifier<Child?> {
  @override
  Child? build() => null;

  void select(Child? child) => state = child;
}

final selectedChildProvider = NotifierProvider<SelectedChild, Child?>(SelectedChild.new);

final progressMapProvider = FutureProvider.family<ProgressMap, String>(
  (ref, childId) => ref.watch(apiProvider).progressMap(childId),
);
