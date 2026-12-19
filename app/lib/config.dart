import 'dart:convert';

import 'package:http/http.dart' as http;

const apiUrl = String.fromEnvironment('API_URL');
// The caller owns an injected transport. The command-line smoke test uses HTTP directly.
http.Client? transport;
bool get connected => apiUrl.isNotEmpty || transport != null;
String? accessToken;

class RequestFailure implements Exception {
  const RequestFailure(this.status, this.message);
  final int status;
  final String message;
  @override
  String toString() => 'Exception: $message';
}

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
              ? (transport?.get ?? http.get)(uri, headers: headers)
              : (transport?.post ?? http.post)(
                  uri,
                  headers: headers,
                  body: jsonEncode(body),
                ))
          .timeout(const Duration(seconds: 20));
  final data =
      jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
  if (response.statusCode >= 400) {
    if (response.statusCode == 401 && !path.startsWith('/auth/'))
      accessToken = null;
    if (data['detail'] is List) throw Exception('Check the entered values.');
    throw RequestFailure(
      response.statusCode,
      data['detail'] ?? data['code'] ?? 'Request failed.',
    );
  }
  return data;
}
