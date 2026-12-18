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
      'login',
      'password',
      'email',
      'username',
      'firstName',
      'lastName',
      'birthDate',
      'country',
      'code'
    ])
      key: TextEditingController()
  };
  String action = 'login', message = '';
  bool busy = false;
  static const titles = {
    'login': 'Sign in',
    'register': 'Create account',
    'verify': 'Verify email',
    'resend': 'Request reset code',
    'reset': 'Reset password'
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
      action = page;
      message = '';
      fields['code']!.clear();
      fields['password']!.clear();
    });
  }

  Future<void> submit({bool resend = false}) async {
    if (busy) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      final path = resend ? 'resend' : action;
      final keys = switch (path) {
        'login' => ['login', 'password'],
        'register' => [
            'username',
            'email',
            'password',
            'firstName',
            'lastName',
            'birthDate',
            'country'
          ],
        'verify' => ['email', 'code'],
        'reset' => ['email', 'code', 'password'],
        _ => ['email']
      };
      if (keys.any((key) => read(key).isEmpty))
        throw Exception('Complete all fields.');
      if (['register', 'reset'].contains(path) && read('password').length < 10)
        throw Exception('Use at least 10 characters.');
      final result = await request('/auth/$path', body: {
        for (final key in keys) key: read(key),
        if (path == 'resend') 'purpose': action == 'verify' ? 'verify' : 'reset'
      });
      if (!mounted) return;
      if (result['token'] != null) {
        accessToken = result['token'];
        Navigator.pop(context, result['userId'] as int);
      } else if (path == 'reset') {
        fields['login']!.text = read('email');
        switchTo('login');
        message = 'Password changed. Sign in again.';
      } else {
        switchTo(path == 'register' || action == 'verify' ? 'verify' : 'reset');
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
      enabled: !busy,
      keyboardType: key == 'email'
          ? TextInputType.emailAddress
          : key == 'code'
              ? TextInputType.number
              : TextInputType.text,
      obscureText: key == 'password',
      autocorrect: false,
      decoration: InputDecoration(labelText: title));

  @override
  Widget build(BuildContext context) => AlertDialog(
      title: Text(titles[action]!),
      content: SingleChildScrollView(
          child: SizedBox(
              width: 340,
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                if (action == 'login')
                  field('login', 'Username or email')
                else
                  field('email', 'Email'),
                if (action == 'register') ...[
                  field('username', 'Username (3–32 letters, digits or _)'),
                  field('firstName', 'First name'),
                  field('lastName', 'Last name'),
                  field('birthDate', 'Date of birth (YYYY-MM-DD)'),
                  field('country', 'Country'),
                ],
                if (action == 'verify' || action == 'reset')
                  field('code', 'Six-digit code'),
                if (!['resend', 'verify'].contains(action))
                  field(
                      'password',
                      action == 'login'
                          ? 'Password'
                          : 'Password (10+ characters)'),
                const SizedBox(height: 16),
                if (message.isNotEmpty) Text(message),
                FilledButton(
                    onPressed: busy ? null : () => submit(),
                    child: Text(titles[action]!)),
                if (action == 'login') ...[
                  TextButton(
                      onPressed: busy ? null : () => switchTo('register'),
                      child: const Text('Create account')),
                  TextButton(
                      onPressed: busy ? null : () => switchTo('resend'),
                      child: const Text('Forgot password?')),
                  TextButton(
                      onPressed: busy ? null : () => switchTo('verify'),
                      child: const Text('Verify email')),
                ] else
                  TextButton(
                      onPressed: busy ? null : () => switchTo('login'),
                      child: const Text('Back to sign in')),
                if (['verify', 'reset'].contains(action))
                  TextButton(
                      onPressed: busy ? null : () => submit(resend: true),
                      child: const Text('Resend code')),
              ]))));
}
