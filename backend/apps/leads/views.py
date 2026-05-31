from rest_framework import viewsets
from .models import Lead
from .serializers import LeadSerializer


class LeadViewSet(viewsets.ModelViewSet):
    queryset = Lead.objects.prefetch_related('upload_sessions__documents').all().order_by('-created_at')
    serializer_class = LeadSerializer
