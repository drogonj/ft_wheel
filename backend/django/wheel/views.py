from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.utils import timezone
from django.conf import settings
from datetime import timedelta
import random, logging, json
import os

from .models import History, HistoryManager
from api.infra import handle_jackpots

logger = logging.getLogger('backend')
HistoryManager = History.objects

@login_required
@require_http_methods(["GET"])
def wheel_view(request):
    if not request.user:
        return HttpResponseBadRequest()
    
    # Obtenir le mode depuis l'URL ou utiliser celui stocké en session
    mode = request.GET.get('mode')
    if mode and mode in settings.WHEEL_CONFIGS:
        request.session['wheel_config_type'] = mode
    elif 'wheel_config_type' in request.session:
        request.session['wheel_config_type'] = 'standard'
        
    # Utiliser la configuration active dans la session ou la standard par défaut
    config_type = request.session.get('wheel_config_type', 'standard')

    request.session['current_wheel_sectors'] = settings.WHEEL_CONFIGS[config_type]
    return render(request, 'wheel/wheel.html', {"jackpots": settings.WHEEL_CONFIGS[config_type]})


@login_required
@require_http_methods(["POST"])
def spin_view(request):
    if not request.user:
        return HttpResponseBadRequest()
    if not request.user.can_spin():
        return HttpResponseForbidden();

    config_type = request.session.get('wheel_config_type', 'standard')
    sectors = settings.WHEEL_CONFIGS[config_type]

    result = random.randint(0, len(sectors)-1)
    request.user.last_spin = timezone.now()
    request.user.save(update_fields=["last_spin"])

    try:
        sent_to_infra = handle_jackpots(request.user, sectors[result])
        details=sectors[result]['label']
        if not sent_to_infra:
            details += "- ERROR"

        HistoryManager.create(
            wheel=config_type,
            details=details,
            color=sectors[result]['color'],
            user=request.user
        )
    except Exception as e:
        logger.error("Unexpected error while saving history or handling jackpots: %s", e)

    logger.info(f"Jackpots! {request.user.login} - {config_type} - {sectors[result]}")
    return JsonResponse({'result': result, 'sector': sectors[result]})


@login_required
@require_http_methods(["GET"])
def time_to_spin_view(request):
    if not request.user:
        return HttpResponseBadRequest()
    return JsonResponse({'timeToSpin': str(request.user.time_to_spin())})


@login_required
@csrf_protect
@require_http_methods(["POST"])
def change_wheel_config(request):
    try:
        data = json.loads(request.body)
        mode = data.get('mode')
        
        # Vérifier si le mode demandé existe
        if mode not in settings.WHEEL_CONFIGS:
            return JsonResponse({'error': 'Configuration non disponible'}, status=400)
        
        # Générer les secteurs pour ce mode
        sectors = settings.WHEEL_CONFIGS[mode]
        
        # Stocker le type de configuration dans la session
        request.session['wheel_config_type'] = mode
        
        return JsonResponse({'sectors': sectors})
        
    except Exception as e:
        logger.error(f"Erreur lors du changement de configuration: {e}")
        return JsonResponse({'error': str(e)}, status=500)
    

@login_required
@require_http_methods(["GET"])
def history_view(request):
    if not request.user:
        return HttpResponseBadRequest()
    
    # Get all history entries from any users (maximum of 100 entries)
    all_history = HistoryManager.all().order_by('-timestamp')[:100]
    my_history = HistoryManager.filter(user=request.user).order_by('-timestamp')[:100]
    
    return render(request, 'wheel/history.html', {'all_history': all_history, 'my_history': my_history})


@login_required
@require_http_methods(["GET"])
def faq_view(request):
    if not request.user:
        return HttpResponseBadRequest()
    
    # Render the FAQ page
    return render(request, 'wheel/faq.html')


@require_http_methods(["GET"])
def patch_notes_api(request):
    """API pour récupérer les patch notes actuelles"""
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
        logger.error(f"Erreur lors de la lecture des patch notes: {e}")
        return JsonResponse({'error': 'Erreur serveur'}, status=500)
