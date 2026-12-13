import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';

const authUrl = String.fromEnvironment('SUPABASE_URL');
const publicKey = String.fromEnvironment('SUPABASE_ANON_KEY');
const apiUrl = String.fromEnvironment('API_URL');
const callback = String.fromEnvironment('AUTH_REDIRECT');
const connected = authUrl != '' && publicKey != '' && apiUrl != '';

Future<Map<String, dynamic>> request(String path, {Map<String, dynamic>? body}) async {
  final session = Supabase.instance.client.auth.currentSession;
  if (session == null) throw Exception('Please sign in.');
  final headers = {'Authorization': 'Bearer ${session.accessToken}', 'Content-Type': 'application/json'};
  final uri = Uri.parse('$apiUrl$path');
  final response = body == null
      ? await http.get(uri, headers: headers)
      : await http.post(uri, headers: headers, body: jsonEncode(body));
  if (response.statusCode >= 400) {
    final data = jsonDecode(response.body);
    throw Exception(data['detail'] ?? 'Request failed.');
  }
  return jsonDecode(response.body) as Map<String, dynamic>;
}
