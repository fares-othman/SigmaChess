import 'package:material_ui/material_ui.dart';

extension StudioStrings on BuildContext {
  bool get arabic => Localizations.localeOf(this).languageCode == 'ar';
  String tr(String label) => arabic ? translations[label] ?? label : label;

  // Only surface known messages. Transport exceptions can include a private URL.
  String notice(String raw) {
    final label = raw.replaceFirst(RegExp(r'^Exception: '), '');
    return tr(
      translations.containsKey(label)
          ? label
          : 'Cannot complete request. Try again.',
    );
  }
}

const translations = <String, String>{
  'Sign in': 'تسجيل الدخول',
  'Sign out': 'تسجيل الخروج',
  'Continue with Google': 'المتابعة باستخدام Google',
  'Link my Google account': 'ربط حسابي على Google',
  'Create account': 'إنشاء حساب',
  'Verify email': 'تأكيد البريد الإلكتروني',
  'Request reset code': 'طلب رمز الاستعادة',
  'Reset password': 'إعادة تعيين كلمة المرور',
  'Google handoff code': 'رمز تسجيل الدخول من Google',
  'Username or email': 'اسم المستخدم أو البريد الإلكتروني',
  'Email': 'البريد الإلكتروني',
  'Username (3–32 letters, digits or _)':
      'اسم المستخدم (٣ إلى ٣٢ حرفًا أو رقمًا أو _)',
  'First name': 'الاسم الأول',
  'Last name': 'اسم العائلة',
  'Date of birth (YYYY-MM-DD)': 'تاريخ الميلاد (YYYY-MM-DD)',
  'Country': 'الدولة',
  'Six-digit code': 'رمز من ستة أرقام',
  'Password': 'كلمة المرور',
  'Password (10+ characters)': 'كلمة المرور (١٠ أحرف على الأقل)',
  'Forgot password?': 'نسيت كلمة المرور؟',
  'Back to sign in': 'العودة لتسجيل الدخول',
  'Resend code': 'إعادة إرسال الرمز',
  'Cannot open Google.': 'تعذّر فتح Google.',
  'Enter the one-time code displayed after Google sign-in.':
      'أدخل الرمز الظاهر بعد تسجيل الدخول بحساب Google.',
  'Complete all fields.': 'أكمل جميع الحقول.',
  'Use at least 10 characters.': 'استخدم عشرة أحرف على الأقل.',
  'Enter your current Sigma password to link this Google identity.':
      'أدخل كلمة مرور سيجما الحالية لربط حساب Google.',
  'Complete your Sigma profile and create a password.':
      'أكمل بيانات حساب سيجما وأنشئ كلمة مرور.',
  'Password changed. Sign in again.': 'تغيّرت كلمة المرور. سجّل الدخول مجددًا.',
  'Check your inbox. Codes expire after 10 minutes.':
      'راجع بريدك الإلكتروني. تنتهي صلاحية الرمز بعد عشر دقائق.',
  'Could not sign out. Try again.': 'تعذّر تسجيل الخروج. حاول مجددًا.',
  'Preview mode. Start with API_URL to connect.':
      'وضع المعاينة. حدّد عنوان الخادم API_URL للاتصال.',
  'Cannot complete request. Try again.': 'تعذّر إتمام الطلب. حاول مجددًا.',
  'Email verification not configured.': 'خدمة تأكيد البريد غير مفعّلة.',
  'Email service unavailable.': 'خدمة البريد غير متاحة حاليًا.',
  'Please sign in.': 'سجّل الدخول للمتابعة.',
  'Check profile fields.': 'راجع بيانات الحساب.',
  'Username or email already registered.':
      'اسم المستخدم أو البريد الإلكتروني مسجّل بالفعل.',
  'Invalid or expired code.': 'الرمز غير صحيح أو انتهت صلاحيته.',
  'Invalid credentials or unverified account.':
      'بيانات الدخول غير صحيحة أو الحساب غير مؤكّد.',
  'Try again later.': 'حاول مرة أخرى لاحقًا.',
  'Check the entered values.': 'راجع البيانات التي أدخلتها.',
};
