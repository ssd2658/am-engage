import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../../core/config/portal_config.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/router/app_router.dart';
import '../../../library/data/library_repository.dart';

class ApplicationsPage extends StatefulWidget {
  const ApplicationsPage({super.key});

  @override
  State<ApplicationsPage> createState() => _ApplicationsPageState();
}

class _ApplicationsPageState extends State<ApplicationsPage> {
  late final LibraryRepository _repo;
  Map<String, dynamic>? _profile;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _repo = LibraryRepository(ApiClient(PortalConfig.fromEnvironment()));
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final profile = await _repo.profileConfig();
      if (!mounted) return;
      setState(() {
        _profile = profile;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final resume = '${_profile?['resume_text'] ?? ''}';
    final chars = resume.length;

    return Padding(
      padding: const EdgeInsets.all(24),
      child: ListView(
        children: [
          Text('Applications', style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          Text(
            'Score a job from its detail page, approve Easy Apply handoff, '
            'then mark manual apply done after you submit on LinkedIn.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 24),
          if (_loading) const LinearProgressIndicator(),
          if (_error != null)
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Profile resume', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Text(
                    chars > 0
                        ? 'Loaded · $chars characters'
                        : 'No resume_text on /profile-config yet. '
                            'Scoring will fail until a resume is set.',
                  ),
                  if (chars > 0) ...[
                    const SizedBox(height: 12),
                    Text(
                      resume.length > 400 ? '${resume.substring(0, 400)}…' : resume,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Handoff flow', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  const Text('1. Search and open a job'),
                  const Text('2. Score fit against your resume'),
                  const Text('3. Approve → opens Easy Apply handoff'),
                  const Text('4. Apply on LinkedIn, then Mark apply done'),
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    onPressed: () => context.go(AppRoutes.search),
                    icon: const Icon(Icons.search),
                    label: const Text('Search jobs'),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: _loading ? null : _load,
              icon: const Icon(Icons.refresh),
              label: const Text('Refresh profile'),
            ),
          ),
        ],
      ),
    );
  }
}
