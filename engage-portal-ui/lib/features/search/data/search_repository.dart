import '../../../core/network/api_client.dart';

class SearchRepository {
  SearchRepository(this._client);

  final ApiClient _client;

  Future<Map<String, dynamic>> search({
    required String q,
    String location = '',
    bool? remote,
    String datePosted = '',
    bool? easyApply,
    String experienceLevel = '',
    String sort = 'recent',
    int start = 0,
    int limit = 25,
  }) async {
    final resp = await _client.get('/v1/jobs/search', query: {
      'q': q,
      if (location.isNotEmpty) 'location': location,
      if (remote != null) 'remote': remote,
      if (datePosted.isNotEmpty) 'datePosted': datePosted,
      if (easyApply != null) 'easyApply': easyApply,
      if (experienceLevel.isNotEmpty) 'experienceLevel': experienceLevel,
      'sort': sort,
      'start': start,
      'limit': limit,
    });
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> getJob(String jobId) async {
    final resp = await _client.get('/jobs/$jobId');
    return Map<String, dynamic>.from(resp.data as Map);
  }

  Future<Map<String, dynamic>> quota() async {
    final resp = await _client.get('/v1/quota');
    return Map<String, dynamic>.from(resp.data as Map);
  }
}
