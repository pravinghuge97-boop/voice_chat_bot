from django.urls import path
from .views import PublicUploadView, UploadSessionDetailsView

urlpatterns = [
    path('public/session/<str:token>/', UploadSessionDetailsView.as_view(), name='public-session'),
    path('public/', PublicUploadView.as_view(), name='public-upload'),
]
