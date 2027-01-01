from django.urls import path
from . import views

urlpatterns = [
    path('', views.learning_home, name='learning_home'),
    path('section/<int:section_id>/', views.section_hub, name='section_hub'),
    path('material/<int:material_id>/open/', views.open_material, name='open_material'),
]
