import 'dart:typed_data';

import 'package:file_selector/file_selector.dart';
import 'package:material_ui/material_ui.dart';

Future<Uint8List?> choosePhoto() async {
  const formats = XTypeGroup(
    label: 'JPEG / PNG',
    extensions: ['png', 'jpg', 'jpeg'],
    mimeTypes: ['image/png', 'image/jpeg'],
    uniformTypeIdentifiers: ['public.png', 'public.jpeg'],
  );
  final file = await openFile(acceptedTypeGroups: [formats]);
  if (file == null) return null;
  if (await file.length() > 2097152) throw Exception('Invalid profile photo.');
  final bytes = await file.readAsBytes();

  if (bytes.isEmpty || bytes.length > 2097152)
    throw Exception('Invalid profile photo.');
  return bytes;
}

Future<void> chooseBirthday(
  BuildContext context,
  TextEditingController input,
) async {
  final today = DateUtils.dateOnly(DateTime.now());
  final last = DateTime(today.year, today.month, today.day - 1);
  final first = DateTime(1000);
  final current = DateTime.tryParse(input.text);
  final value = await showDatePicker(
    context: context,
    firstDate: first,
    lastDate: last,
    initialDate:
        current == null || current.isBefore(first) || current.isAfter(last)
        ? DateTime(2000)
        : current,
  );
  if (context.mounted && value != null)
    input.text = value.toIso8601String().split('T').first;
}
