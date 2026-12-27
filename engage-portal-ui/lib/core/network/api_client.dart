import 'package:dio/dio.dart';

import '../config/portal_config.dart';

class ApiClient {
  ApiClient(PortalConfig config)
      : _dio = Dio(BaseOptions(
          baseUrl: config.apiBase,
          headers: _authHeaders(config.accessToken),
          connectTimeout: const Duration(seconds: 30),
          receiveTimeout: const Duration(seconds: 120),
          sendTimeout: const Duration(seconds: 30),
        ));

  final Dio _dio;

  static Map<String, String> _authHeaders(String token) {
    if (token.isEmpty) return {};
    return {'Authorization': 'Bearer $token'};
  }

  Future<Response<dynamic>> get(
    String path, {
    Map<String, dynamic>? query,
    Options? options,
  }) {
    return _dio.get<dynamic>(path, queryParameters: query, options: options);
  }

  Future<Response<dynamic>> post(String path, {Object? data}) {
    return _dio.post<dynamic>(path, data: data);
  }

  Future<Response<dynamic>> patch(String path, {Object? data}) {
    return _dio.patch<dynamic>(path, data: data);
  }

  Future<Response<dynamic>> delete(String path) {
    return _dio.delete<dynamic>(path);
  }
}
