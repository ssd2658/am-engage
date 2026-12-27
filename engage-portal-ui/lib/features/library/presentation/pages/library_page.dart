import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../../core/config/portal_config.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/router/app_router.dart';
import '../../../../core/utils/download_web.dart';
import '../../../common/widgets/job_card.dart';
import '../../data/library_repository.dart';

const _kLibraryTableMinWidth = 1800.0;

enum _LibraryColumn {
  company,
  title,
  location,
  description,
  experience,
  jobType,
  remote,
  easyApply,
  published,
  apply,
  saved,
}

class LibraryPage extends StatefulWidget {
  const LibraryPage({super.key});

  @override
  State<LibraryPage> createState() => _LibraryPageState();
}

class _LibraryPageState extends State<LibraryPage> {
  late final LibraryRepository _repo;
  final _hScroll = ScrollController();
  final _vScroll = ScrollController();

  List<Map<String, dynamic>> _items = [];
  String? _error;
  bool _loading = true;
  bool _exporting = false;
  Map<String, dynamic>? _quota;

  /// past_24_hours | past_week | past_month | past_60_days | all
  String _dateFilter = 'past_month';
  _LibraryColumn _sortColumn = _LibraryColumn.published;
  bool _sortAscending = false;

  @override
  void initState() {
    super.initState();
    _repo = LibraryRepository(ApiClient(PortalConfig.fromEnvironment()));
    _load();
  }

