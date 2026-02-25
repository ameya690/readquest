/// Energy-based end-of-utterance detection.
///
/// Feeds on the recorder's amplitude stream (dBFS, ~every 50 ms). The
/// sub-second feedback budget starts when the child stops talking, so this
/// decides *when* that is: speech must last [minSpeech], then [silenceHold] of
/// quiet ends the utterance. The speech threshold adapts to the room: it's the
/// higher of [minSpeechDb] and the running noise floor + [marginDb]. The first
/// [calibration] of audio only trains the noise floor (capped at
/// [maxNoiseFloorDb] so a child who starts talking instantly isn't mistaken
/// for a very loud room).
library;

enum EndpointEvent { speechStarted, utteranceEnded, maxLengthReached }

class Endpointer {
  Endpointer({
    this.minSpeechDb = -45,
    this.marginDb = 12,
    this.minSpeech = const Duration(milliseconds: 250),
    this.silenceHold = const Duration(milliseconds: 700),
    this.maxUtterance = const Duration(seconds: 15),
    this.noiseAlpha = 0.05,
    this.calibration = const Duration(milliseconds: 300),
    this.maxNoiseFloorDb = -35,
  });

  final double minSpeechDb;
  final double marginDb;
  final Duration minSpeech;
  final Duration silenceHold;
  final Duration maxUtterance;

  /// Smoothing for the noise-floor estimate while nobody is speaking.
  final double noiseAlpha;
  final Duration calibration;
  final double maxNoiseFloorDb;

  double? _noiseFloor;
  Duration? _speechStart;
  Duration? _lastVoice;
  bool _confirmed = false;
  bool _done = false;

  double get threshold {
    final floor = _noiseFloor;
    if (floor == null) return minSpeechDb;
    return (floor + marginDb) > minSpeechDb ? floor + marginDb : minSpeechDb;
  }

  bool get isSpeaking => _confirmed && !_done;

  void reset() {
    _speechStart = null;
    _lastVoice = null;
    _confirmed = false;
    _done = false;
  }

  /// Feed one amplitude sample taken at [t] since recording started.
  /// Returns an event when something changes, otherwise null.
  EndpointEvent? feed(double dbfs, Duration t) {
    if (_done) return null;
    if (t < calibration) {
      _learnNoise(dbfs);
      return null;
    }
    final voiced = dbfs >= threshold;

    if (voiced) {
      _speechStart ??= t;
      _lastVoice = t;
      if (!_confirmed && t - _speechStart! >= minSpeech) {
        _confirmed = true;
        return EndpointEvent.speechStarted;
      }
    } else {
      if (!_confirmed) {
        // A blip shorter than minSpeech: forget it, and learn the room noise.
        _speechStart = null;
        _learnNoise(dbfs);
      } else if (t - _lastVoice! >= silenceHold) {
        _done = true;
        return EndpointEvent.utteranceEnded;
      }
    }

    if (_confirmed && t - _speechStart! >= maxUtterance) {
      _done = true;
      return EndpointEvent.maxLengthReached;
    }
    return null;
  }

  void _learnNoise(double dbfs) {
    final floor = _noiseFloor;
    final next = floor == null ? dbfs : floor + noiseAlpha * (dbfs - floor);
    _noiseFloor = next > maxNoiseFloorDb ? maxNoiseFloorDb : next;
  }
}
