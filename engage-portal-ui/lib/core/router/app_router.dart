import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../features/applications/presentation/pages/applications_page.dart';
import '../../features/job/presentation/pages/job_detail_page.dart';
import '../../features/library/presentation/pages/library_page.dart';
import '../../features/search/presentation/pages/search_page.dart';
import '../../features/shell/presentation/pages/operator_shell.dart';

class AppRoutes {
  static const library = '/';
  static const search = '/search';
  static const job = '/job';
  static const applications = '/applications';
}

GoRouter createRouter() {
  return GoRouter(
    initialLocation: AppRoutes.library,
    routes: [
      ShellRoute(
        builder: (context, state, child) => OperatorShell(child: child),
        routes: [
          GoRoute(
            path: AppRoutes.library,
            builder: (_, state) => LibraryPage(key: ValueKey('lib-${state.uri}')),
          ),
          GoRoute(
            path: AppRoutes.search,
            builder: (_, __) => const SearchPage(),
          ),
          GoRoute(
            path: '${AppRoutes.job}/:jobId',
            builder: (context, state) => JobDetailPage(
              jobId: state.pathParameters['jobId']!,
            ),
          ),
          GoRoute(
            path: AppRoutes.applications,
            builder: (_, __) => const ApplicationsPage(),
          ),
        ],
      ),
    ],
  );
}
