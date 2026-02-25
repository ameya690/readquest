import 'dart:async';

import 'package:flutter/foundation.dart';

import 'api_client.dart';
import 'models.dart';

/// Buffers analytics events and ships them in batches to `POST /v1/events`.
///
/// These events (plus the server's session rows) are what the repeat-session
/// experiment is measured from. Failures are swallowed: analytics must never
/// break reading.
class EventLogger {
  EventLogger(this._api, {this.flushEvery = const Duration(seconds: 10), this.maxBatch = 20}) {
    _timer = Timer.periodic(flushEvery, (_) => flush());
  }

  late final Timer _timer;

  final ReadQuestApi _api;
  final Duration flushEvery;
  final int maxBatch;
  final List<Json> _buffer = [];

  void log(String name, {String? childId, Map<String, Object?> props = const {}}) {
    _buffer.add({
      'name': name,
      'child_id': ?childId,
      'props': props,
      'ts': DateTime.now().toUtc().toIso8601String(),
    });
    if (_buffer.length >= maxBatch) unawaited(flush());
  }

  Future<void> flush() async {
    if (_buffer.isEmpty) return;
    final batch = List<Json>.of(_buffer);
    _buffer.clear();
    try {
      await _api.postEvents(batch);
    } on Object catch (e) {
      debugPrint('event flush failed (${batch.length} dropped): $e');
    }
  }

  Future<void> dispose() async {
    _timer.cancel();
    await flush();
  }
}
