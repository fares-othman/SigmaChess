import 'package:material_ui/material_ui.dart';

import 'strings.dart';

/// Keep chronology left to right even when the application is in Arabic.
class ReviewBar extends StatelessWidget {
  const ReviewBar({
    super.key,
    required this.step,
    required this.count,
    required this.caption,
    required this.seek,
    this.loading = false,
  });
  final int step, count;
  final String caption;
  final ValueChanged<int> seek;
  final bool loading;
  @override
  Widget build(BuildContext context) => Row(
    textDirection: TextDirection.ltr,
    children: [
      IconButton(
        key: const ValueKey('earlier'),
        onPressed: !loading && step > 0 ? () => seek(step - 1) : null,
        onLongPress: !loading && step > 0 ? () => seek(0) : null,
        tooltip: context.tr('Previous · hold for start'),
        icon: const Icon(Icons.chevron_left),
      ),
      Expanded(
        child: Column(
          children: [
            Text(
              caption,
              textAlign: TextAlign.center,
              textDirection: step == 0 ? null : TextDirection.ltr,
            ),
            Text(
              '$step / $count',
              textDirection: TextDirection.ltr,
              style: Theme.of(context).textTheme.labelMedium,
            ),
          ],
        ),
      ),
      IconButton(
        key: const ValueKey('later'),
        onPressed: step < count ? () => seek(step + 1) : null,
        onLongPress: step < count ? () => seek(count) : null,
        tooltip: context.tr('Next · hold for last'),
        icon: const Icon(Icons.chevron_right),
      ),
    ],
  );
}
