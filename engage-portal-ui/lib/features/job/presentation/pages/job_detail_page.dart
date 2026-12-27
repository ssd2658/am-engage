import 'package:flutter/material.dart';

import '../../../../core/config/portal_config.dart';
import '../../../../core/network/api_client.dart';
import '../../../common/widgets/job_card.dart';
import '../../../library/data/library_repository.dart';
import '../../../search/data/search_repository.dart';

class JobDetailPage extends StatefulWidget {
  const JobDetailPage({super.key, required this.jobId});

  final String jobId;

  @override
  State<JobDetailPage> createState() => _JobDetailPageState();
}

class _JobDetailPageState extends State<JobDetailPage> {
  late final SearchRepository _searchRepo;
  late final LibraryRepository _libraryRepo;
  Map<String, dynamic>? _job;
  Map<String, dynamic>? _application;
  String? _error;
  bool _loading = true;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    final client = ApiClient(PortalConfig.fromEnvironment());
    _searchRepo = SearchRepository(client);
    _libraryRepo = LibraryRepository(client);
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      Map<String, dynamic>? job;
      // Prefer saved library (Mongo) — avoids LinkedIn auth-wall 429 on detail
      try {
        final saved = await _libraryRepo.get(widget.jobId);
        if (saved.isNotEmpty) {
          job = Map<String, dynamic>.from(saved);
          job['id'] = job['id'] ?? job['jobId'] ?? widget.jobId;
          job['alreadySaved'] = true;
        }
      } catch (_) {}
      job ??= await _searchRepo.getJob(widget.jobId);
      Map<String, dynamic>? app;
      try {
        app = await _libraryRepo.applicationByJob(widget.jobId);
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _job = job;
        _application = app;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      final msg = e.toString();
      final friendly = msg.contains('429') || msg.toLowerCase().contains('auth wall')
          ? 'LinkedIn is rate-limiting guest job details right now. '
              'Open from Saved jobs if you already saved it, or retry in a few minutes.'
          : msg;
      setState(() {
        _error = friendly;
        _loading = false;
      });
    }
  }

  Future<void> _save() async {
    final job = _job;
    if (job == null) return;
    setState(() => _busy = true);
    try {
      await _libraryRepo.save(widget.jobId, job: job);
      if (!mounted) return;
      setState(() {
        job['alreadySaved'] = true;
        _busy = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Saved to library')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> _score() async {
    setState(() => _busy = true);
    try {
      final app = await _libraryRepo.score(widget.jobId);
      if (!mounted) return;
      setState(() {
        _application = app;
        _busy = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Scored · fit ${app['fit_score'] ?? '—'}')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> _approve() async {
    final appId = '${_application?['id'] ?? ''}';
    if (appId.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Score the job first')),
      );
      return;
    }
    setState(() => _busy = true);
    try {
      final app = await _libraryRepo.approve(appId);
      if (!mounted) return;
      setState(() {
        _application = app;
        _busy = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Approved for Easy Apply handoff')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> _markDone() async {
    final appId = '${_application?['id'] ?? ''}';
    if (appId.isEmpty) return;
    setState(() => _busy = true);
    try {
      final app = await _libraryRepo.markManualDone(appId);
      if (!mounted) return;
      setState(() {
        _application = app;
        _busy = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Marked manual apply done')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            const SizedBox(height: 12),
            FilledButton(onPressed: _load, child: const Text('Retry')),
          ],
        ),
      );
    }

    final job = _job!;
    final title = '${job['title'] ?? 'Job'}';
    final company = '${job['company'] ?? ''}';
    final location = '${job['location'] ?? ''}';
    final desc = '${job['description'] ?? ''}'.trim();
    final applyUrl = applyUrlOf(job);
    final remote = job['remote'] == true;
    final easyApply = job['easy_apply'] == true || job['easyApply'] == true;
    final app = _application;
    final status = '${app?['status'] ?? ''}';
    final fit = app?['fit_score'];

    return Padding(
      padding: const EdgeInsets.all(24),
      child: ListView(
        children: [
          Text(title, style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          Text(
            [
              if (company.isNotEmpty) company,
              if (location.isNotEmpty) location,
              if (remote) 'Remote',
              if (easyApply) 'Easy Apply',
            ].join(' · '),
            style: Theme.of(context).textTheme.bodyLarge,
          ),
          if (app != null) ...[
            const SizedBox(height: 8),
            Text(
              'Application: $status'
              '${fit != null ? ' · fit $fit' : ''}',
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    color: Theme.of(context).colorScheme.primary,
                  ),
            ),
          ],
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (applyUrl != null)
                FilledButton.icon(
                  onPressed: _busy ? null : () => openExternal(applyUrl),
                  icon: const Icon(Icons.open_in_new),
                  label: const Text('Open Easy Apply'),
                ),
              OutlinedButton.icon(
                onPressed: _busy ? null : _save,
                icon: const Icon(Icons.bookmark_add_outlined),
                label: const Text('Save'),
              ),
              OutlinedButton.icon(
                onPressed: _busy ? null : _score,
                icon: const Icon(Icons.analytics_outlined),
                label: const Text('Score'),
              ),
              OutlinedButton.icon(
                onPressed: _busy ? null : _approve,
                icon: const Icon(Icons.handshake_outlined),
                label: const Text('Approve handoff'),
              ),
              if (status == 'needs_manual')
                OutlinedButton.icon(
                  onPressed: _busy ? null : _markDone,
                  icon: const Icon(Icons.check_circle_outline),
                  label: const Text('Mark apply done'),
                ),
            ],
          ),
          const SizedBox(height: 24),
          Text('Description', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          SelectableText(desc.isEmpty ? '—' : desc),
        ],
      ),
    );
  }
}
