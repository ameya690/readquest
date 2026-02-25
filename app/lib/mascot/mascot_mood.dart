/// What the mascot is doing, in app terms, and how that maps onto the
/// Charmotion characters' `mood` number (0-9). See assets/rive/ATTRIBUTION.md.
library;

enum Mascot {
  owly('Owly', 'assets/rive/owly.riv'),
  kiko('Kiko', 'assets/rive/kiko.riv'),
  gummo('Gummo', 'assets/rive/gummo.riv');

  const Mascot(this.label, this.asset);

  final String label;
  final String asset;

  static Mascot fromName(String name) =>
      Mascot.values.firstWhere((m) => m.name == name, orElse: () => Mascot.owly);
}

enum MascotMood {
  /// Waiting for the child to start.
  idle,

  /// Child is reading aloud.
  listening,

  /// Utterance sent; waiting on scoring.
  thinking,

  /// Sentence read correctly.
  happy,

  /// A miscue: the mascot perks up ("let's look at that word"). Deliberately
  /// NOT the rig's "sad" mood - a disappointed face for a misread word is the
  /// wrong signal for a 5-year-old.
  attention,

  /// Story finished.
  celebrate,

  /// Generating a story.
  loading,

  /// Long inactivity.
  sleeping,
}

/// The single source of truth for the mapping. Rig moods:
/// 0 idle, 1 happy, 2 wave, 3 thinking, 4 sad, 5 loading, 6 listening,
/// 7 talking, 8 sleeping, 9 attention.
const Map<MascotMood, int> riveMoodValue = {
  MascotMood.idle: 0,
  MascotMood.listening: 6,
  MascotMood.thinking: 3,
  MascotMood.happy: 1,
  MascotMood.attention: 9,
  MascotMood.celebrate: 2,
  MascotMood.loading: 5,
  MascotMood.sleeping: 8,
};

/// Rig mood we never use (see [MascotMood.attention]).
const int riveSadMood = 4;

/// Fallback glyph when Rive can't render (tests, unsupported platform).
const Map<MascotMood, String> moodEmoji = {
  MascotMood.idle: '🙂',
  MascotMood.listening: '👂',
  MascotMood.thinking: '🤔',
  MascotMood.happy: '😄',
  MascotMood.attention: '👀',
  MascotMood.celebrate: '🎉',
  MascotMood.loading: '⏳',
  MascotMood.sleeping: '😴',
};
