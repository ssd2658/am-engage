import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../../core/router/app_router.dart';

class OperatorShell extends StatelessWidget {
  const OperatorShell({super.key, required this.child});

  final Widget child;

  static const _nav = <(String route, String title, IconData icon)>[
    (AppRoutes.library, 'Saved jobs', Icons.bookmark_outline),
    (AppRoutes.search, 'Search jobs', Icons.search),
    (AppRoutes.applications, 'Applications', Icons.assignment_outlined),
  ];

  static int _selectedIndex(String location) {
    if (location.startsWith(AppRoutes.applications)) return 2;
    if (location.startsWith(AppRoutes.search) ||
        location.startsWith('${AppRoutes.job}/')) {
      if (location.startsWith(AppRoutes.search)) return 1;
      return 0;
    }
    return 0;
  }

  @override
  Widget build(BuildContext context) {
    final location = GoRouterState.of(context).uri.path;
    final selected = _selectedIndex(location);

    return Scaffold(
      body: Row(
        children: [
          NavigationRail(
            selectedIndex: selected,
            onDestinationSelected: (i) {
              context.go(_nav[i].$1);
            },
            labelType: NavigationRailLabelType.all,
            destinations: [
              for (final d in _nav)
                NavigationRailDestination(icon: Icon(d.$3), label: Text(d.$2)),
            ],
          ),
          const VerticalDivider(width: 1),
          Expanded(child: child),
        ],
      ),
    );
  }
}
