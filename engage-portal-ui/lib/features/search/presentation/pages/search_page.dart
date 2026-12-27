import 'dart:async';

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../../core/config/portal_config.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/router/app_router.dart';
import '../../../common/widgets/job_card.dart';
import '../../../library/data/library_repository.dart';
import '../../data/search_repository.dart';

class SearchPage extends StatefulWidget {
  const SearchPage({super.key});

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  static const _pageSize = 25;

  final _keyword = TextEditingController(text: 'platform engineer');
  final _location = TextEditingController();
  late final SearchRepository _searchRepo;
  late final LibraryRepository _libraryRepo;

  List<Map<String, dynamic>> _items = [];
  int? _nextStart;
  int _page = 1;
  int _totalPages = 1;
  String? _error;
  bool _loading = false;
  bool _saving = false;
  Map<String, dynamic>? _quota;

  bool _remote = false;
  bool _easyApply = false;
  bool _mostRecent = true;
  /// past_24_hours | past_week | past_month | past_60_days
  String _datePosted = 'past_60_days';

  static const _quickRoles = [
    'Software Engineer',
    'AI',
    'ML Engineer',
    'Platform Engineer',
    'Backend',
  ];

  Map<String, dynamic>? _saveJob;
  Timer? _savePoll;

  @override
  void initState() {
    super.initState();
    final client = ApiClient(PortalConfig.fromEnvironment());
    _searchRepo = SearchRepository(client);
    _libraryRepo = LibraryRepository(client);
    _loadQuota();
    _resumeActiveSaveJob();
  }

  @override
  void dispose() {
    _savePoll?.cancel();
    _keyword.dispose();
    _location.dispose();
    super.dispose();
  }

  bool get _saveAllRunning {
    final s = _saveJob?['status'] as String?;
    return s == 'queued' || s == 'running';
  }

  Future<void> _loadQuota() async {
    try {
      final q = await _searchRepo.quota();
      if (mounted) setState(() => _quota = q);
    } catch (_) {}
  }

  Future<void> _resumeActiveSaveJob() async {
    try {
      final job = await _libraryRepo.activeSaveAll();
      if (job == null || !mounted) return;
      setState(() => _saveJob = job);
      final id = '${job['jobId']}';
      if (id.isNotEmpty) _startSavePoll(id);
    } catch (_) {}
  }

