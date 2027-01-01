from django.urls import path
from . import views

urlpatterns = [
    path('student/', views.student_ledger, name='finance_student_ledger'),
    path('manage/', views.finance_manage, name='finance_manage'),
]
