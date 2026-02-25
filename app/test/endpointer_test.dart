import 'package:flutter_test/flutter_test.dart';
import 'package:readquest/audio/endpointer.dart';

/// Feed a dB trace sampled every 50 ms; return (event, time) pairs.
List<(EndpointEvent, Duration)> run(Endpointer ep, List<double> trace) {
  final out = <(EndpointEvent, Duration)>[];
  for (var i = 0; i < trace.length; i++) {
    final t = Duration(milliseconds: 50 * i);
    final e = ep.feed(trace[i], t);
    if (e != null) out.add((e, t));
  }
  return out;
}

List<double> repeat(double db, Duration d) => List.filled(d.inMilliseconds ~/ 50, db);

void main() {
  const quiet = -60.0;
  const voice = -20.0;

  test('speech then silence ends the utterance after the hold time', () {
    final ep = Endpointer();
    final events = run(ep, [
      ...repeat(quiet, const Duration(milliseconds: 500)),
      ...repeat(voice, const Duration(seconds: 1)),
      ...repeat(quiet, const Duration(seconds: 1)),
    ]);
    expect(events.map((e) => e.$1), [EndpointEvent.speechStarted, EndpointEvent.utteranceEnded]);
    // Last voiced sample at 1450 ms; 700 ms hold -> ended at 2150 ms.
    expect(events.last.$2, const Duration(milliseconds: 2150));
  });

  test('a short click is not speech', () {
    final ep = Endpointer();
    final events = run(ep, [
      ...repeat(quiet, const Duration(milliseconds: 500)),
      ...repeat(voice, const Duration(milliseconds: 100)),
      ...repeat(quiet, const Duration(seconds: 2)),
    ]);
    expect(events, isEmpty);
  });

  test('short pauses between words do not end the utterance', () {
    final ep = Endpointer();
    final events = run(ep, [
      ...repeat(quiet, const Duration(milliseconds: 500)),
      ...repeat(voice, const Duration(milliseconds: 400)),
      ...repeat(quiet, const Duration(milliseconds: 400)),
      ...repeat(voice, const Duration(milliseconds: 400)),
      ...repeat(quiet, const Duration(seconds: 1)),
    ]);
    expect(events.where((e) => e.$1 == EndpointEvent.utteranceEnded), hasLength(1));
    expect(events.last.$2, const Duration(milliseconds: 2350));
  });

  test('threshold adapts to a noisy room', () {
    final ep = Endpointer();
    run(ep, repeat(-38, const Duration(seconds: 2))); // fan noise
    expect(ep.threshold, closeTo(-38 + 12, 1));
    // Noise-level sound is no longer mistaken for speech.
    expect(run(ep, repeat(-37, const Duration(seconds: 1))), isEmpty);
  });

  test('a child who starts talking instantly is still heard', () {
    final ep = Endpointer();
    final events = run(ep, [
      ...repeat(voice, const Duration(seconds: 1)),
      ...repeat(quiet, const Duration(seconds: 1)),
    ]);
    expect(events.map((e) => e.$1), [EndpointEvent.speechStarted, EndpointEvent.utteranceEnded]);
  });

  test('max length stops a runaway recording', () {
    final ep = Endpointer(maxUtterance: const Duration(seconds: 2));
    final events = run(ep, [
      ...repeat(quiet, const Duration(milliseconds: 500)),
      ...repeat(voice, const Duration(seconds: 3)),
    ]);
    expect(events.last.$1, EndpointEvent.maxLengthReached);
  });
}
