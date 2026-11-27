import os, json, uuid
from urllib.parse import urlsplit

def get_secret(secret_name: str):
    """Read a credential from the environment (e.g. get_secret('django_secret') reads $DJANGO_SECRET)."""
    env_name = secret_name.upper()
    value = os.environ.get(env_name)
    if value is None:
        raise EnvironmentError(f"Missing required environment variable '{env_name}'.")
    return value


def split_public_url(public_url: str | None):
    """Split PUBLIC_URL into (origin, hostname, root_path).

    PUBLIC_URL is the URL users reach the app at, e.g. https://example.com/ft-wheel.
    Its path is the root path the app is served under, behind a reverse proxy
    that forwards the full path unchanged.
    `origin` is scheme://host[:port] (CSRF_TRUSTED_ORIGINS), `hostname` has no
    port (ALLOWED_HOSTS). `root_path` is '' or '/prefix' (no trailing slash) and
    must be prepended to every URL the app generates or matches (urlpatterns,
    redirects, STATIC_URL, ...).
    """
    if not public_url:
        raise EnvironmentError("Missing required environment variable 'PUBLIC_URL'.")
    parts = urlsplit(public_url.strip())
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise EnvironmentError(f"PUBLIC_URL must be http(s)://host[:port][/path], got '{public_url}'.")
    path = parts.path.strip('/')
    root_path = f"/{path}" if path else ''
    return f"{parts.scheme}://{parts.netloc}", parts.hostname, root_path


def load_wheels(wheel_configs_dir: str):
    """Load wheel configurations and return format: {slug: {title, sectors, url}}

    Fields in sectors:
    - label <string> - identifier/name of the sector
    - color <string> (default: #FFFFFF) - sector color
    - number <int> (default: 1) - how many times this sector appears (jackpots format only)
    - message <string> (default: "You won... something?") - message to show when landed on this sector  
    - function <string> (default: builtins.default) - function to call when landed on this sector
    - args <dict> (default: {}) - arguments to pass to the function

    This will be used as the single WHEEL_CONFIGS source."""
    wheels = {}
    if not os.path.isdir(wheel_configs_dir):
        return wheels
    for fname in os.listdir(wheel_configs_dir):
        if not fname.startswith('jackpots_') or not fname.endswith('.json'):
            continue
        path = os.path.join(wheel_configs_dir, fname)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            continue
        slug_raw = data.get('url') or data.get('slug') or fname[len('jackpots_'):-5]
        slug_norm = slug_raw.lower().replace(' ', '_')
        title = data.get('title') or slug_norm.capitalize()
        ticket_only = bool(data.get('ticket_only', False))
        # Wheel visibility by user kind. None => visible to everyone.
        stud_kind = data.get('stud_kind')
        if stud_kind not in ('student', 'pisciner'):
            stud_kind = None

        # Support both jackpots and sequence formats
        if 'sequence' in data and isinstance(data['sequence'], list):
            # Direct sequence format
            sectors = data['sequence']
        else:
            # Legacy jackpots format
            jackpots = data.get('jackpots', {})
            sectors = [
                {
                    "label": k,
                    "color": v.get("color") or "#FFFFFF",
                    "message": v.get("message") or "You won... something?",
                    "function": v.get("function") or "builtins.default",
                    "args": v.get("args") or {},
                }
                for k, v in jackpots.items()
                for _ in range(v.get('number', 1))
            ]

        wheels[slug_norm] = {
            'title': title,
            'sectors': sectors,
            'url': slug_norm,
            'ticket_only': ticket_only,
            'stud_kind': stud_kind,
        }
    return wheels


def build_wheel_versions(wheel_configs: dict):
    """Generate a unique ID per wheel configuration."""
    rebuild_time = uuid.uuid4().hex[:12]
    versions = {}
    for slug in wheel_configs.keys():
        versions[slug] = f"{slug}_{rebuild_time}"
    return versions
