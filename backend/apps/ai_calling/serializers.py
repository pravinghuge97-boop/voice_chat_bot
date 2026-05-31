from rest_framework import serializers
from .models import CallLog


class CallLogSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source='lead.business_name', read_only=True)
    lead_status = serializers.CharField(source='lead.status', read_only=True)

    class Meta:
        model = CallLog
        fields = '__all__'
