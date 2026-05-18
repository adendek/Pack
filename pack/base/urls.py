from django.urls import path
from .views import SignUpView, logout_view, HomeView, DogCreateView, DogUpdateView, UserDogsListView


urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("accounts/signup/", SignUpView.as_view(), name="signup"),
    path('logout', logout_view, name='logout'),
    path('dog/add/', DogCreateView.as_view(), name='add-dog'),
    path('dog/<int:pk>/edit/', DogUpdateView.as_view(), name='edit-dog'), #
    path('user_dogs/', UserDogsListView.as_view(), name='user-dogs'),  # New dedicated list route
]
