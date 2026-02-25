import 'package:flutter_test/flutter_test.dart';
import 'package:readquest/core/models.dart';

void main() {
  test('parses an utterance response from the API', () {
    final r = UtteranceResult.fromJson({
      'id': 'u1',
      'page_idx': 0,
      'sentence_idx': 1,
      'transcript': 'the cap cat sat',
      'accuracy': 1,
      'words_correct': 3,
      'expected_count': 3,
      'wcpm': null,
      'asr_ms': 412.5,
      'scoring_ms': 1.2,
      'words': [
        {
          'position': 0,
          'kind': 'correct',
          'expected': 'The',
          'expected_index': 0,
          'heard': 'the',
          'start_s': 0.1,
          'end_s': 0.3,
          'gap_s': null,
          'attempts': <String>[],
        },
        {
          'position': 1,
          'kind': 'self_correction',
          'expected': 'cat',
          'expected_index': 1,
          'heard': 'cat',
          'start_s': 0.9,
          'end_s': 1.2,
          'gap_s': 0.1,
          'attempts': ['cap'],
        },
      ],
    });
    expect(r.accuracy, 1.0);
    expect(r.words[1].kind, WordKind.selfCorrection);
    expect(r.words[1].attempts, ['cap']);
    expect(r.hasErrors, isFalse);
  });

  test('word kinds follow running-record error rules', () {
    expect(WordKind.values.where((k) => k.isError), [WordKind.substitution, WordKind.omission]);
    expect(() => WordKind.fromJson('mumble'), throwsFormatException);
  });

  test('parses the progress map', () {
    final m = ProgressMap.fromJson({
      'child_id': 'c',
      'current_level': 2,
      'total_stars': 5,
      'streak_days': 3,
      'nodes': [
        {
          'level': 1,
          'name': 'First sounds',
          'state': 'completed',
          'mastery': 1.0,
          'stories': [
            {'story_id': 's', 'title': 'Sam Taps', 'best_stars': 3},
          ],
        },
        {'level': 2, 'name': 'n, i, f, d', 'state': 'current', 'mastery': 0.25, 'stories': <Object>[]},
      ],
    });
    expect(m.nodes.first.state, NodeState.completed);
    expect(m.nodes.first.stars, 3);
    expect(m.nodes.last.mastery, 0.25);
  });

  test('story sentence count', () {
    final s = Story.fromJson({
      'id': 's',
      'title': 't',
      'level': 1,
      'pages': [
        ['a', 'b'],
        ['c'],
      ],
      'status': 'fallback',
      'provider': 'seed',
      'target_gpc_ids': <String>[],
      'prompt_version': 'v1',
      'eval_report': <String, Object>{},
    });
    expect(s.sentenceCount, 3);
  });
}
