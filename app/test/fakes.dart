import 'dart:typed_data';

import 'package:readquest/audio/utterance_recorder.dart';
import 'package:readquest/core/api_client.dart';
import 'package:readquest/core/models.dart';

const child = Child(
  id: 'c1',
  displayName: 'Mia',
  currentLevel: 1,
  mascot: 'owly',
  interests: ['cats'],
  progressMapEnabled: true,
);

const story = Story(
  id: 's1',
  title: 'Sam Taps',
  level: 1,
  pages: [
    ['Sam sat.', 'Pam sat.'],
    ['Sam taps a map.'],
  ],
  status: 'passed',
  provider: 'fake',
);

UtteranceResult utterance({bool withError = false, int page = 0, int sentence = 0}) => UtteranceResult(
      id: 'u',
      pageIdx: page,
      sentenceIdx: sentence,
      transcript: withError ? 'Sam set' : 'Sam sat',
      accuracy: withError ? 0.5 : 1,
      wordsCorrect: withError ? 1 : 2,
      expectedCount: 2,
      wcpm: 60,
      asrMs: 300,
      scoringMs: 2,
      words: [
        const WordResult(position: 0, kind: WordKind.correct, expected: 'Sam', heard: 'sam'),
        WordResult(
          position: 1,
          kind: withError ? WordKind.substitution : WordKind.correct,
          expected: 'sat',
          heard: withError ? 'set' : 'sat',
        ),
      ],
    );

class FakeApi implements ReadQuestApi {
  final List<UtteranceResult> results = [];
  final List<(int, int)> posted = [];
  final List<Json> events = [];
  bool completed = false;

  @override
  Future<ReadingSession> startSession({required String childId, required String storyId}) async =>
      ReadingSession(id: 'sess', storyId: storyId);

  @override
  Future<UtteranceResult> postUtterance({
    required String sessionId,
    required int pageIdx,
    required int sentenceIdx,
    required Uint8List wav,
  }) async {
    posted.add((pageIdx, sentenceIdx));
    return results.isNotEmpty ? results.removeAt(0) : utterance(page: pageIdx, sentence: sentenceIdx);
  }

  @override
  Future<SessionComplete> completeSession(String sessionId) async {
    completed = true;
    return const SessionComplete(stars: 3, accuracy: 1, wcpm: 55, leveledUp: false, newLevel: 1);
  }

  @override
  Future<void> postEvents(List<Json> events) async => this.events.addAll(events);

  @override
  dynamic noSuchMethod(Invocation invocation) => throw UnimplementedError(invocation.memberName.toString());
}

class FakeAudio implements UtteranceSource {
  FakeAudio({this.permission = true});

  bool permission;
  int recordings = 0;

  /// null entries simulate "nothing was said".
  final List<Uint8List?> queue = [];

  @override
  Future<bool> ensurePermission() async => permission;

  @override
  Future<Uint8List?> recordUtterance({void Function()? onSpeechStarted, Future<void>? cancel}) async {
    recordings++;
    onSpeechStarted?.call();
    return queue.isNotEmpty ? queue.removeAt(0) : Uint8List(32);
  }

  @override
  Future<void> dispose() async {}
}
