import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'router.dart';

class ReadQuestApp extends ConsumerWidget {
  const ReadQuestApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = ColorScheme.fromSeed(seedColor: const Color(0xFF2E7D6B));
    return MaterialApp.router(
      title: 'ReadQuest',
      debugShowCheckedModeBanner: false,
      routerConfig: ref.watch(routerProvider),
      theme: ThemeData(
        colorScheme: scheme,
      ),
    );
  }
}
