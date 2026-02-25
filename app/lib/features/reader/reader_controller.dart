import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../audio/utterance_recorder.dart';
import '../../core/api_client.dart';
import '../../core/events.dart';
import '../../core/models.dart';
import '../../mascot/mascot_mood.dart';

enum ReaderPhase { starting, ready, listening, scoring, feedback, finishing, finished, error }

/// Drives one read-aloud session: sentence by sentence, the child reads, the
/// mascot listens, the server scores, and word-level feedback comes back.
///
/// `feedbackLatency` is measured from the moment the endpointer decides the
/// child stopped talking to the moment results are on screen: the number the
/// "< 1 s" budget is about.
class ReaderController extends ChangeNotifier {
  ReaderController({
    required this.api,
    required this.audio,
    required this.child,
    required this.story,
    this.events,
  });

  final ReadQuestApi api;
  final UtteranceSource audio;
  final Child child;
  final Story story;
  final EventLogger? events;

  ReaderPhase phase = ReaderPhase.starting;
  MascotMood mood = MascotMood.idle;
  int pageIdx = 0;
  int sentenceIdx = 0;
  UtteranceResult? lastResult;
  SessionComplete? completion;
  Duration? feedbackLatency;
  String? error;
  String? _sessionId;
  Completer<void>? _cancel;
  int _attemptsOnSentence = 0;

  String get currentSentence => story.pages[pageIdx][sentenceIdx];

  List<String> get currentPage => story.pages[pageIdx];

  bool get isLastSentence =>
      pageIdx == story.pages.length - 1 && sentenceIdx == story.pages[pageIdx].length - 1;

  /// 0..1 through the story, by sentence.
  double get progress {
    var done = 0;
    for (var p = 0; p < pageIdx; p++) {
      done += story.pages[p].length;
    }
    return (done + sentenceIdx) / story.sentenceCount;
  }

  void _set(ReaderPhase p, {MascotMood? mood}) {
    phase = p;
    if (mood != null) this.mood = mood;
    notifyListeners();
  }

  Future<void> start() async {
    try {
      final session = await api.startSession(childId: child.id, storyId: story.id);
      _sessionId = session.id;
      events?.log('reader.started', childId: child.id, props: {'story_id': story.id, 'level': story.level});
      _set(ReaderPhase.ready, mood: MascotMood.idle);
    } on ApiException catch (e) {
      _fail(e.message);
    }
  }

  Future<void> listen() async {
    if (_sessionId == null || phase == ReaderPhase.listening || phase == ReaderPhase.scoring) return;
    if (!await audio.ensurePermission()) {
      _fail('ReadQuest needs the microphone to hear you read.');
      return;
    }
    lastResult = null;
    _cancel = Completer<void>();
    _set(ReaderPhase.listening, mood: MascotMood.listening);

    final wav = await audio.recordUtterance(cancel: _cancel!.future);
    final endOfSpeech = Stopwatch()..start();
    if (wav == null) {
      // Nothing heard (or cancelled): back to ready, no penalty.
      _set(ReaderPhase.ready, mood: MascotMood.idle);
      return;
    }

    _set(ReaderPhase.scoring, mood: MascotMood.thinking);
    try {
      final result = await api.postUtterance(
        sessionId: _sessionId!,
        pageIdx: pageIdx,
        sentenceIdx: sentenceIdx,
        wav: wav,
      );
      feedbackLatency = endOfSpeech.elapsed;
      lastResult = result;
      _attemptsOnSentence++;
      events?.log(
        'reader.utterance_scored',
        childId: child.id,
        props: {
          'accuracy': result.accuracy,
          'feedback_ms': feedbackLatency!.inMilliseconds,
          'asr_ms': result.asrMs,
          'scoring_ms': result.scoringMs,
          'attempt': _attemptsOnSentence,
        },
      );
      _set(ReaderPhase.feedback, mood: result.hasErrors ? MascotMood.attention : MascotMood.happy);
    } on ApiException catch (e) {
      _fail(e.message);
    }
  }

  /// Stop listening early (e.g. the child taps the mic again).
  void stopListening() {
    if (_cancel != null && !_cancel!.isCompleted) _cancel!.complete();
  }

  /// Try the same sentence again; only the latest attempt counts server-side.
  Future<void> retry() => listen();

  Future<void> next() async {
    if (phase != ReaderPhase.feedback) return;
    if (isLastSentence) return finish();
    _attemptsOnSentence = 0;
    lastResult = null;
    if (sentenceIdx < story.pages[pageIdx].length - 1) {
      sentenceIdx++;
    } else {
      pageIdx++;
      sentenceIdx = 0;
    }
    _set(ReaderPhase.ready, mood: MascotMood.idle);
  }

  Future<void> finish() async {
    _set(ReaderPhase.finishing, mood: MascotMood.thinking);
    try {
      completion = await api.completeSession(_sessionId!);
      events?.log(
        'reader.completed',
        childId: child.id,
        props: {
          'stars': completion!.stars,
          'accuracy': completion!.accuracy,
          'leveled_up': completion!.leveledUp,
        },
      );
      _set(ReaderPhase.finished, mood: MascotMood.celebrate);
    } on ApiException catch (e) {
      _fail(e.message);
    }
  }

  void _fail(String message) {
    error = message;
    _set(ReaderPhase.error, mood: MascotMood.idle);
  }

  @override
  void dispose() {
    stopListening();
    super.dispose();
  }
}
