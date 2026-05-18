from django.urls import path
from .views import SignUpView, logout_view, home_view


urlpatterns = [
    path("", home_view, name="home"),
    path("accounts/signup/", SignUpView.as_view(), name="signup"),
    path('logout', logout_view, name='logout'),
]
