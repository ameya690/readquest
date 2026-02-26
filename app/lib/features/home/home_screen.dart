import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api_client.dart';
import '../../core/models.dart';
import '../../core/providers.dart';
import '../../mascot/mascot_mood.dart';
import '../../mascot/mascot_view.dart';
import 'progress_map.dart';

/// Home for the selected child.
///
/// This is where the repeat-session experiment lives: children in the
/// `progress_map` arm get the quest map; the control arm gets a plain home
/// with the same "read a new story" action. The server assigns the arm.
class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  bool _generating = false;

  @override
  void initState() {
    super.initState();
    final child = ref.read(selectedChildProvider);
    if (child != null) {
      ref.read(eventLoggerProvider).log(
        'home.viewed',
        childId: child.id,
        props: {'variant': child.progressMapEnabled ? 'progress_map' : 'control'},
      );
    }
  }

  Future<void> _newStory(Child child) async {
    setState(() => _generating = true);
    try {
      final story = await ref.read(apiProvider).generateStory(child.id);
      if (!mounted) return;
      await context.push('/read', extra: story);
      if (mounted) ref.invalidate(progressMapProvider(child.id));
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _generating = false);
    }
  }

  Future<void> _rereadStory(String storyId) async {
    try {
      final story = await ref.read(apiProvider).getStory(storyId);
      if (mounted) await context.push('/read', extra: story);
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final child = ref.watch(selectedChildProvider);
    if (child == null) {
      // Deep link without a selected child.
      WidgetsBinding.instance.addPostFrameCallback((_) => context.go('/children'));
      return const SizedBox.shrink();
    }
    final mascot = Mascot.fromName(child.mascot);
    return Scaffold(
      appBar: AppBar(
        title: Text('Hi, ${child.displayName}!'),
        leading: IconButton(
          tooltip: 'Switch reader',
          icon: const Icon(Icons.people_alt_outlined),
          onPressed: () => context.go('/children'),
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _generating ? null : () => _newStory(child),
        icon: _generating
            ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))
            : const Icon(Icons.auto_stories),
        label: Text(_generating ? 'Writing your story...' : 'New story'),
      ),
      body: child.progressMapEnabled
          ? ref.watch(progressMapProvider(child.id)).when(
                loading: () => const Center(child: CircularProgressIndicator()),
                error: (e, _) => Center(child: Text('Could not load the map: $e')),
                data: (map) => ProgressMapView(
                  map: map,
                  mascot: mascot,
                  mascotMood: _generating ? MascotMood.loading : MascotMood.idle,
                  onStoryTap: _rereadStory,
                ),
              )
          : _PlainHome(child: child, mascot: mascot, generating: _generating),
    );
  }
}

class _PlainHome extends StatelessWidget {
  const _PlainHome({required this.child, required this.mascot, required this.generating});

  final Child child;
  final Mascot mascot;
  final bool generating;

  @override
  Widget build(BuildContext context) => Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            MascotView(
              mascot: mascot,
              mood: generating ? MascotMood.loading : MascotMood.idle,
              size: 220,
            ),
            const SizedBox(height: 16),
            Text('Level ${child.currentLevel}', style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 8),
            const Text('Tap "New story" to start reading.'),
          ],
        ),
      );
}