  @override
  void dispose() {
    _hScroll.dispose();
    _vScroll.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await _repo.list();
      final quota = await _repo.quota();
      if (!mounted) return;
      setState(() {
        _items = items;
        _quota = quota;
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

  Future<void> _delete(Map<String, dynamic> job) async {
    final id = jobIdOf(job);
    if (id.isEmpty) return;
    try {
      await _repo.delete(id);
      if (!mounted) return;
      setState(() => _items.removeWhere((j) => jobIdOf(_jobPayload(j)) == id));
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Removed from library')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> _export(String format) async {
    setState(() => _exporting = true);
    try {
      final content = await _repo.export(format);
      if (format == 'csv') {
        downloadTextFile(content, 'engage-library.csv', mime: 'text/csv');
      } else {
        downloadTextFile(content, 'engage-library.json', mime: 'application/json');
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Exported ${format.toUpperCase()} (${_items.length} jobs)')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  Map<String, dynamic> _jobPayload(Map<String, dynamic> row) {
    final nested = row['job'];
    if (nested is Map) {
      final merged = Map<String, dynamic>.from(nested);
      merged['jobId'] = row['jobId'] ?? merged['id'];
      merged['id'] = merged['id'] ?? row['jobId'];
      if (row['tags'] != null) merged['tags'] = row['tags'];
      if (row['notes'] != null) merged['notes'] = row['notes'];
      if (row['savedAt'] != null) merged['savedAt'] = row['savedAt'];
      if (row['company_logo'] != null) merged['company_logo'] = row['company_logo'];
      return merged;
    }
    return Map<String, dynamic>.from(row);
  }

  String _str(Map<String, dynamic> j, String key) => '${j[key] ?? ''}'.trim();

  String _companyLogoOf(Map<String, dynamic> j) {
    final v = j['company_logo'] ?? j['companyLogo'];
    return v is String ? v.trim() : '';
  }

  String _truncate(String s, int max) {
    if (s.length <= max) return s;
    return '${s.substring(0, max - 1)}…';
  }

  String _yesNo(dynamic v) => v == true ? 'Yes' : 'No';

  String _applyUrl(Map<String, dynamic> j) => applyUrlOf(j) ?? '';

  String _publishedLabel(Map<String, dynamic> j) {
    final label = postedLabelOf(j);
    return label.isEmpty ? '—' : label;
  }

  double? _maxAgeForFilter() {
    switch (_dateFilter) {
      case 'past_24_hours':
        return 1;
      case 'past_week':
        return 7;
      case 'past_month':
        return 30;
      case 'past_60_days':
        return 60;
      default:
        return null;
    }
  }

  void _sortByColumn(_LibraryColumn column, bool ascending) {
    setState(() {
      _sortColumn = column;
      _sortAscending = ascending;
    });
  }

  List<Map<String, dynamic>> get _visibleRows {
    final maxAge = _maxAgeForFilter();
    var rows = _items.map(_jobPayload).toList();
    if (maxAge != null) {
      rows = rows.where((job) {
        final age = jobAgeDays(job);
        // Keep unknown ages when filtering so we don't hide incomplete saves.
        if (age == null) return true;
        return age <= maxAge;
      }).toList();
    }

    int cmpString(dynamic a, dynamic b) =>
        '${a ?? ''}'.toLowerCase().compareTo('${b ?? ''}'.toLowerCase());

    rows.sort((a, b) {
      int result;
      switch (_sortColumn) {
        case _LibraryColumn.company:
          result = cmpString(a['company'], b['company']);
          break;
        case _LibraryColumn.title:
          result = cmpString(a['title'], b['title']);
          break;
        case _LibraryColumn.location:
          result = cmpString(a['location'], b['location']);
          break;
        case _LibraryColumn.description:
          result = cmpString(a['description'], b['description']);
          break;
        case _LibraryColumn.experience:
          result = cmpString(a['experience_level'], b['experience_level']);
          break;
        case _LibraryColumn.jobType:
          result = cmpString(a['job_type'], b['job_type']);
          break;
        case _LibraryColumn.remote:
          result = (a['remote'] == true ? 1 : 0).compareTo(b['remote'] == true ? 1 : 0);
          break;
        case _LibraryColumn.easyApply:
          final ae = a['easy_apply'] == true || a['easyApply'] == true;
          final be = b['easy_apply'] == true || b['easyApply'] == true;
          result = (ae ? 1 : 0).compareTo(be ? 1 : 0);
          break;
        case _LibraryColumn.published:
          final aa = jobAgeDays(a);
          final ba = jobAgeDays(b);
          if (aa != null || ba != null) {
            // Ascending = oldest first (larger age first), matching ISO date order.
            result = (ba ?? -1e9).compareTo(aa ?? -1e9);
          } else {
            result = cmpString(a['published_at'], b['published_at']);
          }
          break;
        case _LibraryColumn.apply:
          result = cmpString(_applyUrl(a), _applyUrl(b));
          break;
        case _LibraryColumn.saved:
          result = cmpString(a['savedAt'], b['savedAt']);
          break;
      }
      return _sortAscending ? result : -result;
    });
    return rows;
  }

  Widget _companyCell(Map<String, dynamic> job) {
    final company = _str(job, 'company');
    final logo = _companyLogoOf(job);
    final letter = company.isNotEmpty ? company[0].toUpperCase() : '?';
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        CircleAvatar(
          radius: 14,
          backgroundImage: logo.isNotEmpty ? NetworkImage(logo) : null,
          onBackgroundImageError: logo.isNotEmpty ? (_, __) {} : null,
          child: logo.isEmpty ? Text(letter, style: const TextStyle(fontSize: 12)) : null,
        ),
        const SizedBox(width: 8),
        Flexible(
          child: Text(
            company.isEmpty ? '—' : company,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final rows = _visibleRows;

    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Saved jobs',
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
              ),
              IconButton(
                tooltip: 'Refresh',
                onPressed: _loading ? null : _load,
                icon: const Icon(Icons.refresh),
              ),
              if (_items.isNotEmpty) ...[
                OutlinedButton(
                  onPressed: _exporting ? null : () => _export('csv'),
                  child: const Text('Export CSV'),
                ),
                const SizedBox(width: 8),
                OutlinedButton(
                  onPressed: _exporting ? null : () => _export('json'),
                  child: const Text('Export JSON'),
                ),
              ],
            ],
          ),
          if (_quota != null) ...[
            const SizedBox(height: 8),
            Text(
              'Quota: ${_quota!['remaining']}/${_quota!['limit']}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
          if (_items.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                FilterChip(
                  label: const Text('Past 24 hours'),
                  selected: _dateFilter == 'past_24_hours',
                  onSelected: (_) => setState(() => _dateFilter = 'past_24_hours'),
                ),
                FilterChip(
                  label: const Text('Past week'),
                  selected: _dateFilter == 'past_week',
                  onSelected: (_) => setState(() => _dateFilter = 'past_week'),
                ),
                FilterChip(
                  label: const Text('Past month'),
                  selected: _dateFilter == 'past_month',
                  onSelected: (_) => setState(() => _dateFilter = 'past_month'),
                ),
                FilterChip(
                  label: const Text('Past 60 days'),
                  selected: _dateFilter == 'past_60_days',
                  onSelected: (_) => setState(() => _dateFilter = 'past_60_days'),
                ),
                FilterChip(
                  label: const Text('All'),
                  selected: _dateFilter == 'all',
                  onSelected: (_) => setState(() => _dateFilter = 'all'),
                ),
              ],
            ),
          ],
          const SizedBox(height: 12),
          if (_loading) const LinearProgressIndicator(),
          if (_error != null)
            MaterialBanner(
              content: Text(_error!),
              backgroundColor: Colors.red.shade50,
              actions: [TextButton(onPressed: _load, child: const Text('Retry'))],
            ),
          if (!_loading && _items.isEmpty)
            Expanded(
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.bookmark_outline, size: 64, color: Colors.grey.shade600),
                    const SizedBox(height: 16),
                    const Text('No saved jobs yet. Search and Save to fill this list.'),
                    const SizedBox(height: 24),
                    FilledButton.icon(
                      onPressed: () => context.go(AppRoutes.search),
                      icon: const Icon(Icons.search),
                      label: const Text('Search jobs'),
                    ),
                  ],
                ),
              ),
            ),
          if (!_loading && _items.isNotEmpty && rows.isEmpty)
            Expanded(
              child: Center(
                child: Text(
                  'No saved jobs match this date filter.',
                  style: Theme.of(context).textTheme.bodyLarge,
                ),
              ),
            ),
          if (_items.isNotEmpty && rows.isNotEmpty)
            Expanded(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final tableWidth = math.max(constraints.maxWidth, _kLibraryTableMinWidth);
                  return Scrollbar(
                    controller: _hScroll,
                    thumbVisibility: true,
                    notificationPredicate: (n) => n.metrics.axis == Axis.horizontal,
                    child: SingleChildScrollView(
                      controller: _hScroll,
                      scrollDirection: Axis.horizontal,
                      child: SizedBox(
                        width: tableWidth,
                        child: Scrollbar(
                          controller: _vScroll,
                          thumbVisibility: true,
                          child: SingleChildScrollView(
                            controller: _vScroll,
                            child: DataTable(
                              showCheckboxColumn: false,
                              columnSpacing: 16,
                              horizontalMargin: 12,
                              headingRowColor: WidgetStatePropertyAll(
                                Theme.of(context).colorScheme.surfaceContainerHighest,
                              ),
                              sortColumnIndex: _LibraryColumn.values.indexOf(_sortColumn),
                              sortAscending: _sortAscending,
                              columns: [
                                DataColumn(
                                  label: const Text('Company'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.company, asc),
                                ),
                                DataColumn(
                                  label: const Text('Title'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.title, asc),
                                ),
                                DataColumn(
                                  label: const Text('Location'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.location, asc),
                                ),
                                DataColumn(
                                  label: const Text('Description'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.description, asc),
                                ),
                                DataColumn(
                                  label: const Text('Experience'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.experience, asc),
                                ),
                                DataColumn(
                                  label: const Text('Job type'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.jobType, asc),
                                ),
                                DataColumn(
                                  label: const Text('Remote'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.remote, asc),
                                ),
                                DataColumn(
                                  label: const Text('Easy Apply'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.easyApply, asc),
                                ),
                                DataColumn(
                                  label: const Text('Published'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.published, asc),
                                ),
                                DataColumn(
                                  label: const Text('Apply'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.apply, asc),
                                ),
                                DataColumn(
                                  label: const Text('Saved'),
                                  onSort: (_, asc) =>
                                      _sortByColumn(_LibraryColumn.saved, asc),
                                ),
                                const DataColumn(label: Text('Actions')),
                              ],
                              rows: [
                                for (final job in rows)
                                  DataRow(
                                    cells: [
                                      DataCell(
                                        SizedBox(width: 180, child: _companyCell(job)),
                                        onTap: () {
                                          final id = jobIdOf(job);
                                          if (id.isNotEmpty) {
                                            context.go('${AppRoutes.job}/$id');
                                          }
                                        },
                                      ),
                                      DataCell(
                                        SizedBox(
                                          width: 200,
                                          child: Text(
                                            _str(job, 'title').isEmpty
                                                ? 'Untitled'
                                                : _str(job, 'title'),
                                            overflow: TextOverflow.ellipsis,
                                            maxLines: 2,
                                          ),
                                        ),
                                        onTap: () {
                                          final id = jobIdOf(job);
                                          if (id.isNotEmpty) {
                                            context.go('${AppRoutes.job}/$id');
                                          }
                                        },
                                      ),
                                      DataCell(
                                        SizedBox(
                                          width: 140,
                                          child: Text(
                                            _str(job, 'location').isEmpty
                                                ? '—'
                                                : _str(job, 'location'),
                                            overflow: TextOverflow.ellipsis,
                                            maxLines: 2,
                                          ),
                                        ),
                                      ),
                                      DataCell(
                                        SizedBox(
                                          width: 220,
                                          child: Tooltip(
                                            message: _str(job, 'description').isEmpty
                                                ? ''
                                                : _str(job, 'description'),
                                            child: Text(
                                              _str(job, 'description').isEmpty
                                                  ? '—'
                                                  : _truncate(_str(job, 'description'), 120),
                                              overflow: TextOverflow.ellipsis,
                                              maxLines: 2,
                                            ),
                                          ),
                                        ),
                                      ),
                                      DataCell(Text(
                                        _str(job, 'experience_level').isEmpty
                                            ? '—'
                                            : _str(job, 'experience_level'),
                                      )),
                                      DataCell(Text(
                                        _str(job, 'job_type').isEmpty
                                            ? '—'
                                            : _str(job, 'job_type'),
                                      )),
                                      DataCell(Text(_yesNo(job['remote']))),
                                      DataCell(Text(_yesNo(
                                        job['easy_apply'] == true || job['easyApply'] == true,
                                      ))),
                                      DataCell(Text(_publishedLabel(job))),
                                      DataCell(
                                        _applyUrl(job).isEmpty
                                            ? const Text('—')
                                            : TextButton(
                                                onPressed: () => openExternal(_applyUrl(job)),
                                                child: const Text('Open'),
                                              ),
                                      ),
                                      DataCell(Text(
                                        _str(job, 'savedAt').isEmpty
                                            ? '—'
                                            : _truncate(_str(job, 'savedAt'), 19),
                                      )),
                                      DataCell(
                                        Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            IconButton(
                                              tooltip: 'Open',
                                              onPressed: () {
                                                final id = jobIdOf(job);
                                                if (id.isNotEmpty) {
                                                  context.go('${AppRoutes.job}/$id');
                                                }
                                              },
                                              icon: const Icon(Icons.open_in_new, size: 18),
                                            ),
                                            IconButton(
                                              tooltip: 'Delete',
                                              onPressed: () => _delete(job),
                                              icon: const Icon(Icons.delete_outline, size: 18),
                                            ),
                                          ],
                                        ),
                                      ),
                                    ],
                                  ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
          if (_items.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                rows.length == _items.length
                    ? '${_items.length} saved job${_items.length == 1 ? '' : 's'}'
                    : '${rows.length} of ${_items.length} saved jobs',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
        ],
      ),
    );
  }
}
