import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'config.dart';

class AccountForm extends StatefulWidget {
  const AccountForm({super.key});
  @override
  State<AccountForm> createState()=>_AccountFormState();
}

class _AccountFormState extends State<AccountForm> {
  final email=TextEditingController(), password=TextEditingController(), name=TextEditingController();
  bool register=false, busy=false;
  String message='';
  @override
  void dispose(){email.dispose();password.dispose();name.dispose();super.dispose();}
  Future<void> submit({bool google=false}) async {
    if(!connected){setState(()=>message='Preview mode. Connect the account service to sign in.');return;}
    setState((){busy=true;message='';});
    try {
      final auth=Supabase.instance.client.auth;
      final redirect=callback.isEmpty?null:callback;
      if(google) {
        await auth.signInWithOAuth(OAuthProvider.google,redirectTo:redirect);
      } else if(register){
        if(name.text.trim().isEmpty) throw Exception('Enter a display name.');
        final result=await auth.signUp(email:email.text.trim(),password:password.text,
          data:{'name':name.text.trim()},emailRedirectTo:redirect);
        if(result.session==null && mounted) setState(()=>message='Check your email to confirm your account.');
      } else {
        await auth.signInWithPassword(email:email.text.trim(),password:password.text);
      }
      if(mounted && auth.currentSession!=null) Navigator.pop(context);
    } catch(e){if(mounted)setState(()=>message=e.toString());}
    finally {if(mounted)setState(()=>busy=false);}
  }
  @override
  Widget build(BuildContext context)=>AlertDialog(title:Text(register?'Create account':'Sign in'),
    content:SingleChildScrollView(child:SizedBox(width:320,child:Column(mainAxisSize:MainAxisSize.min,children:[
      if(register) TextField(controller:name,decoration:const InputDecoration(labelText:'Display name')),
      TextField(controller:email,keyboardType:TextInputType.emailAddress,decoration:const InputDecoration(labelText:'Email')),
      TextField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'Password')),
      const SizedBox(height:18),
      FilledButton(onPressed:busy?null:()=>submit(),child:Text(register?'Create account':'Sign in')),
      OutlinedButton(onPressed:busy?null:()=>submit(google:true),child:const Text('Continue with Google')),
      TextButton(onPressed:busy?null:()=>setState(()=>register=!register),child:Text(register?'Use an existing account':'Create an account')),
      if(message.isNotEmpty) Text(message),
    ]))));
}
