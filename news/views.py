# news/views.py
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now
from django.views.decorators.csrf import csrf_exempt

from .forms import NewsForm, NewsMediaForm
from .models import News, NewsMedia, Like, Comment


# =========================
# ROLE HELPERS
# =========================
def _normalized_role(user):
    return (getattr(user, "user_type", "") or "").strip().upper().replace(" ", "_")


def is_admin_or_superuser(user):
    """
    Only:
    - superuser, OR
    - user_type == 'ADMIN'
    """
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return _normalized_role(user) == "ADMIN"


def can_view_news(user):
    """
    Roles allowed to VIEW news dashboard (news_home):
    - Admin, Superuser
    - Pastor
    - Evangelist
    - Secretary
    - Accountant / Parish Treasurer / Treasurer
    - Finance Chair
    """
    if not user.is_authenticated:
        return False
    if is_admin_or_superuser(user):
        return True

    role = _normalized_role(user)
    return role in {
        "PASTOR",
        "EVANGELIST",
        "SECRETARY",
        "ACCOUNTANT",
        "PARISH_TREASURER",
        "TREASURER",
        "FINANCE_CHAIR",
    }


# =========================
# TIME HELPER
# =========================
def calculate_time_since(created_at):
    """
    Function to calculate how much time has passed since news was created.
    """
    delta = now() - created_at

    if delta < timedelta(minutes=1):
        return "Just now"
    elif delta < timedelta(hours=1):
        minutes = delta.seconds // 60
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    elif delta < timedelta(days=1):
        hours = delta.seconds // 3600
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    elif delta < timedelta(weeks=1):
        days = delta.days
        return f"{days} day{'s' if days > 1 else ''} ago"
    elif delta < timedelta(days=30):
        weeks = delta.days // 7
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    elif delta < timedelta(days=365):
        months = delta.days // 30
        return f"{months} month{'s' if months > 1 else ''} ago"
    else:
        years = delta.days // 365
        return f"{years} year{'s' if years > 1 else ''} ago"


# =========================
# NEWS CRUD (ADMIN ONLY)
# =========================
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def create_news_view(request, pk=None):
    """
    Create or update a news post with multiple media uploads.
    Only accessible to superusers and admins.
    """
    news = None
    is_update = pk is not None

    if is_update:
        news = get_object_or_404(News, pk=pk)

    if request.method == "POST":
        form = NewsForm(request.POST, instance=news)

        # media_type and file inputs (multiple)
        media_types = request.POST.getlist("media_type")
        media_files = request.FILES.getlist("file")

        if form.is_valid():
            news = form.save()  # create or update

            # If updating, delete old media
            if is_update:
                news.media.all().delete()

            # Save multiple media files
            for media_type, media_file in zip(media_types, media_files):
                if media_type and media_file:
                    NewsMedia.objects.create(
                        news=news, media_type=media_type, file=media_file
                    )

            if is_update:
                messages.success(request, "✅ News post updated successfully!")
            else:
                messages.success(request, "✅ News post created successfully!")

            return redirect("news_list")
        else:
            messages.error(request, "❌ Please correct the errors in the form.")
    else:
        form = NewsForm(instance=news)

    return render(
        request,
        "news/create_news.html",
        {
            "form": form,
            "news": news,
        },
    )


@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def news_list_view(request):
    """
    List ya news (backend view ya admin) – bila kupakia media yote.
    Admin & Superuser only.
    """
    news_list = News.objects.all().order_by("-created_at")

    for item in news_list:
        item.time_since_created = calculate_time_since(item.created_at)

    return render(request, "news/news_list.html", {"news_list": news_list})


@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def news_detail_view(request, pk):
    """
    Full details of a specific news article (admin view).
    Only accessible to Admins and Superusers.
    """
    news = get_object_or_404(News, pk=pk)
    news.time_since_created = calculate_time_since(news.created_at)

    images = news.media.filter(media_type="image")
    videos = news.media.filter(media_type="video")
    documents = news.media.filter(media_type="document")

    return render(
        request,
        "news/news_detail.html",
        {
            "news": news,
            "images": images,
            "videos": videos,
            "documents": documents,
        },
    )


