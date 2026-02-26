import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api_client.dart';
import '../../core/models.dart';
import '../../core/providers.dart';
import '../../mascot/mascot_mood.dart';
import '../../mascot/mascot_view.dart';

class ChildPickerScreen extends ConsumerWidget {
  const ChildPickerScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final children = ref.watch(childrenProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text("Who's reading?"),
        actions: [
          IconButton(
            tooltip: 'Sign out',
            icon: const Icon(Icons.logout),
            onPressed: () => ref.read(authStoreProvider).signOut(),
          ),
        ],
      ),
      body: children.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('Could not load readers: $e')),
        data: (kids) => GridView.extent(
          maxCrossAxisExtent: 220,
          padding: const EdgeInsets.all(24),
          mainAxisSpacing: 16,
          crossAxisSpacing: 16,
          children: [
            for (final kid in kids)
              _ChildCard(
                child: kid,
                onTap: () {
                  ref.read(selectedChildProvider.notifier).select(kid);
                  context.go('/home');
                },
              ),
            Card(
              child: InkWell(
                onTap: () => _addChild(context, ref),
                child: const Center(child: Icon(Icons.add, size: 48)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _addChild(BuildContext context, WidgetRef ref) async {
    final created = await showDialog<Child>(context: context, builder: (_) => const _AddChildDialog());
    if (created != null) ref.invalidate(childrenProvider);
  }
}

class _ChildCard extends StatelessWidget {
  const _ChildCard({required this.child, required this.onTap});

  final Child child;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Card(
        child: InkWell(
          onTap: onTap,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              MascotView(mascot: Mascot.fromName(child.mascot), mood: MascotMood.idle, size: 110),
              Text(child.displayName, style: Theme.of(context).textTheme.titleLarge),
              Text('Level ${child.currentLevel}'),
            ],
          ),
        ),
      );
}

class _AddChildDialog extends ConsumerStatefulWidget {
  const _AddChildDialog();

  @override
  ConsumerState<_AddChildDialog> createState() => _AddChildDialogState();
}

class _AddChildDialogState extends ConsumerState<_AddChildDialog> {
  final _name = TextEditingController();
  final _interest = TextEditingController();
  final List<String> _interests = [];
  Mascot _mascot = Mascot.owly;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _interest.dispose();
    super.dispose();
  }

  void _addInterest() {
    final v = _interest.text.trim();
    if (v.isEmpty || _interests.length >= 3) return;
    setState(() {
      _interests.add(v);
      _interest.clear();
    });
  }

  Future<void> _save() async {
    try {
      final child = await ref.read(apiProvider).createChild(
            displayName: _name.text.trim(),
            interests: _interests,
            mascot: _mascot.name,
          );
      if (mounted) Navigator.of(context).pop(child);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: const Text('Add a reader'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TextField(
                controller: _name,
                decoration: const InputDecoration(
                  labelText: 'First name or nickname',
                  helperText: "We don't ask for anything else about your child.",
                ),
              ),
              const SizedBox(height: 16),
              TextField(
                controller: _interest,
                enabled: _interests.length < 3,
                decoration: InputDecoration(
                  labelText: 'Things they love (up to 3)',
                  suffixIcon: IconButton(icon: const Icon(Icons.add), onPressed: _addInterest),
                ),
                onSubmitted: (_) => _addInterest(),
              ),
              Wrap(
                spacing: 6,
                children: [
                  for (final i in _interests)
                    InputChip(label: Text(i), onDeleted: () => setState(() => _interests.remove(i))),
                ],
              ),
              const SizedBox(height: 16),
              const Text('Reading buddy'),
              SegmentedButton<Mascot>(
                segments: [
                  for (final m in Mascot.values) ButtonSegment(value: m, label: Text(m.label)),
                ],
                selected: {_mascot},
                onSelectionChanged: (s) => setState(() => _mascot = s.first),
              ),
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Cancel')),
          FilledButton(onPressed: _save, child: const Text('Add')),
        ],
      );
}
