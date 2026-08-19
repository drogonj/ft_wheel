from random import random
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseForbidden, HttpResponse
from django.utils import timezone
from django.conf import settings
from django.views.decorators.http import require_GET, require_POST
from django.db import transaction
from django.db.models import Count
from datetime import timedelta
import secrets, logging, json, os, ast

from users.models import Account

from .models import History
from administration.models import SiteSettings
from ft_wheel.utils import load_wheels, build_wheel_versions
from api.jackpots_handler import handle_jackpots

logger = logging.getLogger('backend')

@login_required
@require_http_methods(["GET"])
def wheel_view(request):
    # Slug from url
    slug = request.GET.get('wheel') or request.GET.get('mode')
    wheels_store = getattr(settings, 'WHEEL_CONFIGS', {})

    def _allowed(cfg_slug):
        meta = wheels_store.get(cfg_slug, {})
        return request.user.can_see_wheel(meta.get('stud_kind'))

    if slug and slug in wheels_store and _allowed(slug):
        request.session['wheel_config_type'] = slug

    # fallback: keep existing (if still allowed) else pick first allowed wheel
    current = request.session.get('wheel_config_type')
    if not current or current not in wheels_store or not _allowed(current):
        request.session['wheel_config_type'] = next(
            (s for s in wheels_store.keys() if _allowed(s)), None
        )

    config_type = request.session.get('wheel_config_type')
    meta = wheels_store.get(config_type, {})
    sectors = meta.get('sectors', [])
    ticket_only = bool(meta.get('ticket_only', False))
    # Compute (or fetch) version id
    version_ids = getattr(settings, 'WHEEL_VERSION_IDS', {})
    version_id = version_ids.get(config_type)

    # Send only "label", "color", "message" to client
    sectors = [{k: v for k, v in sector.items() if k in ('label', 'color', 'message')} for sector in sectors]

    request.session['current_wheel_sectors'] = sectors
    # Pass Python list (template uses json_script)
    try:
        site_settings, _ = SiteSettings.objects.get_or_create(pk=1)
        announcement_message = site_settings.announcement_message
    except Exception:
        announcement_message = "Welcome on ft_wheel, have fun !"

    # Count tickets for this wheel for UI purposes
    tickets_count = 0
    if ticket_only:
        try:
            tickets_count = request.user.tickets_count(config_type)
        except Exception:
            tickets_count = 0

    return render(request, 'wheel/wheel.html', {
        "jackpots": sectors,
        "wheel_slug": config_type,
        'wheel_version_id': version_id,
        'wheel_ticket_only': ticket_only,
        'wheel_tickets_count': tickets_count,
        'announcement_message': announcement_message,
    })


@login_required
@require_http_methods(["POST"])
def spin_view(request):
    # Determine wheel and its mode

    config_type = request.session.get('wheel_config_type', 'standard')
    cfg = settings.WHEEL_CONFIGS.get(config_type, {})
    sectors = cfg.get('sectors', [])
    ticket_only = bool(cfg.get('ticket_only', False))

    # Kind gate (defense in depth: the wheel list is filtered client-side but never trusted here)
    if not request.user.can_see_wheel(cfg.get('stud_kind')):
        return HttpResponseForbidden()

    # If config not in sectors, reject like outdated version (this error should happen only if a wheel was deleted/renamed or a user beeing naughty)
    if not sectors:
        return JsonResponse({'error': 'outdated_wheel', 'expected_version': "unknown"}, status=409)
    # Client provided version id? ensure still current.
    try:
        body = json.loads(request.body or '{}')
    except Exception:
        body = {}
    client_version = body.get('wheel_version_id')
    current_version = getattr(settings, 'WHEEL_VERSION_IDS', {}).get(config_type)
    if not client_version:
        return JsonResponse({'error': 'missing_wheel_version_id', 'expected_version': current_version}, status=409)
    if current_version and client_version != current_version:
        return JsonResponse({'error': 'outdated_wheel', 'expected_version': current_version if current_version else "unknown"}, status=409)

    with transaction.atomic():
        # Consume ticket if needed, else set cooldown timestamp
        # In test_mode, bypass both ticket consumption and cooldown updates
        user = (
            Account.objects.select_for_update().get(pk=request.user.pk)
        )

        if not user.can_spin_wheel(config_type, ticket_only):
            return HttpResponseForbidden()
        
        if not user.test_mode:
            if ticket_only:
                if not user.consume_ticket(config_type):
                    return JsonResponse({'error': 'no_ticket_available'}, status=403)
            else:
                user.last_spin = timezone.now()
                user.save(update_fields=["last_spin"])

        # YES IT IS RANDOM
        result = secrets.randbelow(len(sectors))
        # # # # # # # # # # # # # # # # 

        try:
            success, message, data = handle_jackpots(user, sectors[result])
                
            details=sectors[result]['label']

            if type(data) is ValueError:
                data = data.args[0]
            elif type(data) is str:
                data = ast.literal_eval(data)
            elif type(data) is not dict:
                raise ValueError("Unexpected data type from jackpot handler: %s" % type(data))

            History.objects.create(
                wheel=config_type,
                details=details,
                color=sectors[result]['color'],
                function_name=sectors[result]['function'],
                r_message=message,
                r_data=data,
                success=success,
                user=user
            )
            if not success:
                # Transaction will rollback, undoing ticket/cooldown consumption
                return JsonResponse({'error': 'server_error', 'message': 'An error occurred while processing your spin. Please contact an admin.'}, status=500)
        except Exception as e:
            # Transaction will rollback, undoing ticket/cooldown consumption
            logger.error("Unexpected error while saving history or handling jackpots: %s", e)
            return JsonResponse({'error': 'server_error', 'message': 'An error occurred while processing your spin. Please contact an admin.'}, status=500)
        
    logger.info(f"Jackpots! {user.login} - {config_type} - {sectors[result]}")

    sector = sectors[result]
    # Send only "label", "color" and "message" to client
    sector = {k: v for k, v in sector.items() if k in ('label', 'color', 'message')}

    return JsonResponse({'result': result, 'sector': sector, 'wheel_version_id': current_version})


