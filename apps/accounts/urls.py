from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.login_preview, name='login_preview'),
    path('setup/master/', views.create_initial_master, name='create_initial_master'),
    path('dashboard/', views.dashboard_preview, name='dashboard_preview'),
    path('users/invite/', views.invite_user, name='invite_user'),
    path('logout/', views.sign_out, name='sign_out'),
    path('activate/<str:token>/', views.activate_account, name='activate'),
]
