import 'profile_inputs.dart';

import 'dart:typed_data';

import 'strings.dart';

import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:material_ui/material_ui.dart';

import 'config.dart';

class AccountForm extends StatefulWidget {
  const AccountForm({super.key});
  @override
  State<AccountForm> createState() => _AccountFormState();
}

class _AccountFormState extends State<AccountForm> {
  final fields = {
    for (final key in [
      'proof',
      'login',
      'password',
      'confirm',
      'email',
      'username',
      'firstName',
      'lastName',
      'birthDate',
      'country',
      'code',
    ])
      key: TextEditingController(),
  };
  String action = 'login', message = '';
  bool busy = false, googleAvailable = false;
  String? verifier;
  Uint8List? photo;
  bool reveal = false;
  @override
  void initState() {
    super.initState();
    if (connected) checkGoogle();
  }

  Future<void> checkGoogle() async {
    try {
      final state = await request('/auth/google/available');
      if (mounted) setState(() => googleAvailable = state['enabled'] == true);
    } catch (_) {
      // Email login remains available when the optional provider is offline.
    }
  }

  Future<void> openGoogle() async {
    final random = Random.secure();
    final secret = List.generate(
      32,
      (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
    final challenge = sha256.convert(utf8.encode(secret)).toString();
    final uri = Uri.parse('$apiUrl/v1/auth/google/start?challenge=$challenge');
    try {
      if (!await launchUrl(uri, mode: LaunchMode.externalApplication))
        throw Exception('Cannot open Google.');
      if (!mounted) return;
      switchTo('google');
      verifier = secret;
      fields['proof']!.clear();
      message = 'Enter the one-time code displayed after Google sign-in.';
    } catch (e) {
      if (mounted) setState(() => message = e.toString());
    }
  }

  static const titles = {
    'google': 'Continue with Google',
    'link': 'Link my Google account',
    'login': 'Sign in',
    'register': 'Create account',
    'profile': 'Profile details',
    'verify': 'Verify email',
    'resend': 'Request reset code',
    'reset': 'Reset password',
  };
  String read(String key) =>
      key == 'password' ? fields[key]!.text : fields[key]!.text.trim();

  @override
  void dispose() {
    for (final c in fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  void switchTo(String page) {
    setState(() {
      if (page == 'login') {
        verifier = null;
        photo = null;
        for (final name in [
          'proof',
          'firstName',
          'lastName',
          'country',
          'birthDate',
          'username',
        ]) {
          fields[name]!.clear();
        }
      }
      reveal = false;
      fields['confirm']!.clear();
      action = page;
      message = '';
      fields['code']!.clear();
      fields['password']!.clear();
    });
  }

  Future<void> pick() async {
    setState(() {
      busy = true;
      message = '';
    });
    try {
      final bytes = await choosePhoto();
      if (mounted && bytes != null) photo = bytes;
    } catch (e) {
      if (mounted) message = 'Invalid profile photo.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> submit({bool resend = false}) async {
    if (busy) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      if (action == 'register') {
        if (['username', 'email', 'password'].any((k) => read(k).isEmpty))
          throw Exception('Complete all fields.');
        if (!RegExp(r'^[A-Za-z0-9_]{3,32}$').hasMatch(read('username')))
          throw Exception('Check the username.');
        if (!RegExp(r'^[^@\s]+@[^@\s]+$').hasMatch(read('email')))
          throw Exception('Check the entered values.');
        if (read('password').runes.length < 10 ||
            read('password').runes.length > 128)
          throw Exception('Use 10 to 128 characters.');
        if (verifier != null && read('password') != fields['confirm']!.text)
          throw Exception('Passwords do not match.');
        setState(() {
          action = 'profile';
          reveal = false;
        });
        return;
      }
      final path = resend
          ? 'resend'
          : action == 'profile'
          ? 'register'
          : action;
      final keys = switch (path) {
        'google' => ['proof'],
        'link' => ['password'],
        'login' => ['login', 'password'],
        'register' => [
          'username',
          'email',
          'password',
          'firstName',
          'lastName',
          'birthDate',
          'country',
        ],
        'verify' => ['email', 'code'],
        'reset' => ['email', 'code', 'password'],
        _ => ['email'],
      };
      if (keys.any((key) => read(key).isEmpty))
        throw Exception('Complete all fields.');
      if (['register', 'reset'].contains(path) && read('password').length < 10)
        throw Exception('Use at least 10 characters.');
      final google =
          verifier != null && ['google', 'link', 'register'].contains(path);
      final result = google
          ? await request(
              '/auth/google/exchange',
              body: {
                'verifier': verifier,
                'proof': read('proof').toLowerCase(),
                if (path == 'link') 'password': read('password'),
                if (path == 'register')
                  'profile': {
                    for (final key in keys) key: read(key),
                    if (photo != null) 'photo': base64Encode(photo!),
                  },
              },
            )
          : await request(
              '/auth/$path',
              body: {
                for (final key in keys) key: read(key),
                if (path == 'register' && photo != null)
                  'photo': base64Encode(photo!),
                if (path == 'resend')
                  'purpose': action == 'verify' ? 'verify' : 'reset',
              },
            );
      if (!mounted) return;
      if (result['profileRequired'] == true ||
          result['passwordRequired'] == true) {
        fields['email']!.text = result['email'];
        switchTo(result['profileRequired'] == true ? 'register' : 'link');
        message = action == 'link'
            ? 'Enter your current Sigma password to link this Google identity.'
            : 'Complete your Sigma profile and create a password.';
      } else if (result['token'] != null) {
        accessToken = result['token'];
        Navigator.pop(context, result['userId'] as int);
      } else if (path == 'reset') {
        fields['login']!.text = read('email');
        switchTo('login');
        message = 'Password changed. Sign in again.';
      } else {
        if (result['email'] != null) fields['email']!.text = result['email'];
        verifier = null;
        switchTo(
          result['verificationRequired'] == true || action == 'verify'
              ? 'verify'
              : 'reset',
        );
        message = 'Check your inbox. Codes expire after 10 minutes.';
      }
    } catch (e) {
      if (mounted) setState(() => message = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget field(String key, String title) => TextField(
    key: ValueKey(key),
    controller: fields[key],
    enabled: !busy && !(key == 'email' && verifier != null),
    keyboardType: key == 'email'
        ? TextInputType.emailAddress
        : key == 'code'
        ? TextInputType.number
        : TextInputType.text,
    obscureText: (key == 'password' || key == 'confirm') && !reveal,
    autocorrect: false,
    decoration: InputDecoration(
      labelText: context.tr(title),
      suffixIcon: key == 'birthDate'
          ? IconButton(
              onPressed: busy
                  ? null
                  : () => chooseBirthday(context, fields[key]!),
              icon: const Icon(Icons.calendar_today),
            )
          : key == 'password'
          ? IconButton(
              tooltip: context.tr(reveal ? 'Hide password' : 'Show password'),
              onPressed: () => setState(() => reveal = !reveal),
              icon: Icon(reveal ? Icons.visibility_off : Icons.visibility),
            )
          : null,
    ),
  );

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(context.tr(titles[action]!)),
    content: SingleChildScrollView(
      child: SizedBox(
        width: 340,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (action == 'profile') ...[
              if (photo != null)
                ClipOval(
                  child: Image.memory(
                    photo!,
                    width: 72,
                    height: 72,
                    cacheWidth: 160,
                    cacheHeight: 160,
                    fit: BoxFit.cover,
                    errorBuilder: (_, e, s) => const Icon(Icons.broken_image),
                  ),
                ),
              OutlinedButton.icon(
                onPressed: busy ? null : pick,
                icon: const Icon(Icons.add_a_photo_outlined),
                label: Text(
                  context.tr(
                    photo == null ? 'Photo (optional)' : 'Change photo',
                  ),
                ),
              ),
              if (photo != null)
                TextButton(
                  onPressed: busy ? null : () => setState(() => photo = null),
                  child: Text(context.tr('Remove photo')),
                ),
            ] else if (action == 'google')
              field('proof', 'Google handoff code')
            else if (action == 'login')
              field('login', 'Username or email')
            else
              field('email', 'Email'),
            if (action == 'register')
              field('username', 'Username (3–32 letters, digits or _)'),
            if (action == 'profile') ...[
              field('firstName', 'First name'),
              field('lastName', 'Last name'),
              field('birthDate', 'Date of birth (YYYY-MM-DD)'),
              field('country', 'Country'),
            ],
            if (action == 'verify' || action == 'reset')
              field('code', 'Six-digit code'),
            if (!['resend', 'verify', 'google', 'profile'].contains(action))
              field(
                'password',
                ['link', 'login'].contains(action)
                    ? 'Password'
                    : 'Password (10+ characters)',
              ),
            if (action == 'register' && verifier != null)
              field('confirm', 'Confirm password'),
            const SizedBox(height: 16),
            if (message.isNotEmpty) Text(context.notice(message)),
            FilledButton(
              onPressed: busy ? null : () => submit(),
              child: Text(
                context.tr(
                  action == 'register'
                      ? 'Continue'
                      : action == 'profile'
                      ? 'Save and continue'
                      : titles[action]!,
                ),
              ),
            ),
            if (action == 'profile')
              TextButton(
                onPressed: busy
                    ? null
                    : () => setState(() {
                        action = 'register';
                        message = '';
                      }),
                child: Text(context.tr('Edit credentials')),
              ),
            if (action == 'register' && googleAvailable && verifier == null)
              OutlinedButton(
                onPressed: busy ? null : openGoogle,
                child: Text(context.tr('Continue with Google')),
              ),
            if (action == 'login') ...[
              if (googleAvailable)
                OutlinedButton(
                  onPressed: busy ? null : openGoogle,
                  child: Text(context.tr('Continue with Google')),
                ),
              TextButton(
                onPressed: busy ? null : () => switchTo('register'),
                child: Text(context.tr('Create account')),
              ),
              TextButton(
                onPressed: busy ? null : () => switchTo('resend'),
                child: Text(context.tr('Forgot password?')),
              ),
              TextButton(
                onPressed: busy ? null : () => switchTo('verify'),
                child: Text(context.tr('Verify email')),
              ),
            ] else
              TextButton(
                onPressed: busy ? null : () => switchTo('login'),
                child: Text(context.tr('Back to sign in')),
              ),
            if (['verify', 'reset'].contains(action))
              TextButton(
                onPressed: busy ? null : () => submit(resend: true),
                child: Text(context.tr('Resend code')),
              ),
          ],
        ),
      ),
    ),
  );
}
