# notifications/urls.py
from django.urls import path

from . import views

urlpatterns = [
    path("devices/", views.DeviceView.as_view(), name="device-register"),
    path("unread-count/", views.UnreadCountView.as_view(), name="notification-unread-count"),
    path("mark-read/", views.MarkReadView.as_view(), name="notification-mark-read"),
    path("drain/", views.InternalDrainView.as_view(), name="notification-drain"),
    path("test-send/", views.TestSendView.as_view(), name="notification-test-send"),
    path("", views.NotificationListView.as_view(), name="notification-list"),
]
