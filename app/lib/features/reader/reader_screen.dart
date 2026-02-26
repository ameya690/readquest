import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../audio/utterance_recorder.dart';
import '../../core/models.dart';
import '../../core/providers.dart';
import '../../mascot/mascot_mood.dart';
import '../../mascot/mascot_view.dart';
import 'reader_controller.dart';
import 'word_feedback.dart';

class ReaderScreen extends ConsumerStatefulWidget {
  const ReaderScreen({super.key, required this.story});

  final Story story;

  @override
  ConsumerState<ReaderScreen> createState() => _ReaderScreenState();
}

class _ReaderScreenState extends ConsumerState<ReaderScreen> {
  late final ReaderController _c;
  late final UtteranceSource _audio;

  @override
  void initState() {
    super.initState();
    _audio = ref.read(utteranceSourceFactoryProvider)();
    _c = ReaderController(
      api: ref.read(apiProvider),
      audio: _audio,
      child: ref.read(selectedChildProvider)!,
      story: widget.story,
      events: ref.read(eventLoggerProvider),
    )..start();
  }

  @override
  void dispose() {
    _c.dispose();
    _audio.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final mascot = Mascot.fromName(ref.watch(selectedChildProvider)?.mascot ?? 'owly');
    return ListenableBuilder(
      listenable: _c,
      builder: (context, _) => Scaffold(
        appBar: AppBar(
          title: Text(widget.story.title),
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(6),
            child: LinearProgressIndicator(value: _c.progress),
          ),
        ),
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: switch (_c.phase) {
              ReaderPhase.finished => _Finished(controller: _c, mascot: mascot),
              ReaderPhase.error => _Error(message: _c.error ?? 'Something went wrong'),
              _ => _Reading(controller: _c, mascot: mascot),
            },
          ),
        ),
      ),
    );
  }
}

class _Reading extends StatelessWidget {
  const _Reading({required this.controller, required this.mascot});

  final ReaderController controller;
  final Mascot mascot;

  @override
  Widget build(BuildContext context) {
    final c = controller;
    final theme = Theme.of(context);
    final result = c.lastResult;
    return Column(
      children: [
        MascotView(mascot: mascot, mood: c.mood, size: 160),
        const SizedBox(height: 16),
        Expanded(
          child: Center(
            child: SingleChildScrollView(
              child: Column(
                children: [
                  // The other sentences on the page, dimmed, for context.
                  for (var i = 0; i < c.currentPage.length; i++)
                    if (i != c.sentenceIdx)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 4),
                        child: Text(
                          c.currentPage[i],
                          style: theme.textTheme.titleLarge!.copyWith(color: theme.colorScheme.outline),
                          textAlign: TextAlign.center,
                        ),
                      )
                    else
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: result != null
                            ? WordFeedback(result: result)
                            : Text(
                                c.currentSentence,
                                style: theme.textTheme.headlineMedium!.copyWith(fontWeight: FontWeight.w600),
                                textAlign: TextAlign.center,
                              ),
                      ),
                ],
              ),
            ),
          ),
        ),
        if (c.feedbackLatency != null && result != null)
          Text(
            'Feedback in ${c.feedbackLatency!.inMilliseconds} ms '
            '(speech ${result.asrMs.round()} ms, scoring ${result.scoringMs.round()} ms)',
            style: theme.textTheme.bodySmall,
          ),
        const SizedBox(height: 16),
        _Controls(controller: c),
      ],
    );
  }
}

class _Controls extends StatelessWidget {
  const _Controls({required this.controller});

  final ReaderController controller;

  @override
  Widget build(BuildContext context) {
    final c = controller;
    return switch (c.phase) {
      ReaderPhase.starting || ReaderPhase.finishing => const CircularProgressIndicator(),
      ReaderPhase.ready => FilledButton.icon(
          onPressed: c.listen,
          icon: const Icon(Icons.mic),
          label: const Text('Read it!'),
        ),
      ReaderPhase.listening => FilledButton.tonalIcon(
          onPressed: c.stopListening,
          icon: const Icon(Icons.hearing),
          label: const Text("I'm listening..."),
        ),
      ReaderPhase.scoring => const CircularProgressIndicator(),
      ReaderPhase.feedback => Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            OutlinedButton.icon(
              onPressed: c.retry,
              icon: const Icon(Icons.replay),
              label: const Text('Try again'),
            ),
            const SizedBox(width: 16),
            FilledButton.icon(
              onPressed: c.next,
              icon: Icon(c.isLastSentence ? Icons.flag : Icons.arrow_forward),
              label: Text(c.isLastSentence ? 'Finish' : 'Next'),
            ),
          ],
        ),
      ReaderPhase.finished || ReaderPhase.error => const SizedBox.shrink(),
    };
  }
}

class _Finished extends StatelessWidget {
  const _Finished({required this.controller, required this.mascot});

  final ReaderController controller;
  final Mascot mascot;

  @override
  Widget build(BuildContext context) {
    final done = controller.completion!;
    final theme = Theme.of(context);
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          MascotView(mascot: mascot, mood: MascotMood.celebrate, size: 200),
          Text('You read the whole story!', style: theme.textTheme.headlineSmall),
          const SizedBox(height: 12),
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (var i = 0; i < 3; i++)
                Icon(
                  i < done.stars ? Icons.star_rounded : Icons.star_outline_rounded,
                  size: 48,
                  color: Colors.amber.shade600,
                ),
            ],
          ),
          if (done.leveledUp) ...[
            const SizedBox(height: 12),
            Text('New level unlocked: ${done.newLevel}!', style: theme.textTheme.titleLarge),
          ],
          const SizedBox(height: 24),
          FilledButton(onPressed: () => context.go('/home'), child: const Text('Back to the map')),
        ],
      ),
    );
  }
}

class _Error extends StatelessWidget {
  const _Error({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            OutlinedButton(onPressed: () => context.go('/home'), child: const Text('Go back')),
          ],
        ),
      );
}
