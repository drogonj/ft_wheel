from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse, HttpResponseRedirect, HttpResponseBadRequest
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.conf import settings
import logging, requests, json, secrets
from urllib.parse import urlencode
from django.db import IntegrityError, transaction
from ft_wheel.utils import get_secret
from .models import OauthStateManager, OauthState

User = get_user_model()
OauthStateManager = OauthState.objects

oauth_secrets = {
	'oauth_uid': get_secret("oauth_uid"),
	'oauth_secret': get_secret("oauth_secret"),
}

OAUTH_AUTHORIZE_URL = 'https://api.intra.42.fr/oauth/authorize'
# Declare this exact URI in the intra OAuth application.
OAUTH_CALLBACK_URL = f"{settings.WEBSITE_URL}/login/oauth/callback"

logger = logging.getLogger('backend')

# Set stud.kind to 'pisciner' or 'student' and return the resolved kind.
# A pisciner has exactly one cursus_user, on the piscine cursus (id 9).
def _set_student_kind(stud, stud_data) -> str:
	if stud_data.get('cursus_users') is None:
		raise ValueError("Missing 'cursus_users' in student data.")

	cursus_users = stud_data.get('cursus_users')
	if len(cursus_users) != 1 or cursus_users[0].get('cursus_id', None) != 9:
		stud.kind = "student"
	else:
		stud.kind = "pisciner"

	stud.save(update_fields=['kind'])
	return stud.kind


@require_http_methods(["GET"])
def login_view(request):

	# Use generated state if it exists, otherwise create a new one (see .models.OauthState)
	try:
		if not request.session.session_key:
			request.session.save()
		oauth_state = OauthStateManager.get_or_create_state(session_id=request.session.session_key)
	except IntegrityError as e:
		logger.error(f"IntegrityError while creating OauthState: {e}")
		return HttpResponseBadRequest('Failed to create OAuth state.')
	except Exception as e:
		logger.error(f"Unexpected error: {e}")
		return HttpResponseBadRequest('An unexpected error occurred.')

	query = urlencode({
		'client_id': oauth_secrets['oauth_uid'],
		'redirect_uri': OAUTH_CALLBACK_URL,
		'response_type': 'code',
		'scope': 'public',
		'state': oauth_state.state,
	})
	return render(request, 'users/auth.html',
	{
		'oauth_authorize_url': f"{OAUTH_AUTHORIZE_URL}?{query}",
	})



@require_http_methods(["GET"])
def callback_view(request):
	code = request.GET.get('code')

	if request.GET.get('error'):
		return HttpResponseBadRequest('OAuth sent an error.')
	if not code:
		return HttpResponseBadRequest('OAuth code\'s missing.')

	try:
		oauth_state = OauthStateManager.get_state(session_id=request.session.session_key)
		if not oauth_state:
			return redirect(f"{settings.WEBSITE_URL}/login?error=invalid_state")
	except Exception as e:
		logger.error(f"Error retrieving OAuth state: {e}")
		return redirect(f"{settings.WEBSITE_URL}/login?error=invalid_state")

	# CSRF protection: the state returned by the provider must match the one we stored
	returned_state = request.GET.get('state')
	if not returned_state or not secrets.compare_digest(returned_state, oauth_state.state):
		oauth_state.delete()
		return redirect(f"{settings.WEBSITE_URL}/login?error=invalid_state")

	data = {
		'grant_type': 'authorization_code',
		'client_id': oauth_secrets['oauth_uid'],
		'client_secret': oauth_secrets['oauth_secret'],
		'code': code,
		'redirect_uri': OAUTH_CALLBACK_URL,
		'state': oauth_state.state,
	}


	try:
		response = requests.post('https://api.intra.42.fr/oauth/token', data=data)
		if response.status_code != 200:
			return HttpResponseBadRequest(f'Failed to retrieve token: {response.status_code} {response.text}')

		token_data = response.json()
		access_token = token_data.get('access_token')

		response = requests.get("https://api.intra.42.fr/v2/me", headers={'Authorization': f'Bearer {access_token}'})
		if response.status_code != 200:
			return HttpResponseBadRequest(f'Failed to retrieve user\'s data: {response.status_code} {response.text}')

		user_data = response.json()

		if not user_data.get('login') or not user_data.get('id'):
			return HttpResponseBadRequest('Incomplete user data received from OAuth provider.')

		user, _ = User.objects.get_or_create(
			login=user_data.get('login'),
			intra_id=user_data.get('id'),
		)

		# Set the user's kind based on their cursus data (persists via update_fields)
		_set_student_kind(user, user_data)

		login(request, user, backend='django.contrib.auth.backends.ModelBackend')
	except requests.exceptions.RequestException as e:
		oauth_state.delete()
		return HttpResponseBadRequest(f'Request failed: {e}')
	except IntegrityError as e:
		oauth_state.delete()
		return HttpResponseBadRequest(f'Integrity error: {e}')
	except Exception as e:
		oauth_state.delete()
		logger.error(f"Unexpected error: {e}")
		return HttpResponseBadRequest('An unexpected error occurred.')

	oauth_state.delete()
	return redirect(f"{settings.WEBSITE_URL}/")



@login_required
@require_http_methods(["GET"])
def logout_view(request):
	if request.user:
		logout(request)
		return redirect(f"{settings.WEBSITE_URL}/")
	else:
		return HttpResponseBadRequest()



@login_required
@require_http_methods(["GET"])
def consent_view(request):
	if request.user:
		return render(request, 'users/consent.html')
	else:
		return HttpResponseBadRequest()
	


@login_required
@require_http_methods(["POST"])
def accept_consent_view(request):
	if request.user:
		with transaction.atomic():
			user = User.objects.select_for_update().get(pk=request.user.pk)
			user.has_consent = True
			user.save(update_fields=['has_consent'])
		return redirect(f"{settings.WEBSITE_URL}/")
	else:
		return HttpResponseBadRequest()
	