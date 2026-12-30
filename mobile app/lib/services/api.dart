import 'dart:async';
import 'dart:convert';
import 'dart:io';

class ApiException implements Exception {
  final String message;
  final int status;
  const ApiException(this.message, [this.status = 0]);
  @override
  String toString() => message;
}

class Api {
  static const base = String.fromEnvironment(
    'API_URL',
    defaultValue: 'https://branchwise-api.onrender.com/api',
  );
  final _client = HttpClient()..connectionTimeout = const Duration(seconds: 20);
  final Map<String, Cookie> _cookies = {};
  void clearSession() => _cookies.clear();
  Future<dynamic> get(String path, [Map<String, String>? query]) =>
      request('GET', path, query: query);
  Future<dynamic> post(String path, Map<String, dynamic> body) =>
      request('POST', path, body: body);
  Future<dynamic> request(
    String method,
    String path, {
    Map<String, String>? query,
    Map<String, dynamic>? body,
    String? idempotencyKey,
  }) async {
    final uri = Uri.parse('$base$path').replace(queryParameters: query);
    if (uri.scheme != 'https') {
      throw const ApiException('يجب استخدام HTTPS للاتصال.');
    }
    try {
      return await (() async {
        final req = await _client.openUrl(method, uri);
        req.followRedirects = false;
        req.headers.set(HttpHeaders.acceptHeader, 'application/json');
        if (idempotencyKey != null) {
          req.headers.set('Idempotency-Key', idempotencyKey);
        }
        _cookies.removeWhere(
          (_, c) =>
              c.maxAge == 0 ||
              (c.expires != null && c.expires!.isBefore(DateTime.now())),
        );
        req.cookies.addAll(_cookies.values);
        final csrf = _cookies['branchwise_csrf'];
        if (csrf != null && method != 'GET') {
          req.headers.set('X-CSRF-Token', Uri.decodeComponent(csrf.value));
        }
        if (body != null) {
          req.headers.contentType = ContentType.json;
          req.write(jsonEncode(body));
        }
        final res = await req.close();
        for (final c in res.cookies) {
          _cookies[c.name] = c;
        }
        final raw = await utf8.decoder.bind(res).join();
        dynamic value;
        try {
          value = raw.isEmpty ? null : jsonDecode(raw);
        } on FormatException {
          throw const ApiException('الخادم أعاد استجابة غير صالحة.');
        }
        if (res.statusCode >= 400) {
          if (res.statusCode == 401) clearSession();
          final error = value is Map ? value['error'] : null;
          final message = error is Map ? error['message'] : error;
          throw ApiException(
            message?.toString() ?? 'تعذر إكمال الطلب.',
            res.statusCode,
          );
        }
        return value;
      })().timeout(const Duration(seconds: 75));
    } on TimeoutException {
      throw const ApiException(
        'انتهت مهلة الاتصال. حاول مجددًا بعد استيقاظ Render.',
      );
    } on SocketException {
      throw const ApiException('تعذر الاتصال، تحقق من الإنترنت.');
    } on HandshakeException {
      throw const ApiException('تعذر التحقق من شهادة أمان الخادم.');
    }
  }
}
