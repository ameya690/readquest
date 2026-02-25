import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

import 'endpointer.dart';

/// Captures one spoken sentence as 16 kHz mono WAV bytes.
abstract interface class UtteranceSource {
  Future<bool> ensurePermission();

  /// Records until the child stops talking (or [cancel] completes).
  /// Returns null if nothing was said before [noSpeechTimeout].
  Future<Uint8List?> recordUtterance({
    void Function()? onSpeechStarted,
    Future<void>? cancel,
  });

  Future<void> dispose();
}

class MicUtteranceSource implements UtteranceSource {
  MicUtteranceSource({
    AudioRecorder? recorder,
    Endpointer Function()? endpointer,
    this.noSpeechTimeout = const Duration(seconds: 8),
  })  : _recorder = recorder ?? AudioRecorder(),
        _makeEndpointer = endpointer ?? Endpointer.new;

  final AudioRecorder _recorder;
  final Endpointer Function() _makeEndpointer;
  final Duration noSpeechTimeout;

  static const _config = RecordConfig(
    encoder: AudioEncoder.wav,
    sampleRate: 16000,
    numChannels: 1,
    // Kids read close to the device; the OS processing helps more than it hurts.
    echoCancel: true,
    noiseSuppress: true,
  );

  @override
  Future<bool> ensurePermission() => _recorder.hasPermission();

  @override
  Future<Uint8List?> recordUtterance({
    void Function()? onSpeechStarted,
    Future<void>? cancel,
  }) async {
    final dir = await getTemporaryDirectory();
    final path = '${dir.path}/rq_${DateTime.now().microsecondsSinceEpoch}.wav';
    final ep = _makeEndpointer();
    final done = Completer<bool>(); // true = speech captured
    final clock = Stopwatch()..start();

    await _recorder.start(_config, path: path);
    final sub = _recorder.onAmplitudeChanged(const Duration(milliseconds: 50)).listen((amp) {
      switch (ep.feed(amp.current, clock.elapsed)) {
        case EndpointEvent.speechStarted:
          onSpeechStarted?.call();
        case EndpointEvent.utteranceEnded || EndpointEvent.maxLengthReached:
          if (!done.isCompleted) done.complete(true);
        case null:
          if (!ep.isSpeaking && clock.elapsed > noSpeechTimeout && !done.isCompleted) {
            done.complete(false);
          }
      }
    });
    unawaited(cancel?.then((_) {
      if (!done.isCompleted) done.complete(false);
    }));

    final spoke = await done.future;
    await sub.cancel();
    final out = await _recorder.stop();
    final file = File(out ?? path);
    try {
      if (!spoke || !file.existsSync()) return null;
      return await file.readAsBytes();
    } finally {
      // The recording only lives long enough to upload: never kept on device.
      if (file.existsSync()) await file.delete();
    }
  }

  @override
  Future<void> dispose() => _recorder.dispose();
}
