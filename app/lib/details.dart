import 'dart:convert';
import 'dart:typed_data';

import 'package:file_selector/file_selector.dart';
import 'package:material_ui/material_ui.dart';

import 'board.dart';
import 'config.dart';
import 'strings.dart';

class AccountDetails extends StatefulWidget {
  const AccountDetails({
    super.key,
    required this.onBack,
    required this.onSaved,
  });
  final VoidCallback onBack, onSaved;
  @override
  State<AccountDetails> createState() => _AccountDetailsState();
}

class _AccountDetailsState extends State<AccountDetails> {
  static const labels = {
    'firstName': 'First name',
    'lastName': 'Last name',
    'birthDate': 'Date of birth (YYYY-MM-DD)',
    'country': 'Country',
  };
  final fields = {for (final k in labels.keys) k: TextEditingController()};
  Map<String, dynamic>? account;
  Uint8List? photo;
  bool busy = false, changedPhoto = false;
  String error = '';

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    for (final c in fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> run(Future<void> Function() action) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      await action();
    } catch (e) {
      if (mounted) error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> load() => run(() async {
    final data = await request('/account');
    if (!mounted) return;
    for (final entry in fields.entries) {
      entry.value.text = data[entry.key];
    }
    photo = data['photo'] == null ? null : base64Decode(data['photo']);
    account = data;
  });

  Future<void> pick() => run(() async {
    const formats = XTypeGroup(
      label: 'JPEG / PNG',
      extensions: ['png', 'jpg', 'jpeg'],
      mimeTypes: ['image/png', 'image/jpeg'],
      uniformTypeIdentifiers: ['public.png', 'public.jpeg'],
    );
    final file = await openFile(acceptedTypeGroups: [formats]);
    if (file == null || !mounted) return;
    if (await file.length() > 2097152)
      throw Exception('Invalid profile photo.');
    final bytes = await file.readAsBytes();
    if (!mounted) return;
    if (bytes.isEmpty || bytes.length > 2097152)
      throw Exception('Invalid profile photo.');
    photo = bytes;
    changedPhoto = true;
  });

  Future<void> save() => run(() async {
    final body = <String, dynamic>{
      for (final e in fields.entries) e.key: e.value.text.trim(),
    };
    if (body.values.any((v) => v.isEmpty))
      throw Exception('Check profile fields.');
    if (changedPhoto)
      body['photo'] = photo == null ? null : base64Encode(photo!);
    await request('/account', body: body);
    if (mounted) widget.onSaved();
  });

  Future<void> birthday() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final last = DateTime(today.year, today.month, today.day - 1);
    final first = DateTime(1000);
    final current = DateTime.tryParse(fields['birthDate']!.text);
    final value = await showDatePicker(
      context: context,
      firstDate: first,
      lastDate: last,
      initialDate:
          current == null || current.isBefore(first) || current.isAfter(last)
          ? DateTime(2000)
          : current,
    );
    if (mounted && value != null)
      fields['birthDate']!.text = value.toIso8601String().split('T').first;
  }

  Widget field(String key) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: TextField(
      controller: fields[key],
      enabled: !busy,
      maxLength: switch (key) {
        'country' => 80,
        'birthDate' => 10,
        _ => 60,
      },
      decoration: InputDecoration(
        counterText: '',
        labelText: context.tr(labels[key]!),
        border: const OutlineInputBorder(),
        suffixIcon: key == 'birthDate'
            ? IconButton(
                onPressed: busy ? null : birthday,
                icon: const Icon(Icons.calendar_today),
              )
            : null,
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final tr = context.tr;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            BackButton(onPressed: busy ? null : widget.onBack),
            Expanded(
              child: Text(
                tr('Account details'),
                style: const TextStyle(
                  fontFamily: 'serif',
                  fontSize: 27,
                  color: pine,
                ),
              ),
            ),
          ],
        ),
        if (busy) const LinearProgressIndicator(),
        if (error.isNotEmpty)
          Text(
            context.notice(error),
            style: TextStyle(color: Theme.of(context).colorScheme.error),
          ),
        if (!busy && account == null)
          TextButton(onPressed: load, child: Text(tr('Retry'))),
        if (account != null) ...[
          const SizedBox(height: 16),
          Wrap(
            spacing: 16,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              ClipOval(
                child: photo == null
                    ? const CircleAvatar(
                        radius: 44,
                        child: Icon(Icons.person, size: 48),
                      )
                    : Image.memory(
                        photo!,
                        width: 88,
                        height: 88,
                        cacheWidth: 180,
                        cacheHeight: 180,
                        fit: BoxFit.cover,
                        errorBuilder: (_, e, s) =>
                            const Icon(Icons.broken_image, size: 52),
                      ),
              ),
              OutlinedButton(
                onPressed: busy ? null : pick,
                child: Text(tr('Change photo')),
              ),
              if (photo != null)
                TextButton(
                  onPressed: busy
                      ? null
                      : () => setState(() {
                          photo = null;
                          changedPhoto = true;
                        }),
                  child: Text(tr('Remove photo')),
                ),
            ],
          ),
          const Divider(height: 38),
          LayoutBuilder(
            builder: (_, box) {
              if (box.maxWidth < 380)
                return Column(
                  children: [field('firstName'), field('lastName')],
                );
              return Row(
                children: [
                  Expanded(child: field('firstName')),
                  const SizedBox(width: 12),
                  Expanded(child: field('lastName')),
                ],
              );
            },
          ),
          field('birthDate'),
          field('country'),
          Card(
            child: Column(
              children: [
                for (final key in ['username', 'email'])
                  ListTile(
                    leading: const Icon(Icons.lock_outline),
                    title: Text(tr(key == 'username' ? 'Username' : 'Email')),
                    subtitle: Text(
                      account![key],
                      textDirection: TextDirection.ltr,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: busy ? null : save,
            child: Text(tr('Save changes')),
          ),
        ],
      ],
    );
  }
}
