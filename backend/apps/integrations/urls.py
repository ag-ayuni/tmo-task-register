from django.urls import path

from .views import ClientDeleteView, ClientDoView, ClientListView, TokenView

urlpatterns = [
    path("integrations/token/", TokenView.as_view(), name="api-token"),
    path("integrations/clients/", ClientListView.as_view(), name="api-clients"),
    path("integrations/clients/<int:pk>/", ClientDeleteView.as_view(), name="api-client"),
    path("integrations/clients/<int:pk>/<slug:action>/", ClientDoView.as_view(), name="api-client-action"),
]
