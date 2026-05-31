from django.urls import path
from .views import (
    StartCallView,
    CallLogsView,
    AIChatView,
    StartLiveConversationView,
    LiveConversationMessageView,
)

urlpatterns = [
    path('start/', StartCallView.as_view(), name='start-call'),
    path('logs/', CallLogsView.as_view(), name='call-logs'),
    path('ai-chat/', AIChatView.as_view(), name='ai-chat'),
    path('conversation/start/', StartLiveConversationView.as_view(), name='conversation-start'),
    path('conversation/message/', LiveConversationMessageView.as_view(), name='conversation-message'),
]
