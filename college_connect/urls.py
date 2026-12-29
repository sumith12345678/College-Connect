"""Root URL configuration for college_connect project."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from college_users.views import APIDocsView

admin.site.site_header = 'College Connect Django Admin'
admin.site.site_title = 'College Connect Admin'
admin.site.index_title = 'System Administration'

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/docs/', APIDocsView.as_view(), name='api_docs'),
    path('api/v1/', include('college_users.urls')),
    path('', include('college_admin.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = 'college_admin.views.error_403'
handler404 = 'college_admin.views.error_404'
