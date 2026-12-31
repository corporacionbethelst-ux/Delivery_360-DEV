"""Fixed public telemetry vocabulary; no application initialization or IO."""

ENDPOINTS = ("heartbeat", "profile", "owned_orders")
OUTCOMES = ("success", "redirect", "client_error", "server_error", "interrupted")
BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.5, 5.0, 10.0)
