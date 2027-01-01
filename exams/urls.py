from django.urls import path
from . import views

urlpatterns = [
    path('', views.exam_list, name='exam_list'),
    path('<int:exam_id>/builder/', views.exam_builder, name='exam_builder'),
    path('<int:exam_id>/take/', views.take_exam, name='take_exam'),
    path('attempt/<int:attempt_id>/result/', views.exam_result, name='exam_result'),
]
