import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:readquest/core/models.dart';
import 'package:readquest/features/home/progress_map.dart';
import 'package:readquest/features/reader/word_feedback.dart';
import 'package:readquest/mascot/mascot_mood.dart';
import 'package:readquest/mascot/mascot_view.dart';

import 'fakes.dart';

Widget host(Widget child) => MaterialApp(home: Scaffold(body: child));

void main() {
  testWidgets('word feedback shows what the child said', (tester) async {
    await tester.pumpWidget(host(WordFeedback(result: utterance(withError: true))));
    expect(find.text('Sam'), findsOneWidget);
    expect(find.text('sat'), findsOneWidget);
    expect(find.text('You said "set"'), findsOneWidget);
  });

  testWidgets('mascot falls back gracefully without the Rive runtime', (tester) async {
    await tester.pumpWidget(host(const MascotView(mascot: Mascot.owly, mood: MascotMood.attention, useRive: false)));
    expect(find.text(moodEmoji[MascotMood.attention]!), findsOneWidget);
    expect(find.bySemanticsLabel('Owly is attention'), findsOneWidget);
  });

  testWidgets('progress map renders islands, stars and streak', (tester) async {
    const map = ProgressMap(
      currentLevel: 2,
      totalStars: 3,
      streakDays: 4,
      nodes: [
        MapNode(
          level: 1,
          name: 'First sounds',
          state: NodeState.completed,
          mastery: 1,
          stories: [MapStory(storyId: 's', title: 'Sam Taps', bestStars: 3)],
        ),
        MapNode(level: 2, name: 'n, i, f, d', state: NodeState.current, mastery: 0.5, stories: []),
        MapNode(level: 3, name: 'short o', state: NodeState.locked, mastery: 0, stories: []),
      ],
    );
    String? tapped;
    await tester.pumpWidget(
      host(
        ProgressMapView(
          map: map,
          mascot: Mascot.kiko,
          onStoryTap: (id) => tapped = id,
          useRive: false,
        ),
      ),
    );
    expect(find.text('4-day streak'), findsOneWidget);
    expect(find.text('1'), findsOneWidget);
    expect(find.byIcon(Icons.lock_outline), findsOneWidget);
    expect(find.text('★ 3'), findsOneWidget);

    await tester.tap(find.text('1'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sam Taps'));
    await tester.pumpAndSettle();
    expect(tapped, 's');
  });
}
