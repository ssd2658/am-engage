import 'package:am_design_system/am_design_system.dart';
import 'package:flutter/material.dart';

import 'core/router/app_router.dart';

class EngagePortalApp extends StatelessWidget {
  const EngagePortalApp({super.key});

  @override
  Widget build(BuildContext context) {
    final router = createRouter();
    return MaterialApp.router(
      title: 'AM Engage Portal',
      theme: AppTheme.lightTheme,
      darkTheme: AppTheme.darkTheme,
      themeMode: ThemeMode.system,
      routerConfig: router,
    );
  }
}
