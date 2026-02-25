// Hand-written models for the ReadQuest API (see ../../openapi.json).
//
// Kept codegen-free on purpose: the app builds with a plain `flutter pub get`.

typedef Json = Map<String, dynamic>;

List<T> _list<T>(Object? raw, T Function(Json) parse) =>
    (raw as List<dynamic>? ?? const []).cast<Json>().map(parse).toList();

double? _double(Object? v) => (v as num?)?.toDouble();

class Child {
  const Child({
    required this.id,
    required this.displayName,
    required this.currentLevel,
    required this.mascot,
    required this.interests,
    required this.progressMapEnabled,
  });

  factory Child.fromJson(Json j) => Child(
        id: j['id'] as String,
        displayName: j['display_name'] as String,
        currentLevel: j['current_level'] as int,
        mascot: j['mascot'] as String,
        interests: (j['interests'] as List<dynamic>).cast<String>(),
        progressMapEnabled: j['progress_map_enabled'] as bool,
      );

  final String id;
  final String displayName;
  final int currentLevel;
  final String mascot;
  final List<String> interests;

  /// Experiment arm: whether this child sees the quest map or the plain home.
  final bool progressMapEnabled;
}

class Story {
  const Story({
    required this.id,
    required this.title,
    required this.level,
    required this.pages,
    required this.status,
    required this.provider,
  });

  factory Story.fromJson(Json j) => Story(
        id: j['id'] as String,
        title: j['title'] as String,
        level: j['level'] as int,
        pages: (j['pages'] as List<dynamic>)
            .map((p) => (p as List<dynamic>).cast<String>())
            .toList(),
        status: j['status'] as String,
        provider: j['provider'] as String,
      );

  final String id;
  final String title;
  final int level;
  final List<List<String>> pages;

  /// "passed" (generated and validated) or "fallback" (a seed story).
  final String status;
  final String provider;

  int get sentenceCount => pages.fold(0, (n, p) => n + p.length);
}

enum WordKind {
  correct,
  substitution,
  omission,
  insertion,
  repetition,
  selfCorrection,
  hesitation;

  static WordKind fromJson(String v) => switch (v) {
        'correct' => correct,
        'substitution' => substitution,
        'omission' => omission,
        'insertion' => insertion,
        'repetition' => repetition,
        'self_correction' => selfCorrection,
        'hesitation' => hesitation,
        _ => throw FormatException('unknown word kind: $v'),
      };

  /// Running-record convention: only these lower accuracy.
  bool get isError => this == substitution || this == omission;

  /// Extra words that aren't on the page.
  bool get isExtra => this == insertion || this == repetition;
}

class WordResult {
  const WordResult({
    required this.position,
    required this.kind,
    required this.expected,
    required this.heard,
    this.startS,
    this.endS,
    this.gapS,
    this.attempts = const [],
  });

  factory WordResult.fromJson(Json j) => WordResult(
        position: j['position'] as int,
        kind: WordKind.fromJson(j['kind'] as String),
        expected: j['expected'] as String?,
        heard: j['heard'] as String?,
        startS: _double(j['start_s']),
        endS: _double(j['end_s']),
        gapS: _double(j['gap_s']),
        attempts: (j['attempts'] as List<dynamic>? ?? const []).cast<String>(),
      );

  final int position;
  final WordKind kind;
  final String? expected;
  final String? heard;
  final double? startS;
  final double? endS;
  final double? gapS;
  final List<String> attempts;
}

class UtteranceResult {
  const UtteranceResult({
    required this.id,
    required this.pageIdx,
    required this.sentenceIdx,
    required this.transcript,
    required this.accuracy,
    required this.wordsCorrect,
    required this.expectedCount,
    required this.wcpm,
    required this.asrMs,
    required this.scoringMs,
    required this.words,
  });

  factory UtteranceResult.fromJson(Json j) => UtteranceResult(
        id: j['id'] as String,
        pageIdx: j['page_idx'] as int,
        sentenceIdx: j['sentence_idx'] as int,
        transcript: j['transcript'] as String,
        accuracy: _double(j['accuracy'])!,
        wordsCorrect: j['words_correct'] as int,
        expectedCount: j['expected_count'] as int,
        wcpm: _double(j['wcpm']),
        asrMs: _double(j['asr_ms'])!,
        scoringMs: _double(j['scoring_ms'])!,
        words: _list(j['words'], WordResult.fromJson),
      );

  final String id;
  final int pageIdx;
  final int sentenceIdx;
  final String transcript;
  final double accuracy;
  final int wordsCorrect;
  final int expectedCount;
  final double? wcpm;
  final double asrMs;
  final double scoringMs;
  final List<WordResult> words;

  bool get hasErrors => words.any((w) => w.kind.isError);
}

class ReadingSession {
  const ReadingSession({required this.id, required this.storyId});

  factory ReadingSession.fromJson(Json j) =>
      ReadingSession(id: j['id'] as String, storyId: j['story_id'] as String);

  final String id;
  final String storyId;
}

class SessionComplete {
  const SessionComplete({
    required this.stars,
    required this.accuracy,
    required this.wcpm,
    required this.leveledUp,
    required this.newLevel,
  });

  factory SessionComplete.fromJson(Json j) => SessionComplete(
        stars: j['stars'] as int,
        accuracy: _double(j['accuracy'])!,
        wcpm: _double(j['wcpm']),
        leveledUp: j['leveled_up'] as bool,
        newLevel: j['new_level'] as int,
      );

  final int stars;
  final double accuracy;
  final double? wcpm;
  final bool leveledUp;
  final int newLevel;
}

enum NodeState { completed, current, locked }

class MapStory {
  const MapStory({required this.storyId, required this.title, required this.bestStars});

  factory MapStory.fromJson(Json j) => MapStory(
        storyId: j['story_id'] as String,
        title: j['title'] as String,
        bestStars: j['best_stars'] as int,
      );

  final String storyId;
  final String title;
  final int bestStars;
}

class MapNode {
  const MapNode({
    required this.level,
    required this.name,
    required this.state,
    required this.stories,
    required this.mastery,
  });

  factory MapNode.fromJson(Json j) => MapNode(
        level: j['level'] as int,
        name: j['name'] as String,
        state: NodeState.values.byName(j['state'] as String),
        stories: _list(j['stories'], MapStory.fromJson),
        mastery: _double(j['mastery'])!,
      );

  final int level;
  final String name;
  final NodeState state;
  final List<MapStory> stories;
  final double mastery;

  int get stars => stories.fold(0, (n, s) => n + s.bestStars);
}

class ProgressMap {
  const ProgressMap({
    required this.currentLevel,
    required this.totalStars,
    required this.streakDays,
    required this.nodes,
  });

  factory ProgressMap.fromJson(Json j) => ProgressMap(
        currentLevel: j['current_level'] as int,
        totalStars: j['total_stars'] as int,
        streakDays: j['streak_days'] as int,
        nodes: _list(j['nodes'], MapNode.fromJson),
      );

  final int currentLevel;
  final int totalStars;
  final int streakDays;
  final List<MapNode> nodes;
}
