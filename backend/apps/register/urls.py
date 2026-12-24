from django.urls import path

from apps.core.params import IdRouter

from .progress import (
    ProgressDecideView,
    ProgressHistoryView,
    ProgressListView,
    ProgressRequestView,
    ProgressWithdrawView,
)
from .reports import TmoDeskView
from .reset import TaskResetView
from .sample import SampleDataView
from .views import ActivityViewSet, NotificationViewSet, PartnerViewSet, TaskViewSet
from .work_map import RequestDatesView, WorkMapView

router = IdRouter()
router.register("tasks", TaskViewSet, basename="task")
router.register("activities", ActivityViewSet, basename="activity")
router.register("partners", PartnerViewSet, basename="partner")  # partner rows
router.register("notifications", NotificationViewSet, basename="notification")  # the action centre
urlpatterns = [
    path("tmo-desk/", TmoDeskView.as_view(), name="tmo-desk"),
    # Work Map (1.56)
    path("work-map/", WorkMapView.as_view(), name="work-map"),
    path("work-map/dates/", RequestDatesView.as_view(), name="work-map-dates"),
    # Plan progress (1.41)
    path("progress/", ProgressListView.as_view(), name="progress"),
    path("progress/<int:task_id>/request/", ProgressRequestView.as_view(), name="progress-request"),
    path("progress/<int:task_id>/history/", ProgressHistoryView.as_view(), name="progress-history"),
    path("progress/requests/<int:update_id>/decide/", ProgressDecideView.as_view(), name="progress-decide"),
    path("progress/requests/<int:update_id>/withdraw/", ProgressWithdrawView.as_view(), name="progress-withdraw"),
    path("register/reset/", TaskResetView.as_view(), name="task-reset"),
    path("register/sample/", SampleDataView.as_view(), name="sample-data"),
    *router.urls,
]
