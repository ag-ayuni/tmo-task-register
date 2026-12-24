from django.urls import path

from apps.core.params import IdRouter

from .views import AuditLogViewSet, ClientErrorView, SystemEventViewSet

router = IdRouter()
router.register("audit", AuditLogViewSet, basename="audit")
router.register("system-events", SystemEventViewSet, basename="system-event")
urlpatterns = [path("client-errors/", ClientErrorView.as_view(), name="client-errors"), *router.urls]