@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def delete_news_view(request, pk):
    """
    Delete news article and all associated media.
    Admin & Superuser only.
    """
    news = get_object_or_404(News, pk=pk)

    if request.method == "POST":
        news.media.all().delete()
        news.delete()
        messages.success(
            request,
            "✅ News post and all associated media deleted successfully!",
        )
        return redirect("news_list")

    return render(request, "news/delete_news.html", {"news": news})


# =========================
# INTERNAL NEWS HOME (DASHBOARD TILE)
# =========================
@login_required(login_url="login")
@user_passes_test(can_view_news, login_url="login")
def news_home(request):
    """
    News Home Page (inafunguliwa kutoka kwenye dashboards mbalimbali).
    Accessible by:
      - Admin, Superuser
      - Pastor, Evangelist, Secretary
      - Accountant, Parish Treasurer, Treasurer, Finance Chair
    """
    news_count = News.objects.count()
    latest_news = News.objects.all().order_by("-created_at")[:5]

    for n in latest_news:
        n.time_since_created = calculate_time_since(n.created_at)

    return render(
        request,
        "news/news_home.html",
        {
            "news_count": news_count,
            "latest_news": latest_news,
        },
    )


# =========================
# PUBLIC NEWS LIST (WEBSITE)
# =========================
def view_posts_public(request):
    """
    Publicly accessible list of news articles (front website).
    Includes likes & comments count, and "time since created".
    """
    news_list = News.objects.all().order_by("-created_at")

    liked_news_ids = (
        request.COOKIES.get("liked_news", "").split(",")
        if request.COOKIES.get("liked_news")
        else []
    )

    for news in news_list:
        news.time_since_created = calculate_time_since(news.created_at)
        news.like_count = news.likes.count()
        news.comment_count = news.comments.count()
        news.user_has_liked = str(news.id) in liked_news_ids

    return render(request, "news/public_news_list.html", {"news_list": news_list})


# =========================
# LIKES (PUBLIC, VIA AJAX)
# =========================
@csrf_exempt  # ⚠️ In production, protect properly (CSRF + auth if needed)
def like_news(request, news_id):
    """
    Handles the liking/unliking of a news article via AJAX.
    Uses cookies + session_id to track likes.
    """
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)

    news = get_object_or_404(News, id=news_id)

    liked_news_ids = (
        request.COOKIES.get("liked_news", "").split(",")
        if request.COOKIES.get("liked_news")
        else []
    )

    if str(news_id) in liked_news_ids:
        liked_news_ids.remove(str(news_id))
        liked = False
    else:
        liked_news_ids.append(str(news_id))
        liked = True

    # session-based tracking as well
    session_id = request.session.session_key
    if not session_id:
        request.session.create()
        session_id = request.session.session_key

    if liked:
        Like.objects.get_or_create(news=news, session_id=session_id)
    else:
        Like.objects.filter(news=news, session_id=session_id).delete()

    liked_news_str = ",".join(liked_news_ids)
    response = JsonResponse(
        {"liked": liked, "total_likes": news.likes.count()}
    )
    # cookie valid for 1 year
    response.set_cookie(
        "liked_news", liked_news_str, max_age=365 * 24 * 60 * 60
    )

    return response


# =========================
# COMMENTS (PUBLIC, VIA AJAX)
# =========================
@csrf_exempt  # ⚠️ In production, protect properly
def submit_comment(request, news_id):
    """
    Handles AJAX submission of comments (public page).
    """
    if request.method != "POST":
        return JsonResponse(
            {"success": False, "error": "Invalid request"}, status=400
        )

    news = get_object_or_404(News, id=news_id)
    comment_text = request.POST.get("comment_text", "").strip()
    name = request.POST.get("name", "Anonymous").strip()

    if not comment_text:
        return JsonResponse(
            {"success": False, "error": "Empty comment"}, status=400
        )

    comment = Comment.objects.create(
        news=news, name=name, comment_text=comment_text
    )

    return JsonResponse(
        {
            "success": True,
            "comment_id": comment.id,
            "name": comment.name,
            "text": comment.comment_text,
            "created_at": comment.created_at.strftime("%b %d, %Y %H:%M"),
            "total_comments": news.comments.count(),
        }
    )
