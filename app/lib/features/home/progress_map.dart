import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../core/models.dart';
import '../../mascot/mascot_mood.dart';
import '../../mascot/mascot_view.dart';

/// The quest map: one island per phonics level along a winding path,
/// stars earned per level, and the mascot waiting on the current island.
class ProgressMapView extends StatelessWidget {
  const ProgressMapView({
    super.key,
    required this.map,
    required this.mascot,
    required this.onStoryTap,
    this.mascotMood = MascotMood.idle,
    this.useRive = true,
  });

  final ProgressMap map;
  final Mascot mascot;
  final MascotMood mascotMood;
  final void Function(String storyId) onStoryTap;
  final bool useRive;

  static const double rowHeight = 150;

  /// Horizontal position (0..1) of node [i]: a gentle zig-zag.
  static double xFor(int i) => 0.5 + 0.3 * math.sin(i * math.pi / 2.5);

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        _Header(map: map),
        Expanded(
          child: LayoutBuilder(
            builder: (context, box) {
              final nodes = map.nodes;
              final height = rowHeight * nodes.length + 120;
              return SingleChildScrollView(
                // Start scrolled to the bottom: level 1 is at the bottom of the map.
                reverse: true,
                child: SizedBox(
                  height: height,
                  width: box.maxWidth,
                  child: Stack(
                    children: [
                      Positioned.fill(
                        child: CustomPaint(painter: _PathPainter(count: nodes.length, rowHeight: rowHeight)),
                      ),
                      for (var i = 0; i < nodes.length; i++)
                        Positioned(
                          left: xFor(i) * box.maxWidth - 60,
                          top: height - rowHeight * (i + 1) - 40,
                          width: 120,
                          child: _Island(
                            node: nodes[i],
                            onStoryTap: onStoryTap,
                            mascot: nodes[i].state == NodeState.current
                                ? MascotView(mascot: mascot, mood: mascotMood, size: 90, useRive: useRive)
                                : null,
                          ),
                        ),
                    ],
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.map});

  final ProgressMap map;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 12, 24, 4),
      child: Row(
        children: [
          Icon(Icons.local_fire_department, color: Colors.deepOrange.shade400),
          const SizedBox(width: 4),
          Text('${map.streakDays}-day streak', style: t.titleMedium),
          const Spacer(),
          Icon(Icons.star_rounded, color: Colors.amber.shade600),
          const SizedBox(width: 4),
          Text('${map.totalStars}', style: t.titleMedium),
        ],
      ),
    );
  }
}

class _Island extends StatelessWidget {
  const _Island({required this.node, required this.onStoryTap, this.mascot});

  final MapNode node;
  final void Function(String storyId) onStoryTap;
  final Widget? mascot;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final (fill, fg) = switch (node.state) {
      NodeState.completed => (cs.primary, cs.onPrimary),
      NodeState.current => (cs.tertiary, cs.onTertiary),
      NodeState.locked => (cs.surfaceContainerHighest, cs.outline),
    };
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        ?mascot,
        Tooltip(
          message: node.name,
          child: InkWell(
            customBorder: const CircleBorder(),
            onTap: node.stories.isEmpty
                ? null
                : () => showModalBottomSheet<void>(
                      context: context,
                      builder: (_) => _StoryList(node: node, onStoryTap: onStoryTap),
                    ),
            child: Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(
                color: fill,
                shape: BoxShape.circle,
                boxShadow: const [BoxShadow(blurRadius: 6, color: Colors.black26, offset: Offset(0, 3))],
              ),
              alignment: Alignment.center,
              child: node.state == NodeState.locked
                  ? Icon(Icons.lock_outline, color: fg)
                  : Text('${node.level}', style: TextStyle(fontSize: 26, fontWeight: FontWeight.bold, color: fg)),
            ),
          ),
        ),
        if (node.state == NodeState.current)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: SizedBox(
              width: 72,
              child: LinearProgressIndicator(value: node.mastery, minHeight: 6, borderRadius: BorderRadius.circular(3)),
            ),
          ),
        if (node.stars > 0)
          Text('★ ${node.stars}', style: TextStyle(color: Colors.amber.shade700, fontWeight: FontWeight.w600)),
      ],
    );
  }
}

class _StoryList extends StatelessWidget {
  const _StoryList({required this.node, required this.onStoryTap});

  final MapNode node;
  final void Function(String storyId) onStoryTap;

  @override
  Widget build(BuildContext context) => ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.all(16),
        children: [
          Text('Level ${node.level}: ${node.name}', style: Theme.of(context).textTheme.titleLarge),
          for (final s in node.stories)
            ListTile(
              title: Text(s.title),
              trailing: Text(List.generate(3, (i) => i < s.bestStars ? '★' : '☆').join()),
              onTap: () {
                Navigator.of(context).pop();
                onStoryTap(s.storyId);
              },
            ),
        ],
      );
}

class _PathPainter extends CustomPainter {
  _PathPainter({required this.count, required this.rowHeight});

  final int count;
  final double rowHeight;

  @override
  void paint(Canvas canvas, Size size) {
    if (count < 2) return;
    final paint = Paint()
      ..color = Colors.brown.shade200
      ..strokeWidth = 10
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;
    Offset at(int i) => Offset(
          ProgressMapView.xFor(i) * size.width,
          size.height - rowHeight * (i + 1) + 36,
        );
    final path = Path()..moveTo(at(0).dx, at(0).dy);
    for (var i = 1; i < count; i++) {
      final a = at(i - 1);
      final b = at(i);
      path.cubicTo(a.dx, (a.dy + b.dy) / 2, b.dx, (a.dy + b.dy) / 2, b.dx, b.dy);
    }
    canvas.drawPath(path, paint);
  }

  @override
  bool shouldRepaint(_PathPainter oldDelegate) =>
      oldDelegate.count != count || oldDelegate.rowHeight != rowHeight;
}
