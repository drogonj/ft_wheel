"""
URL configuration for ft_wheel project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.contrib import admin
from django.urls import path, include

# ROOT_PATH ('' or '/prefix', see settings.py) is prepended to every pattern so
# routing still matches when the app is served under a subpath (the reverse
# proxy in front is assumed to forward the full path unchanged).
_root_prefix = f"{settings.ROOT_PATH.lstrip('/')}/" if settings.ROOT_PATH else ''

urlpatterns = [
    path(f'{_root_prefix}adm/django-admin/', admin.site.urls),
    path(_root_prefix, include('wheel.urls')),
    path(_root_prefix, include('users.urls')),
    path(_root_prefix, include('administration.urls')),
]