@login_required
@require_http_methods(["GET"])
def time_to_spin_view(request):
    return JsonResponse({'timeToSpin': str(request.user.time_to_spin())})


@login_required
@require_http_methods(["POST"])
def change_wheel_config(request):
    try:
        data = json.loads(request.body)
        mode = data.get('mode')
        if mode not in settings.WHEEL_CONFIGS:
            return JsonResponse({'error': 'Configuration not available'}, status=400)
        if not request.user.can_see_wheel(settings.WHEEL_CONFIGS[mode].get('stud_kind')):
            return JsonResponse({'error': 'Configuration not available'}, status=403)

        sectors = settings.WHEEL_CONFIGS[mode]['sectors']
        request.session['wheel_config_type'] = mode
        
        return JsonResponse({'sectors': sectors})
    except Exception as e:
        logger.error(f"Error while changing wheel configuration: {e}")
        return JsonResponse({'error': str(e)}, status=500)
    

@login_required
@require_http_methods(["GET"])
def history_view(request):
    # Get all history entries from any users (maximum of 100 entries)
    all_history = History.objects.all().only('id', 'timestamp', 'wheel', 'details', 'color', 'user__login').order_by('-timestamp')[:100]
    my_history = History.objects.filter(user=request.user).only('id', 'timestamp', 'wheel', 'details', 'color').order_by('-timestamp')[:100]

    return render(request, 'wheel/history.html', {'all_history': all_history, 'my_history': my_history})


@login_required
@require_http_methods(["GET"])
def stats_view(request):
    # Aggregate global statistics from the History audit log.
    # Cancelled entries are kept in "spins" (the spin happened) but excluded
    # from the reward distribution (the reward was reverted by an admin).
    qs = History.objects.all()

    total_spins = qs.count()
    unique_players = qs.values('user').distinct().count()
    spins_last_7d = qs.filter(timestamp__gte=timezone.now() - timedelta(days=7)).count()

    leaderboard = list(
        qs.values('user__login')
          .annotate(spins=Count('id'))
          .order_by('-spins', 'user__login')[:10]
    )
    for rank, row in enumerate(leaderboard, start=1):
        row['rank'] = rank

    reward_distribution = list(
        qs.filter(is_cancelled=False)
          .exclude(details__isnull=True)
          .values('details', 'color')
          .annotate(count=Count('id'))
          .order_by('-count')[:8]
    )
    max_reward = reward_distribution[0]['count'] if reward_distribution else 0
    for row in reward_distribution:
        row['pct'] = round(row['count'] * 100 / max_reward) if max_reward else 0

    return render(request, 'wheel/stats.html', {
        'total_spins': total_spins,
        'unique_players': unique_players,
        'spins_last_7d': spins_last_7d,
        'leaderboard': leaderboard,
        'reward_distribution': reward_distribution,
    })


@login_required
@require_http_methods(["GET"])
def faq_view(request):
    # Render the FAQ page
    return render(request, 'wheel/faq.html')


@require_http_methods(["GET"])
def patch_notes_api(request):
    try:
        patch_notes_path = os.path.join(settings.BASE_DIR, 'data', 'patch_notes.json')
        with open(patch_notes_path, 'r', encoding='utf-8') as f:
            patch_notes_data = json.load(f)
        return JsonResponse(patch_notes_data)
    except FileNotFoundError:
        return JsonResponse({
            'current_version': '1.0.0',
            'versions': {}
        })
    except Exception as e:
        logger.error(f"Error while reading patch notes: {e}")
        return JsonResponse({'error': 'Server error'}, status=500)


@login_required
@require_http_methods(["GET"])
def current_wheel_config_api(request):
    """API endpoint to get current wheel configuration"""
    current_mode = request.session.get('wheel_config_type', 'standard')
    wheels_store = load_wheels(settings.WHEEL_CONFIGS_DIR)

    def _allowed(cfg_slug):
        meta = wheels_store.get(cfg_slug, {})
        return request.user.can_see_wheel(meta.get('stud_kind'))

    # Check if current mode still exists and is allowed for this user
    if current_mode not in wheels_store or not _allowed(current_mode):
        # Fallback to first allowed wheel
        first = next((s for s in wheels_store.keys() if _allowed(s)), None)
        request.session['wheel_config_type'] = first
        current_mode = first

    return JsonResponse({
        'current_mode': current_mode,
        'available_modes': [
            {'slug': slug, 'ticket_only': bool(meta.get('ticket_only', False)), 'stud_kind': meta.get('stud_kind')}
            for slug, meta in wheels_store.items()
            if _allowed(slug)
        ]
    })
