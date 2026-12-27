import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';

class LibraryRepository {
  LibraryRepository(this._client);

  final ApiClient _client;

  Future<List<Map<String, dynamic>>> list() async {
    final resp = await _client.get('/v1/library');
    final items = resp.data['items'];
    if (items is List) {
      return items
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    }
    return [];
  }

  Future<Map<String, dynamic>> get(String jobId) async {
    final resp = await _client.get('/v1/library/$jobId');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> save(String jobId, {Map<String, dynamic>? job}) async {
    final resp = await _client.post('/v1/library', data: {
      'jobId': jobId,
      if (job != null) 'job': job,
    });
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> startSaveAll({
    required String q,
    String location = '',
    bool? remote,
    bool? easyApply,
    String datePosted = '',
    String sort = 'recent',
    int maxResults = 25,
    int maxPages = 10,
  }) async {
    final resp = await _client.post('/v1/library/save-all', data: {
      'q': q,
      if (location.isNotEmpty) 'location': location,
      if (remote != null) 'remote': remote,
      if (easyApply != null) 'easyApply': easyApply,
      if (datePosted.isNotEmpty) 'datePosted': datePosted,
      'sort': sort,
      'maxResults': maxResults,
      'maxPages': maxPages,
    });
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> getSaveAllJob(String jobId) async {
    final resp = await _client.get('/v1/library/save-all/$jobId');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>?> activeSaveAll() async {
    final resp = await _client.get('/v1/library/save-all-active');
    final job = resp.data is Map ? resp.data['job'] : null;
    if (job is Map) {
      return Map<String, dynamic>.from(job);
    }
    return null;
  }

  Future<Map<String, dynamic>> cancelSaveAll(String jobId) async {
    final resp = await _client.post('/v1/library/save-all/$jobId/cancel');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> patch(String jobId, Map<String, dynamic> body) async {
    final resp = await _client.patch('/v1/library/$jobId', data: body);
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<void> delete(String jobId) async {
    await _client.delete('/v1/library/$jobId');
  }

  Future<Map<String, dynamic>> quota() async {
    final resp = await _client.get('/v1/quota');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<String> export(String format) async {
    final resp = await _client.get(
      '/v1/library/export',
      query: {'format': format},
      options: Options(responseType: ResponseType.plain),
    );
    return '${resp.data ?? ''}';
  }

  Future<Map<String, dynamic>?> applicationByJob(String jobId) async {
    final resp = await _client.get('/applications/by-job/$jobId');
    if (resp.data == null) return null;
    if (resp.data is Map) {
      return Map<String, dynamic>.from(resp.data as Map);
    }
    return null;
  }

  Future<Map<String, dynamic>> score(String jobId) async {
    final resp = await _client.post('/applications/score/$jobId');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> approve(String applicationId) async {
    final resp = await _client.post('/applications/$applicationId/approve');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> markManualDone(String applicationId) async {
    final resp = await _client.post('/applications/$applicationId/mark-manual-done');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> profileConfig() async {
    final resp = await _client.get('/profile-config');
    return Map<String, dynamic>.from(resp.data as Map);
  }
}
