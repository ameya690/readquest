import 'package:material_ui/material_ui.dart';

import '../../core/models.dart';

/// The sentence, re-drawn word by word with what the child actually said.
///
/// Kid-facing colours stay gentle: errors are amber with the word underlined
/// (never red), extras are small grey bubbles.
class WordFeedback extends StatelessWidget {
  const WordFeedback({super.key, required this.result});

  final UtteranceResult result;

  static Color colorFor(WordKind k, ColorScheme cs) => switch (k) {
        WordKind.correct => Colors.green.shade700,
        WordKind.selfCorrection => Colors.teal.shade600,
        WordKind.hesitation => Colors.indigo.shade400,
        WordKind.substitution || WordKind.omission => Colors.amber.shade800,
        WordKind.insertion || WordKind.repetition => cs.outline,
      };

  static String? hintFor(WordResult w) => switch (w.kind) {
        WordKind.substitution => 'You said "${w.heard}"',
        WordKind.omission => 'Skipped',
        WordKind.selfCorrection => 'You fixed it!',
        WordKind.hesitation => 'Tricky one',
        WordKind.repetition => 'Said twice',
        WordKind.insertion => 'Extra word',
        WordKind.correct => null,
      };

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final base = Theme.of(context).textTheme.headlineMedium!;
    return Wrap(
      spacing: 10,
      runSpacing: 14,
      crossAxisAlignment: WrapCrossAlignment.end,
      children: [
        for (final w in result.words) _word(w, cs, base),
      ],
    );
  }

  Widget _word(WordResult w, ColorScheme cs, TextStyle base) {
    final color = colorFor(w.kind, cs);
    final hint = hintFor(w);
    if (w.kind.isExtra) {
      return Chip(
        label: Text(w.heard ?? '', style: TextStyle(color: color)),
        visualDensity: VisualDensity.compact,
      );
    }
    final text = Text(
      w.expected ?? '',
      style: base.copyWith(
        color: color,
        fontWeight: FontWeight.w600,
        decoration: w.kind.isError ? TextDecoration.underline : null,
        decorationStyle: w.kind == WordKind.omission ? TextDecorationStyle.dashed : null,
        decorationColor: color,
        decorationThickness: 2,
      ),
    );
    return hint == null
        ? text
        : Tooltip(
            message: hint,
            triggerMode: TooltipTriggerMode.tap,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                text,
                Text(hint, style: TextStyle(fontSize: 12, color: color)),
              ],
            ),
          );
  }
}
