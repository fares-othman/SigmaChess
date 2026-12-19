import 'dart:convert';

import 'package:http/http.dart' as http;

const apiUrl = String.fromEnvironment('API_URL');
const connected = apiUrl != '';
String? accessToken;

Future<Map<String, dynamic>> request(
  String path, {
  Map<String, dynamic>? body,
}) async {
  if (!connected)
    throw Exception('Preview mode. Start with API_URL to connect.');
  final headers = {
    'Content-Type': 'application/json',
    if (accessToken != null) 'Authorization': 'Bearer $accessToken',
  };
  final uri = Uri.parse('$apiUrl/v1$path');
  final response =
      await (body == null
              ? http.get(uri, headers: headers)
              : http.post(uri, headers: headers, body: jsonEncode(body)))
          .timeout(const Duration(seconds: 20));
  final data =
      jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
  if (response.statusCode >= 400) {
    if (response.statusCode == 401 && !path.startsWith('/auth/'))
      accessToken = null;
    if (data['detail'] is List) throw Exception('Check the entered values.');
    throw Exception(data['detail'] ?? data['code'] ?? 'Request failed.');
  }
  return data;
}
