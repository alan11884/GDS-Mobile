from django.urls import path
from . import views

urlpatterns = [
    path('ai/analyze-survey/', views.analyze_survey, name='ai.analyze_survey'),
    path('ai/analyze-survey',  views.analyze_survey),
    path('ai/refine/',          views.refine,          name='ai.refine'),
    path('ai/refine',          views.refine),
    path('ai/process-audio/',   views.process_audio,   name='ai.process_audio'),
    path('ai/process-audio',   views.process_audio),
]
