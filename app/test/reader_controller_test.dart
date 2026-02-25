import 'package:flutter_test/flutter_test.dart';
import 'package:readquest/features/reader/reader_controller.dart';
import 'package:readquest/mascot/mascot_mood.dart';

import 'fakes.dart';

void main() {
  late FakeApi api;
  late FakeAudio audio;
  late ReaderController c;

  setUp(() async {
    api = FakeApi();
    audio = FakeAudio();
    c = ReaderController(api: api, audio: audio, child: child, story: story);
    await c.start();
  });

  test('starts a session and waits for the reader', () {
    expect(c.phase, ReaderPhase.ready);
    expect(c.mood, MascotMood.idle);
    expect(c.currentSentence, 'Sam sat.');
  });

  test('a clean read makes the mascot happy and reports latency', () async {
    await c.listen();
    expect(c.phase, ReaderPhase.feedback);
    expect(c.mood, MascotMood.happy);
    expect(c.feedbackLatency, isNotNull);
    expect(api.posted, [(0, 0)]);
  });

  test('a miscue gets attention, not sadness, and can be retried', () async {
    api.results.add(utterance(withError: true));
    await c.listen();
    expect(c.mood, MascotMood.attention);
    expect(c.lastResult!.hasErrors, isTrue);

    await c.retry();
    expect(c.mood, MascotMood.happy);
    expect(api.posted, [(0, 0), (0, 0)]); // same sentence, re-scored
  });

  test('silence returns to ready without posting anything', () async {
    audio.queue.add(null);
    await c.listen();
    expect(c.phase, ReaderPhase.ready);
    expect(api.posted, isEmpty);
  });

  test('walks sentences across pages, then completes the session', () async {
    await c.listen();
    await c.next();
    expect((c.pageIdx, c.sentenceIdx), (0, 1));
    await c.listen();
    await c.next();
    expect((c.pageIdx, c.sentenceIdx), (1, 0));
    expect(c.isLastSentence, isTrue);
    await c.listen();
    await c.next();
    expect(api.completed, isTrue);
    expect(c.phase, ReaderPhase.finished);
    expect(c.mood, MascotMood.celebrate);
    expect(c.completion!.stars, 3);
  });

  test('no microphone permission is an explained error', () async {
    audio.permission = false;
    await c.listen();
    expect(c.phase, ReaderPhase.error);
    expect(c.error, contains('microphone'));
  });

  test('progress counts sentences', () async {
    expect(c.progress, 0);
    await c.listen();
    await c.next();
    expect(c.progress, closeTo(1 / 3, 1e-9));
  });
}
