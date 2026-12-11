from django.contrib import admin
from django.urls import path
from news import views, api

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('story/<int:pk>/', views.story_page, name='story'),
    path('s/<int:pk>/', views.story_by_id, name='story_by_id'),
    path('category/<str:category>/', views.category_page, name='category'),
    path('markets/<slug:slug>/', views.market_page, name='market'),
    path('firms/', views.firm_list, name='firms'),
    path('firms/<slug:slug>/', views.firm_page, name='firm'),
    path('events/', views.events, name='events'),
    path('closes/', views.closes, name='closes'),
    path('about/', views.about, name='about'),
    path('privacy/', views.privacy, name='privacy'),
    path('terms/', views.terms, name='terms'),
    path('subscribe/', views.subscribe, name='subscribe'),
    path('refresh/<path:token>/', views.refresh, name='refresh'),
    path('unsubscribe/<path:token>/', views.unsubscribe, name='unsubscribe'),
    path('send-digest/<path:token>/', views.send_digest_hook, name='send_digest'),
    path('test-summaries/', views.test_summaries, name='test_summaries'),
    path('test-ai/', views.test_ai, name='test_ai'),
    path('test-feeds/', views.test_feeds, name='test_feeds'),
    path('test-email/', views.test_email, name='test_email'),
    path('feed.xml', views.LatestStories(), name='feed'),
    path('mcp', api.mcp, name='mcp'),
    path('search/news.json', api.search_news_json, name='search_news'),
    path('openapi.json', api.openapi, name='openapi'),
    path('ai/', views.ai_page, name='ai_page'),
    path('robots.txt', views.robots, name='robots'),
    path('sitemap.xml', views.sitemap, name='sitemap'),
]
