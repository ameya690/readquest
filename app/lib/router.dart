import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'core/models.dart';
import 'core/providers.dart';
import 'features/auth/login_screen.dart';
import 'features/children/child_picker_screen.dart';
import 'features/home/home_screen.dart';
import 'features/reader/reader_screen.dart';

final routerProvider = Provider<GoRouter>((ref) {
  final auth = ref.watch(authStoreProvider);
  return GoRouter(
    initialLocation: '/children',
    refreshListenable: auth,
    redirect: (context, state) {
      final atLogin = state.matchedLocation == '/login';
      if (!auth.isSignedIn) return atLogin ? null : '/login';
      if (atLogin) return '/children';
      return null;
    },
    routes: [
      GoRoute(path: '/login', builder: (context, state) => const LoginScreen()),
      GoRoute(path: '/children', builder: (context, state) => const ChildPickerScreen()),
      GoRoute(path: '/home', builder: (context, state) => const HomeScreen()),
      GoRoute(
        path: '/read',
        // The reader needs a story and a selected child; otherwise go pick one.
        redirect: (context, state) =>
            state.extra is Story && ref.read(selectedChildProvider) != null ? null : '/children',
        builder: (context, state) => ReaderScreen(story: state.extra! as Story),
      ),
    ],
  );
});
