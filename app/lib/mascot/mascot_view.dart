import 'package:material_ui/material_ui.dart';
import 'package:rive/rive.dart' as rive;

import 'mascot_mood.dart';

/// Renders a Charmotion mascot and drives its `mood` through Rive data
/// binding (`CharacterViewModelMachine` -> view model `Character`), falling
/// back to the `CharacterStateMachine` number input, and finally to an emoji
/// if Rive can't load (e.g. in widget tests, where the native runtime isn't
/// initialised).
class MascotView extends StatefulWidget {
  const MascotView({
    super.key,
    required this.mascot,
    required this.mood,
    this.size = 180,
    this.useRive = true,
  });

  final Mascot mascot;
  final MascotMood mood;
  final double size;

  /// Set false in tests to skip loading the native runtime.
  final bool useRive;

  @override
  State<MascotView> createState() => _MascotViewState();
}

class _MascotViewState extends State<MascotView> {
  rive.File? _file;
  rive.RiveWidgetController? _controller;
  rive.ViewModelInstance? _viewModel;
  rive.ViewModelInstanceNumber? _moodProperty;
  rive.NumberInput? _moodInput;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    if (widget.useRive) _load();
  }

  @override
  void didUpdateWidget(MascotView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.mascot != widget.mascot && widget.useRive) {
      _disposeRive();
      _load();
    } else if (oldWidget.mood != widget.mood) {
      _applyMood();
    }
  }

  Future<void> _load() async {
    try {
      final file = await rive.File.asset(widget.mascot.asset, riveFactory: rive.Factory.rive);
      if (file == null) throw StateError('could not decode ${widget.mascot.asset}');
      rive.RiveWidgetController? bound;
      rive.RiveWidgetController controller;
      try {
        bound = rive.RiveWidgetController(
          file,
          stateMachineSelector: rive.StateMachineSelector.byName('CharacterViewModelMachine'),
        );
        _viewModel = bound.dataBind(rive.DataBind.auto());
        _moodProperty = _viewModel!.number('mood');
        controller = bound;
      } on Object {
        // Older rigs: classic state-machine input instead of data binding.
        bound?.dispose();
        _viewModel = null;
        _moodProperty = null;
        controller = rive.RiveWidgetController(
          file,
          stateMachineSelector: rive.StateMachineSelector.byName('CharacterStateMachine'),
        );
        // ignore: deprecated_member_use
        _moodInput = controller.stateMachine.number('mood');
      }
      if (!mounted) {
        controller.dispose();
        file.dispose();
        return;
      }
      setState(() {
        _file = file;
        _controller = controller;
      });
      _applyMood();
    } on Object catch (e) {
      debugPrint('MascotView: Rive unavailable, using fallback ($e)');
      if (mounted) setState(() => _failed = true);
    }
  }

  void _applyMood() {
    final value = riveMoodValue[widget.mood]!.toDouble();
    _moodProperty?.value = value;
    _moodInput?.value = value;
  }

  void _disposeRive() {
    _moodInput?.dispose();
    _viewModel?.dispose();
    _controller?.dispose();
    _file?.dispose();
    _moodInput = null;
    _moodProperty = null;
    _viewModel = null;
    _controller = null;
    _file = null;
  }

  @override
  void dispose() {
    _disposeRive();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    return SizedBox.square(
      dimension: widget.size,
      child: Semantics(
        label: '${widget.mascot.label} is ${widget.mood.name}',
        excludeSemantics: true,
        child: switch ((widget.useRive && !_failed, controller)) {
          (true, final rive.RiveWidgetController c) => rive.RiveWidget(controller: c, fit: rive.Fit.contain),
          (true, null) => const Center(child: CircularProgressIndicator()),
          _ => _Fallback(mood: widget.mood, size: widget.size),
        },
      ),
    );
  }
}

class _Fallback extends StatelessWidget {
  const _Fallback({required this.mood, required this.size});

  final MascotMood mood;
  final double size;

  @override
  Widget build(BuildContext context) => Center(
        child: Text(moodEmoji[mood]!, style: TextStyle(fontSize: size * 0.5)),
      );
}
