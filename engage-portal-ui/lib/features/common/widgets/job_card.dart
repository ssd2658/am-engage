import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

Future<void> openExternal(String? url) async {
  if (url == null || url.trim().isEmpty) return;
  final uri = Uri.tryParse(url.trim());
  if (uri == null) return;
  await launchUrl(
    uri,
    mode: LaunchMode.externalApplication,
    webOnlyWindowName: '_blank',
  );
}

String jobIdOf(Map<String, dynamic> job) {
  final id = job['id'] ?? job['jobId'];
  return '${id ?? ''}';
}

String? applyUrlOf(Map<String, dynamic> job) {
  for (final key in ['apply_url', 'linkedin_url', 'url']) {
    final v = job[key];
    if (v is String && v.trim().isNotEmpty) return v.trim();
  }
  return null;
}

double? parseRelativeAgeDays(String text) {
  final raw = text.trim();
  if (raw.isEmpty) return null;
  final lower = raw.toLowerCase();
  if (lower == 'just now' || lower == 'today' || lower == 'now' || lower == 'moments ago') {
    return 0;
  }
  final match = RegExp(
    r'(\d+)\s*(minute|minutes|hour|hours|day|days|week|weeks|month|months)\s*ago',
    caseSensitive: false,
  ).firstMatch(raw);
  if (match == null) return null;
  final n = int.parse(match.group(1)!);
  final unit = match.group(2)!.toLowerCase();
  if (unit.startsWith('minute')) return n / (60 * 24);
  if (unit.startsWith('hour')) return n / 24;
  if (unit.startsWith('day')) return n.toDouble();
  if (unit.startsWith('week')) return (n * 7).toDouble();
  if (unit.startsWith('month')) return (n * 30).toDouble();
  return null;
}

double? jobAgeDays(Map<String, dynamic> job) {
  final relative = '${job['posted_relative'] ?? job['postedRelative'] ?? ''}'.trim();
  final fromRel = parseRelativeAgeDays(relative);
  if (fromRel != null) return fromRel;
  final published = '${job['published_at'] ?? job['publishedAt'] ?? ''}'.trim();
  if (published.isEmpty) return null;
  final dt = DateTime.tryParse(published);
  if (dt == null) return null;
  return DateTime.now().toUtc().difference(dt.toUtc()).inSeconds / 86400.0;
}

String postedLabelOf(Map<String, dynamic> job) {
  final relative = '${job['posted_relative'] ?? job['postedRelative'] ?? ''}'.trim();
  if (relative.isNotEmpty) return relative;
  return '${job['published_at'] ?? job['publishedAt'] ?? ''}'.trim();
}

class JobCard extends StatelessWidget {
  const JobCard({
    super.key,
    required this.job,
    this.onTap,
    this.trailing,
    this.showDescription = true,
  });

  final Map<String, dynamic> job;
  final VoidCallback? onTap;
  final Widget? trailing;
  final bool showDescription;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final title = '${job['title'] ?? 'Untitled'}';
    final company = '${job['company'] ?? ''}';
    final location = '${job['location'] ?? ''}';
    final remote = job['remote'] == true;
    final easyApply = job['easy_apply'] == true || job['easyApply'] == true;
    final desc = '${job['description'] ?? ''}'.trim();
    final published = postedLabelOf(job);

    return Card(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              CircleAvatar(
                radius: 28,
                child: Text(
                  company.isNotEmpty ? company[0].toUpperCase() : 'J',
                  style: theme.textTheme.titleMedium,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: theme.textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      [
                        if (company.isNotEmpty) company,
                        if (location.isNotEmpty) location,
                        if (published.isNotEmpty) published,
                      ].join(' · '),
                      style: theme.textTheme.bodySmall,
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: [
                        if (remote)
                          Chip(
                            label: const Text('Remote', style: TextStyle(fontSize: 11)),
                            visualDensity: VisualDensity.compact,
                            padding: EdgeInsets.zero,
                          ),
                        if (easyApply)
                          Chip(
                            label: const Text('Easy Apply', style: TextStyle(fontSize: 11)),
                            visualDensity: VisualDensity.compact,
                            padding: EdgeInsets.zero,
                          ),
                      ],
                    ),
                    if (showDescription && desc.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text(
                        desc,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ],
                ),
              ),
              if (trailing != null) ...[
                const SizedBox(width: 8),
                trailing!,
              ],
            ],
          ),
        ),
      ),
    );
  }
}
