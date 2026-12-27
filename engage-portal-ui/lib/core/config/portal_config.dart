/// Runtime config for the engage operator portal.
class PortalConfig {
  const PortalConfig({
    required this.apiBase,
    this.rootPath = '',
    this.accessToken = '',
  });

  final String apiBase;
  final String rootPath;
  final String accessToken;

  factory PortalConfig.fromEnvironment() {
    const api = String.fromEnvironment(
      'API_BASE',
      defaultValue: 'http://localhost:4012',
    );
    const root = String.fromEnvironment('ROOT_PATH', defaultValue: '');
    const token = String.fromEnvironment('ACCESS_TOKEN', defaultValue: '');
    if (api.isNotEmpty) {
      return PortalConfig(
        apiBase: api.replaceAll(RegExp(r'/$'), ''),
        rootPath: root,
        accessToken: token,
      );
    }
    var prefix = root.replaceAll(RegExp(r'/$'), '');
    if (prefix.isEmpty) {
      final path = Uri.base.path;
      final m = RegExp(r'^(/[^/]+)(/ui(?:/|$))').firstMatch(path);
      if (m != null) {
        prefix = m.group(1)!;
      }
    }
    return PortalConfig(
      apiBase: prefix.isEmpty ? 'http://localhost:4012' : prefix,
      rootPath: prefix,
      accessToken: token,
    );
  }
}