  Future<void> _runSearch({int page = 1, bool reset = false}) async {
    final q = _keyword.text.trim();
    if (q.length < 2) {
      setState(() => _error = 'Enter at least 2 characters');
      return;
    }

    final targetPage = page < 1 ? 1 : page;
    final start = (targetPage - 1) * _pageSize;

    setState(() {
      _loading = true;
      _error = null;
      if (reset || targetPage == 1) {
        _items = [];
        _nextStart = null;
        _page = 1;
        _totalPages = 1;
      }
    });

    try {
      final result = await _searchRepo.search(
        q: q,
        location: _location.text.trim(),
        remote: _remote ? true : null,
        easyApply: _easyApply ? true : null,
        datePosted: _datePosted,
        sort: _mostRecent ? 'recent' : 'relevance',
        start: start,
        limit: _pageSize,
      );
      if (!mounted) return;
      final pageItems = (result['items'] as List?)
              ?.whereType<Map>()
              .map((e) => Map<String, dynamic>.from(e))
              .toList() ??
          [];
      final nextStart = (result['nextStart'] as num?)?.toInt();
      setState(() {
        _items = pageItems;
        _page = targetPage;
        _nextStart = nextStart;
        if (nextStart != null && _page >= _totalPages) {
          _totalPages = _page + 1;
        } else if (nextStart == null && _totalPages < _page) {
          _totalPages = _page;
        }
        _loading = false;
      });
      await _loadQuota();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  Future<void> _goNext() async {
    if (_nextStart == null || _loading) return;
    await _runSearch(page: _page + 1);
  }

  Future<void> _goPrev() async {
    if (_page <= 1 || _loading) return;
    await _runSearch(page: _page - 1);
  }

  Future<void> _save(Map<String, dynamic> job) async {
    final id = jobIdOf(job);
    if (id.isEmpty) return;
    setState(() => _saving = true);
    try {
      await _libraryRepo.save(id, job: job);
      if (!mounted) return;
      setState(() {
        job['alreadySaved'] = true;
        _saving = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: const Text('Saved to library'),
          action: SnackBarAction(
            label: 'View library',
            onPressed: () => context.go(AppRoutes.library),
          ),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Save failed: $e')),
      );
    }
  }

  void _startSavePoll(String jobId) {
    _savePoll?.cancel();
    _savePoll = Timer.periodic(const Duration(seconds: 2), (_) => _pollSaveJob(jobId));
  }

  Future<void> _pollSaveJob(String jobId) async {
    try {
      final job = await _libraryRepo.getSaveAllJob(jobId);
      if (!mounted) return;
      setState(() => _saveJob = job);
      final status = job['status'] as String? ?? '';
      if (status == 'completed' ||
          status == 'cancelled' ||
          status == 'failed' ||
          status == 'paused_quota') {
        _savePoll?.cancel();
        _savePoll = null;
        await _loadQuota();
        if (!mounted) return;
        if (status == 'completed' || status == 'cancelled') {
          context.go(AppRoutes.library);
        }
      }
    } catch (_) {}
  }

  Future<void> _saveAll() async {
    final q = _keyword.text.trim();
    if (q.length < 2 || _saveAllRunning) return;
    setState(() => _saving = true);
    try {
      final job = await _libraryRepo.startSaveAll(
        q: q,
        location: _location.text.trim(),
        remote: _remote ? true : null,
        easyApply: _easyApply ? true : null,
        datePosted: _datePosted,
        sort: _mostRecent ? 'recent' : 'relevance',
        maxResults: _pageSize,
        maxPages: 10,
      );
      if (!mounted) return;
      setState(() {
        _saveJob = job;
        _saving = false;
      });
      final id = '${job['jobId']}';
      if (id.isNotEmpty) _startSavePoll(id);
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Save all failed: $e')),
      );
    }
  }

  Future<void> _cancelSaveAll() async {
    final id = '${_saveJob?['jobId'] ?? ''}';
    if (id.isEmpty) return;
    try {
      final job = await _libraryRepo.cancelSaveAll(id);
      if (!mounted) return;
      setState(() => _saveJob = job);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Cancel failed: $e')),
      );
    }
  }

  Widget _quotaBanner(BuildContext context) {
    final remaining = _quota?['remaining'];
    final limit = _quota?['limit'];
    if (remaining == null || limit == null) return const SizedBox.shrink();
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('API quota', style: Theme.of(context).textTheme.labelSmall),
            Text('$remaining / $limit'),
            const SizedBox(height: 4),
            SizedBox(
              width: 140,
              child: LinearProgressIndicator(
                value: limit == 0 ? 0 : (remaining as num) / (limit as num),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _saveAllProgress(BuildContext context) {
    final job = _saveJob;
    if (job == null) return const SizedBox.shrink();
    final status = job['status'] as String? ?? '';
    if (status != 'queued' && status != 'running' && status != 'paused_quota') {
      return const SizedBox.shrink();
    }
    final pagesDone = (job['pagesDone'] as num?)?.toInt() ?? 0;
    final estimatedPages = (job['estimatedPages'] as num?)?.toInt() ?? 0;
    final saved = (job['saved'] as num?)?.toInt() ?? 0;
    final skipped = (job['skipped'] as num?)?.toInt() ?? 0;
    final message = '${job['message'] ?? ''}';
    final progress = estimatedPages > 0
        ? (pagesDone / estimatedPages).clamp(0.0, 1.0)
        : null;

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Save all · $status',
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                ),
                if (_saveAllRunning)
                  TextButton(
                    onPressed: _cancelSaveAll,
                    child: const Text('Cancel'),
                  ),
              ],
            ),
            if (progress != null) ...[
              const SizedBox(height: 8),
              LinearProgressIndicator(value: progress),
            ],
            const SizedBox(height: 8),
            Text(
              'Pages $pagesDone'
              '${estimatedPages > 0 ? ' / ~$estimatedPages' : ''}'
              ' · saved $saved · skipped $skipped',
            ),
            if (message.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(message, style: Theme.of(context).textTheme.bodySmall),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final canNext = _nextStart != null && !_loading;
    final canPrev = _page > 1 && !_loading;

    return Padding(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Search jobs', style: Theme.of(context).textTheme.headlineSmall),
                    Text(
                      'Discover LinkedIn roles and save them for handoff.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                ),
              ),
              _quotaBanner(context),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                flex: 2,
                child: TextField(
                  controller: _keyword,
                  decoration: const InputDecoration(
                    labelText: 'Keywords',
                    hintText: 'e.g. platform engineer',
                    border: OutlineInputBorder(),
                  ),
                  onSubmitted: (_) => _runSearch(reset: true),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: TextField(
                  controller: _location,
                  decoration: const InputDecoration(
                    labelText: 'Location',
                    hintText: 'e.g. Bengaluru',
                    border: OutlineInputBorder(),
                  ),
                  onSubmitted: (_) => _runSearch(reset: true),
                ),
              ),
              const SizedBox(width: 12),
              FilledButton(
                onPressed: _loading ? null : () => _runSearch(reset: true),
                child: _loading && _items.isEmpty
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Text('Search'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              for (final role in _quickRoles)
                ActionChip(
                  label: Text(role),
                  onPressed: _loading
                      ? null
                      : () {
                          setState(() => _keyword.text = role);
                          _runSearch(reset: true);
                        },
                ),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              FilterChip(
                label: const Text('Most recent'),
                selected: _mostRecent,
                onSelected: (v) => setState(() => _mostRecent = v),
              ),
              FilterChip(
                label: const Text('Remote'),
                selected: _remote,
                onSelected: (v) => setState(() => _remote = v),
              ),
              FilterChip(
                label: const Text('Easy Apply'),
                selected: _easyApply,
                onSelected: (v) => setState(() => _easyApply = v),
              ),
              FilterChip(
                label: const Text('Past 24 hours'),
                selected: _datePosted == 'past_24_hours',
                onSelected: (_) => setState(() => _datePosted = 'past_24_hours'),
              ),
              FilterChip(
                label: const Text('Past week'),
                selected: _datePosted == 'past_week',
                onSelected: (_) => setState(() => _datePosted = 'past_week'),
              ),
              FilterChip(
                label: const Text('Past month'),
                selected: _datePosted == 'past_month',
                onSelected: (_) => setState(() => _datePosted = 'past_month'),
              ),
              FilterChip(
                label: const Text('Past 60 days'),
                selected: _datePosted == 'past_60_days',
                onSelected: (_) => setState(() => _datePosted = 'past_60_days'),
              ),
              const SizedBox(width: 8),
              FilledButton.tonalIcon(
                onPressed: _saveAllRunning || _saving || _keyword.text.trim().length < 2
                    ? null
                    : _saveAll,
                icon: _saveAllRunning || _saving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.playlist_add_check),
                label: Text(_saveAllRunning ? 'Saving…' : 'Save all'),
              ),
            ],
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          ],
          const SizedBox(height: 12),
          _saveAllProgress(context),
          if (_items.isNotEmpty || _loading)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      _items.isEmpty
                          ? 'Searching…'
                          : '${_items.length} jobs on page $_page'
                              '${_nextStart != null ? ' of ~$_totalPages+' : ''}',
                    ),
                  ),
                  TextButton(
                    onPressed: canPrev ? _goPrev : null,
                    child: const Text('Prev'),
                  ),
                  Text('Page $_page'),
                  TextButton(
                    onPressed: canNext ? _goNext : null,
                    child: const Text('Next'),
                  ),
                ],
              ),
            ),
          Expanded(
            child: _items.isEmpty && !_loading
                ? const Center(child: Text('Enter keywords and search'))
                : _loading && _items.isEmpty
                    ? const Center(child: CircularProgressIndicator())
                    : ListView.separated(
                        itemCount: _items.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 10),
                        itemBuilder: (context, index) {
                          final job = _items[index];
                          final saved = job['alreadySaved'] == true;
                          final id = jobIdOf(job);
                          return JobCard(
                            job: job,
                            onTap: id.isEmpty
                                ? null
                                : () => context.go('${AppRoutes.job}/$id'),
                            trailing: saved
                                ? const Chip(label: Text('Saved'))
                                : IconButton(
                                    tooltip: 'Save',
                                    onPressed: _saving || _saveAllRunning
                                        ? null
                                        : () => _save(job),
                                    icon: const Icon(Icons.bookmark_add_outlined),
                                  ),
                          );
                        },
                      ),
          ),
          if (_items.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: canPrev ? _goPrev : null,
                    child: const Text('Prev'),
                  ),
                  Text('Page $_page of ~$_totalPages'),
                  TextButton(
                    onPressed: canNext ? _goNext : null,
                    child: const Text('Next'),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
