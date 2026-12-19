import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'board.dart';
import 'config.dart';
import 'strings.dart';

class ChangePassword extends StatefulWidget {
  const ChangePassword({
    super.key,
    required this.onBack,
    required this.onChanged,
    required this.onExpired,
  });
  final VoidCallback onChanged, onBack, onExpired;
  @override
  State<ChangePassword> createState() => _ChangePasswordState();
}

class _ChangePasswordState extends State<ChangePassword> {
  final code = TextEditingController(),
      password = TextEditingController(),
      confirm = TextEditingController();
  bool busy = false, showPassword = false, showConfirm = false;
  String? grant;
  String email = '', notice = '';

  @override
  void initState() {
    super.initState();
    submit('send');
  }

  @override
  void dispose() {
    code.dispose();
    password.dispose();
    confirm.dispose();
    super.dispose();
  }

  Future<void> submit(String action) async {
    if (busy) return;
    setState(() {
      busy = true;
      notice = '';
    });
    try {
      if (action == 'verify' && code.text.length != 6)
        throw Exception('Six-digit code');
      if (action == 'change') {
        if (password.text.runes.length < 10 || password.text.runes.length > 128)
          throw Exception('Use 10 to 128 characters.');
        if (password.text != confirm.text)
          throw Exception('Passwords do not match.');
      }
      final data = await request(
        '/account/password/$action',
        body: switch (action) {
          'verify' => {'code': code.text},
          'change' => {'grant': grant, 'password': password.text},
          _ => <String, dynamic>{},
        },
      );
      if (!mounted) return;
      if (action == 'send') {
        email = data['email'];
        if (data['sent'] == true) code.clear();
        notice = data['sent'] == true
            ? 'Check your inbox. Codes expire after 10 minutes.'
            : 'Use the last code or resend after one minute.';
      } else if (action == 'verify') {
        code.clear();
        grant = data['grant'];
      } else {
        grant = null;
        password.clear();
        confirm.clear();
        widget.onChanged();
      }
    } catch (e) {
      if (!mounted) return;
      if (e is RequestFailure && e.status == 401) {
        widget.onExpired();
        return;
      }
      if (e is RequestFailure && e.status == 400 && action == 'change') {
        grant = null;
        password.clear();
        confirm.clear();
        showConfirm = showPassword = false;
      }
      notice = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget secret(bool second) {
    final reveal = second ? showConfirm : showPassword;
    return TextField(
      controller: second ? confirm : password,
      obscureText: !reveal,
      enableSuggestions: false,
      autocorrect: false,
      enabled: !busy,
      decoration: InputDecoration(
        border: const OutlineInputBorder(),
        labelText: context.tr(second ? 'Confirm new password' : 'New password'),
        suffixIcon: IconButton(
          tooltip: context.tr(reveal ? 'Hide password' : 'Show password'),
          onPressed: () => setState(() {
            if (second) {
              showConfirm = !showConfirm;
            } else {
              showPassword = !showPassword;
            }
          }),
          icon: Icon(reveal ? Icons.visibility_off : Icons.visibility),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final tr = context.tr;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            IconButton(
              onPressed: busy ? null : widget.onBack,
              icon: const BackButtonIcon(),
            ),
            Expanded(
              child: Text(
                tr(grant == null ? 'Verify your email' : 'Change password'),
                style: const TextStyle(
                  color: pine,
                  fontWeight: FontWeight.bold,
                  fontSize: 24,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        if (busy) const LinearProgressIndicator(),
        if (notice.isNotEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 12),
            child: Text(context.notice(notice), textAlign: TextAlign.center),
          ),
        if (grant == null) ...[
          if (email.isNotEmpty) ...[
            Card(
              color: cream,
              child: ListTile(
                leading: const Icon(Icons.mail_outline),
                title: Text(email, textDirection: TextDirection.ltr),
              ),
            ),
            const SizedBox(height: 18),
            TextField(
              controller: code,
              enabled: !busy,
              keyboardType: TextInputType.number,
              autofillHints: const [AutofillHints.oneTimeCode],
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              maxLength: 6,
              textDirection: TextDirection.ltr,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 24, letterSpacing: 10),
              decoration: InputDecoration(
                labelText: tr('Six-digit code'),
                counterText: '',
                border: const OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 18),
            FilledButton(
              onPressed: busy ? null : () => submit('verify'),
              child: Text(tr('Verify code')),
            ),
          ],
          TextButton(
            onPressed: busy ? null : () => submit('send'),
            child: Text(tr('Resend code')),
          ),
        ] else ...[
          Card(
            color: cream,
            child: ListTile(
              leading: const Icon(Icons.check_circle, color: pine),
              title: Text(tr('Email verified')),
            ),
          ),
          const SizedBox(height: 18),
          secret(false),
          const SizedBox(height: 18),
          secret(true),
          const SizedBox(height: 12),
          Text(tr('Changing your password signs you out on all devices.')),
          const SizedBox(height: 16),
          FilledButton(
            onPressed: busy ? null : () => submit('change'),
            child: Text(tr('Save new password')),
          ),
        ],
      ],
    );
  }
}
