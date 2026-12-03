from apps.core.params import IdRouter

from .views import DirectionViewSet, GroupMemberViewSet, LookupValueViewSet, WorkGroupViewSet

router = IdRouter()
router.register("work-groups", WorkGroupViewSet, basename="work-group")
router.register("directions", DirectionViewSet, basename="direction")
router.register("members", GroupMemberViewSet, basename="member")
router.register("lookups", LookupValueViewSet, basename="lookup")
urlpatterns = router.urls
