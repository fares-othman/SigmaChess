import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'board.dart';

String formatClock(int ms) {
  final seconds = (ms.clamp(0, 99999999) + 999) ~/ 1000;
  return '${(seconds ~/ 60).toString().padLeft(2, '0')}:${(seconds % 60).toString().padLeft(2, '0')}';
}

class PlayerClock extends StatefulWidget {
  const PlayerClock({super.key, required this.snapshot, required this.black});
  final Map<String, dynamic> snapshot;
  final bool black;
  @override
  State<PlayerClock> createState() => _PlayerClockState();
}

class _PlayerClockState extends State<PlayerClock> {
  final elapsed = Stopwatch()..start();
  Timer? tick;
  bool get active =>
      widget.snapshot['state'] == 'playing' &&
      (widget.snapshot['fen'] as String).split(' ')[1] ==
          (widget.black ? 'b' : 'w');
  @override
  void initState() {
    super.initState();
    tick = Timer.periodic(const Duration(milliseconds: 250), (_) {
      if (active) setState(() {});
    });
  }

  @override
  void didUpdateWidget(PlayerClock old) {
    super.didUpdateWidget(old);
    if (old.snapshot != widget.snapshot) elapsed.reset();
  }

  @override
  void dispose() {
    tick?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ms = (widget.snapshot[widget.black ? 'blackMs' : 'whiteMs'] as int) -
        (active ? elapsed.elapsedMilliseconds : 0);
    return Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        margin: const EdgeInsets.only(left: 8),
        decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(6),
            color: active ? pine : cream),
        child: Text(formatClock(ms),
            style: TextStyle(
                color: active ? Colors.white : pine,
                fontWeight: FontWeight.bold,
                fontFeatures: const [FontFeature.tabularFigures()])));
  }
}
